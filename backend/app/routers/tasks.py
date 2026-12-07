import ipaddress
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Task
from ..schemas import ApproveIn, CreateTaskIn, TaskDetailOut, TaskSummaryOut, to_detail, to_summary
from ..services.audit import add_audit
from ..services.workflow import run_diagnosis, run_execution
from ..state_machine import transition

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _next_task_id(db: Session) -> str:
    prefix = f"OPS-{datetime.now():%Y%m%d}-"
    existing = db.scalars(select(Task.id).where(Task.id.like(f"{prefix}%"))).all()
    next_seq = max((int(item.rsplit("-", 1)[-1]) for item in existing), default=0) + 1
    return f"{prefix}{next_seq:03d}"


@router.get("", response_model=list[TaskSummaryOut])
def list_tasks(db: Session = Depends(get_db)) -> list[TaskSummaryOut]:
    tasks = db.scalars(select(Task).order_by(Task.created_at.desc())).all()
    return [to_summary(task) for task in tasks]


@router.post("", response_model=TaskDetailOut, response_model_exclude_none=True)
def create_task(
    payload: CreateTaskIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskDetailOut:
    try:
        ipaddress.IPv4Address(payload.host)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="主机 IP 格式不正确") from exc

    task = Task(
        id=_next_task_id(db),
        host=payload.host,
        account=payload.account,
        description=payload.description,
        status="CREATED",
    )
    db.add(task)
    db.flush()
    add_audit(db, task, "任务创建", f"创建运维任务，目标主机 {payload.host}", operator="运维用户")
    transition(db, task, "DIAGNOSING")
    db.commit()
    db.refresh(task)

    # 诊断与规划在后台执行，前端通过详情接口轮询状态
    background.add_task(run_diagnosis, task.id)
    return to_detail(task)


@router.get("/{task_id}", response_model=TaskDetailOut, response_model_exclude_none=True)
def get_task(task_id: str, db: Session = Depends(get_db)) -> TaskDetailOut:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return to_detail(task)


@router.post(
    "/{task_id}/approve",
    response_model=TaskDetailOut,
    response_model_exclude_none=True,
)
def approve_task(
    task_id: str,
    payload: ApproveIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskDetailOut:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status != "PENDING_APPROVAL":
        raise HTTPException(status_code=409, detail=f"当前状态 {task.status} 不允许审批")
    if task.plan_version != payload.plan_version:
        raise HTTPException(status_code=409, detail="方案版本已变化，请刷新后重新审批")
    if payload.decision == "reject" and not payload.comment.strip():
        raise HTTPException(status_code=422, detail="驳回方案时必须填写审批意见")

    approved = payload.decision == "approve"
    add_audit(
        db,
        task,
        "审批通过" if approved else "审批驳回",
        payload.comment or "无审批意见",
        operator=payload.approver,
    )

    if approved:
        transition(db, task, "APPROVED", operator=payload.approver)
        db.commit()
        background.add_task(run_execution, task.id)
    else:
        task.failed_step = 2
        transition(db, task, "FAILED", operator=payload.approver, detail="方案被驳回，任务终止")
        db.commit()

    db.refresh(task)
    return to_detail(task)
