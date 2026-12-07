"""任务后台编排：诊断 → 方案 → 审批后执行 → 验证 → 回滚 → 报告。"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import Task
from ..schemas import ChangePlan, OpsReport
from ..state_machine import TransitionError, transition
from .agent import PROBE_COMMANDS, format_probe_evidence, run_agent
from .audit import add_audit, add_log
from .security import assert_command_allowed
from .ssh_client import SSHExecutor, SSHError


class StepFailed(RuntimeError):
    def __init__(self, index: int, title: str, exit_code: int | None) -> None:
        super().__init__(f"第 {index + 1} 步「{title}」执行失败，exit_code={exit_code}")
        self.index = index
        self.exit_code = exit_code


class VerifyFailed(RuntimeError):
    def __init__(self, command: str, exit_code: int | None) -> None:
        super().__init__(f"验证命令未通过（exit_code={exit_code}）：{command}")
        self.exit_code = exit_code


def _fail(db: Session, task: Task, event: str, detail: str, failed_step: int) -> None:
    task.failed_step = failed_step
    add_audit(db, task, event, detail)
    if task.status not in {"FAILED", "COMPLETED", "ARCHIVED"}:
        try:
            transition(db, task, "FAILED")
        except TransitionError:
            task.status = "FAILED"
    db.commit()


def run_diagnosis(task_id: str) -> None:
    """后台任务：采集只读证据，调用 LangGraph 生成诊断与方案。"""
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None or task.status not in {"CREATED", "DIAGNOSING"}:
            return

        if task.status == "CREATED":
            transition(db, task, "DIAGNOSING")
        db.commit()

        probe_entries: list[tuple[str, int | None, str, str]] = []
        try:
            with SSHExecutor(task.host, task.account) as ssh:
                for command in PROBE_COMMANDS:
                    result = ssh.run(command, timeout=20)
                    probe_entries.append(
                        (command, result.exit_code, result.stdout, result.stderr)
                    )
                    add_log(
                        db,
                        task,
                        command,
                        stdout=result.stdout,
                        stderr=result.stderr,
                        exit_code=result.exit_code,
                    )
            db.commit()
        except SSHError as exc:
            add_audit(db, task, "证据采集失败", str(exc))
            db.commit()

        evidence = format_probe_evidence(probe_entries)
        try:
            diagnosis, plan = run_agent(task.host, task.description, evidence)
        except Exception as exc:
            _fail(db, task, "诊断失败", str(exc), failed_step=0)
            return

        task.diagnosis = diagnosis.model_dump()
        task.plan = plan.model_dump()
        task.plan_version = 1
        add_audit(
            db,
            task,
            "诊断完成",
            f"{diagnosis.conclusion}（证据 {len(diagnosis.evidence)} 条）",
            operator="诊断 Agent",
        )
        transition(db, task, "PLAN_READY")

        add_audit(
            db,
            task,
            "方案生成",
            f"变更方案 v1 已生成，共 {len(plan.steps)} 个步骤，等待审批",
            operator="规划 Agent",
        )
        transition(db, task, "PENDING_APPROVAL")
        db.commit()
    except Exception as exc:
        db.rollback()
        task = db.get(Task, task_id)
        if task is not None:
            _fail(db, task, "流程异常", f"诊断流程异常终止：{exc}", failed_step=0)
    finally:
        db.close()


def _rollback(db: Session, task: Task, plan: ChangePlan, reason: str, failed_step: int) -> None:
    task.failed_step = failed_step
    try:
        transition(db, task, "ROLLING_BACK", detail=f"触发回滚：{reason}")
    except TransitionError as exc:
        add_audit(db, task, "回滚跳过", str(exc))
    db.commit()

    try:
        with SSHExecutor(task.host, task.account) as ssh:
            for command in plan.rollbackCommands:
                assert_command_allowed(command)
                result = ssh.run(command, timeout=120)
                add_log(
                    db,
                    task,
                    command,
                    stdout=result.stdout,
                    stderr=result.stderr,
                    exit_code=result.exit_code,
                )
                db.commit()
        add_audit(db, task, "回滚完成", "回滚命令已执行，请人工确认服务状态")
    except Exception as exc:
        add_audit(db, task, "回滚失败", f"回滚过程异常：{exc}")

    _fail(db, task, "任务失败", reason, failed_step=failed_step)


def _build_report(
    task: Task,
    plan: ChangePlan,
    executed: list[tuple[str, str, int | None]],
    verified: list[tuple[str, int | None]],
) -> OpsReport:
    now_text = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    diagnosis = task.diagnosis or {}

    lines = [
        f"# {task.host} 运维处置报告",
        "",
        "## 任务信息",
        f"- 任务 ID：{task.id}",
        f"- 目标主机：{task.host}",
        f"- 执行账号：{task.account}",
        f"- 报告时间：{now_text}",
        "",
        "## 故障结论",
        diagnosis.get("conclusion", "未记录"),
        "",
        "## 变更方案",
        f"- 方案版本：v{task.plan_version}",
        f"- 方案说明：{plan.summary}",
        "",
        "## 执行记录",
    ]
    for index, (title, command, exit_code) in enumerate(executed, start=1):
        lines.append(f"{index}. {title}")
        lines.append(f"   - 命令：`{command}`")
        lines.append(f"   - exit_code：{exit_code}")

    lines += ["", "## 验证结果"]
    for command, exit_code in verified:
        lines.append(f"- `{command}` → exit_code={exit_code}")

    evidence = diagnosis.get("evidence") or []
    if evidence:
        lines += ["", "## 诊断证据"]
        lines += [f"- {item}" for item in evidence]

    lines += [
        "",
        "## 回滚方案",
        "```bash",
        *plan.rollbackCommands,
        "```",
        "",
        "## 审计结论",
        "本次变更经审批后由受控 SSH 执行器运行，命令、退出码与状态流转均已记录在审计事件中。",
    ]

    return OpsReport(
        title=f"{task.host} 运维处置报告",
        generatedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        summary=f"变更方案 v{task.plan_version} 执行完成，验证命令全部通过。",
        content="\n".join(lines),
    )


def run_execution(task_id: str) -> None:
    """后台任务：审批通过后受控执行，失败自动回滚。"""
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None or task.status != "APPROVED" or not task.plan:
            return

        plan = ChangePlan(**task.plan)
        transition(db, task, "EXECUTING")
        db.commit()

        executed: list[tuple[str, str, int | None]] = []
        verified: list[tuple[str, int | None]] = []
        failed_step = 0

        try:
            with SSHExecutor(task.host, task.account) as ssh:
                for index, step in enumerate(plan.steps):
                    assert_command_allowed(step.command)
                    result = ssh.run(step.command, timeout=120)
                    add_log(
                        db,
                        task,
                        step.command,
                        stdout=result.stdout,
                        stderr=result.stderr,
                        exit_code=result.exit_code,
                    )
                    db.commit()
                    executed.append((step.title, step.command, result.exit_code))
                    if result.exit_code != 0:
                        failed_step = 3  # 前端步骤：执行
                        raise StepFailed(index, step.title, result.exit_code)

                add_audit(db, task, "执行完成", f"{len(plan.steps)} 个变更步骤执行成功")
                transition(db, task, "VERIFYING")
                db.commit()

                for command in plan.verifyCommands:
                    assert_command_allowed(command)
                    result = ssh.run(command, timeout=120)
                    add_log(
                        db,
                        task,
                        command,
                        stdout=result.stdout,
                        stderr=result.stderr,
                        exit_code=result.exit_code,
                    )
                    db.commit()
                    verified.append((command, result.exit_code))
                    if result.exit_code != 0:
                        failed_step = 4
                        raise VerifyFailed(command, result.exit_code)
        except (StepFailed, VerifyFailed) as exc:
            _rollback(db, task, plan, str(exc), failed_step or 3)
            return
        except Exception as exc:
            _rollback(db, task, plan, f"执行过程异常：{exc}", failed_step or 3)
            return

        add_audit(db, task, "验证通过", f"{len(verified)} 条验证命令全部通过")
        task.report = _build_report(task, plan, executed, verified).model_dump()
        add_audit(db, task, "报告生成", "运维报告已生成，任务完成")
        task.failed_step = None
        transition(db, task, "COMPLETED")
        db.commit()
    except Exception as exc:
        db.rollback()
        task = db.get(Task, task_id)
        if task is not None:
            _fail(db, task, "流程异常", f"执行流程异常终止：{exc}", failed_step=3)
    finally:
        db.close()
