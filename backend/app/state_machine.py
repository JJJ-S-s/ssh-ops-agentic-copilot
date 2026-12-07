from sqlalchemy.orm import Session

from .models import AuditEvent, Task

# 唯一允许的状态流转，禁止跳步
TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"DIAGNOSING"},
    "DIAGNOSING": {"PLAN_READY", "FAILED"},
    "PLAN_READY": {"PENDING_APPROVAL", "FAILED"},
    "PENDING_APPROVAL": {"APPROVED", "FAILED"},
    "APPROVED": {"EXECUTING", "FAILED"},
    "EXECUTING": {"VERIFYING", "ROLLING_BACK", "FAILED"},
    "VERIFYING": {"COMPLETED", "ROLLING_BACK", "FAILED"},
    "ROLLING_BACK": {"FAILED"},
    "COMPLETED": {"ARCHIVED"},
    "FAILED": {"ARCHIVED"},
    "ARCHIVED": set(),
}


class TransitionError(RuntimeError):
    pass


def record_audit(
    db: Session,
    task: Task,
    event: str,
    detail: str,
    operator: str = "状态机",
) -> None:
    db.add(AuditEvent(task_id=task.id, event=event, detail=detail, operator=operator))


def transition(
    db: Session,
    task: Task,
    new_status: str,
    *,
    operator: str = "状态机",
    detail: str | None = None,
) -> None:
    """按状态机规则推进，非法流转直接拒绝。"""
    if new_status not in TRANSITIONS.get(task.status, set()):
        raise TransitionError(f"非法状态流转：{task.status} → {new_status}")

    old_status = task.status
    task.status = new_status
    record_audit(
        db,
        task,
        "状态变更",
        detail or f"{old_status} → {new_status}",
        operator=operator,
    )
