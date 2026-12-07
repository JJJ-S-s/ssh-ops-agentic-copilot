from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["high", "medium", "low"]


def iso_time(value: datetime) -> str:
    """统一输出带时区的 ISO 8601，前端自行转换本地时间。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat(timespec="seconds")


class CreateTaskIn(BaseModel):
    host: str = Field(min_length=1, max_length=64)
    account: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=10, max_length=200)


class ApproveIn(BaseModel):
    decision: Literal["approve", "reject"]
    approver: str = Field(min_length=1, max_length=64)
    comment: str = Field(default="", max_length=200)
    plan_version: int


class Diagnosis(BaseModel):
    conclusion: str
    causes: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class PlanStep(BaseModel):
    title: str
    command: str
    riskLevel: RiskLevel
    purpose: str


class ChangePlan(BaseModel):
    version: int = 1
    summary: str
    steps: list[PlanStep] = Field(min_length=1)
    verifyCommands: list[str] = Field(min_length=1)
    rollbackCommands: list[str] = Field(min_length=1)


class OpsReport(BaseModel):
    title: str
    generatedAt: str
    summary: str
    content: str


class CommandLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    time: str
    command: str
    stdout: str
    stderr: str
    exitCode: int | None

    @classmethod
    def from_orm_log(cls, log) -> "CommandLogOut":
        return cls(
            id=log.id,
            time=iso_time(log.time),
            command=log.command,
            stdout=log.stdout,
            stderr=log.stderr,
            exitCode=log.exit_code,
        )


class AuditEventOut(BaseModel):
    id: int
    time: str
    event: str
    operator: str
    detail: str

    @classmethod
    def from_orm_event(cls, event) -> "AuditEventOut":
        return cls(
            id=event.id,
            time=iso_time(event.time),
            event=event.event,
            operator=event.operator,
            detail=event.detail,
        )


class TaskSummaryOut(BaseModel):
    id: str
    host: str
    description: str
    status: str
    createdAt: str


class TaskDetailOut(TaskSummaryOut):
    account: str
    diagnosis: Diagnosis | None = None
    plan: ChangePlan | None = None
    logs: list[CommandLogOut] = Field(default_factory=list)
    audits: list[AuditEventOut] = Field(default_factory=list)
    report: OpsReport | None = None
    failedStep: int | None = None


def to_summary(task) -> TaskSummaryOut:
    return TaskSummaryOut(
        id=task.id,
        host=task.host,
        description=task.description,
        status=task.status,
        createdAt=iso_time(task.created_at),
    )


def to_detail(task) -> TaskDetailOut:
    return TaskDetailOut(
        **to_summary(task).model_dump(),
        account=task.account,
        diagnosis=Diagnosis(**task.diagnosis) if task.diagnosis else None,
        plan=ChangePlan(**task.plan) if task.plan else None,
        logs=[CommandLogOut.from_orm_log(log) for log in task.logs],
        audits=[AuditEventOut.from_orm_event(event) for event in task.audits],
        report=OpsReport(**task.report) if task.report else None,
        failedStep=task.failed_step,
    )
