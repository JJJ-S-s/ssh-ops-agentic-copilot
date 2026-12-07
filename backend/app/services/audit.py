from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import AuditEvent, CommandLog, Task


def add_log(
    db: Session,
    task: Task,
    command: str,
    *,
    stdout: str = "",
    stderr: str = "",
    exit_code: int | None = None,
) -> CommandLog:
    log = CommandLog(
        task_id=task.id,
        time=datetime.now(timezone.utc),
        command=command,
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
    )
    db.add(log)
    return log


def add_audit(
    db: Session,
    task: Task,
    event: str,
    detail: str,
    operator: str = "状态机",
) -> AuditEvent:
    record = AuditEvent(
        task_id=task.id,
        time=datetime.now(timezone.utc),
        event=event,
        detail=detail,
        operator=operator,
    )
    db.add(record)
    return record
