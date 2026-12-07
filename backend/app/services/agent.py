"""LangGraph 诊断与规划子图。

整体流程由任务状态机管控，本 Agent 只负责：
1. 基于只读诊断命令的输出生成故障结论；
2. 生成带风险等级的变更方案；
3. 对方案做确定性安全复核。
"""

from functools import lru_cache
from typing import Any, TypedDict

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

from ..config import settings
from ..schemas import ChangePlan, Diagnosis
from .security import CommandRejected, assert_command_allowed

# 只读诊断命令，由服务端固定下发，不接受前端输入
PROBE_COMMANDS = [
    "uname -a",
    "uptime",
    "free -m",
    "df -h",
    "ps -eo pid,ppid,%cpu,%mem,comm --sort=-%cpu | head -n 15",
    "systemctl --failed --no-pager",
    "journalctl -p err -n 30 --no-pager",
]

MAX_PROBE_OUTPUT = 2000


class LLMNotConfigured(RuntimeError):
    pass


class PlanReviewError(RuntimeError):
    pass


@lru_cache
def get_llm() -> ChatOpenAI:
    if not settings.llm_api_key:
        raise LLMNotConfigured("未配置 LLM_API_KEY，请在 backend/.env 中填写模型服务密钥")
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url or None,
        temperature=settings.llm_temperature,
        timeout=120,
        max_retries=2,
    )


class AgentState(TypedDict, total=False):
    host: str
    description: str
    evidence: str
    diagnosis: dict[str, Any]
    plan: dict[str, Any]
    review_issues: list[str]
    attempts: int


DIAGNOSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是 Linux 运维诊断专家。仅根据主机信息与只读探测输出给出结论，"
            "不得编造未观察到的日志。若证据不足，需明确说明。只输出 JSON。",
        ),
        (
            "human",
            """目标主机：{host}
故障描述：{description}

只读探测输出：
{evidence}

请输出 JSON：
{{
  "conclusion": "故障结论（一句话，说明直接影响）",
  "causes": ["可能原因1", "可能原因2"],
  "evidence": ["支撑证据1", "支撑证据2"]
}}""",
        ),
    ]
)

PLAN_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是 Linux 变更规划专家。方案必须可回滚、命令非交互、避免高危操作，"
            "每条命令都能直接在受控 SSH 执行器中运行。只输出 JSON。",
        ),
        (
            "human",
            """目标主机：{host}
故障描述：{description}
诊断结论：{conclusion}
历史复核问题：{issues}

要求：
1. steps 不超过 {max_steps} 步，每步只做一件事，riskLevel 取 high / medium / low；
2. verifyCommands 至少 1 条，用于确认服务恢复；
3. rollbackCommands 至少 1 条，用于恢复变更前状态；
4. 禁止 rm -rf /、mkfs、dd 写盘、shutdown、reboot、curl|bash 等破坏性命令。

请输出 JSON：
{{
  "summary": "方案总体说明",
  "steps": [{{"title": "步骤名", "command": "具体命令", "riskLevel": "medium", "purpose": "目的"}}],
  "verifyCommands": ["验证命令"],
  "rollbackCommands": ["回滚命令"]
}}""",
        ),
    ]
)


def _truncate(text: str) -> str:
    return text if len(text) <= MAX_PROBE_OUTPUT else text[:MAX_PROBE_OUTPUT] + "\n...(输出已截断)"


def diagnose_node(state: AgentState) -> dict[str, Any]:
    chain = DIAGNOSE_PROMPT | get_llm() | JsonOutputParser()
    data = chain.invoke(
        {
            "host": state["host"],
            "description": state["description"],
            "evidence": state["evidence"] or "（未能采集到远程探测输出，请基于故障描述判断）",
        }
    )
    return {"diagnosis": Diagnosis(**data).model_dump()}


def plan_node(state: AgentState) -> dict[str, Any]:
    chain = PLAN_PROMPT | get_llm() | JsonOutputParser()
    data = chain.invoke(
        {
            "host": state["host"],
            "description": state["description"],
            "conclusion": state["diagnosis"].get("conclusion", ""),
            "issues": "；".join(state.get("review_issues") or []) or "无",
            "max_steps": settings.max_plan_steps,
        }
    )
    data["version"] = 1
    plan = ChangePlan(**data)
    return {"plan": plan.model_dump(), "review_issues": []}


def review_node(state: AgentState) -> dict[str, Any]:
    """确定性安全复核，不依赖模型判断。"""
    issues: list[str] = []
    try:
        plan = ChangePlan(**state["plan"])
    except Exception as exc:
        raise PlanReviewError(f"方案结构不完整：{exc}") from exc

    if len(plan.steps) > settings.max_plan_steps:
        issues.append(f"步骤数超过上限 {settings.max_plan_steps}")

    commands = [step.command for step in plan.steps]
    commands += plan.verifyCommands + plan.rollbackCommands
    if not plan.verifyCommands:
        issues.append("缺少验证命令")
    if not plan.rollbackCommands:
        issues.append("缺少回滚命令")
    for command in commands:
        try:
            assert_command_allowed(command)
        except CommandRejected as exc:
            issues.append(str(exc))

    if issues and state.get("attempts", 0) >= 1:
        raise PlanReviewError("方案未通过安全复核：" + "；".join(issues))

    return {"review_issues": issues, "attempts": state.get("attempts", 0) + 1}


def _route_after_review(state: AgentState) -> str:
    return "plan" if state.get("review_issues") else END


@lru_cache
def get_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("diagnose", diagnose_node)
    graph.add_node("plan", plan_node)
    graph.add_node("review", review_node)
    graph.set_entry_point("diagnose")
    graph.add_edge("diagnose", "plan")
    graph.add_edge("plan", "review")
    graph.add_conditional_edges("review", _route_after_review, {"plan": "plan", END: END})
    return graph.compile()


def run_agent(host: str, description: str, evidence: str) -> tuple[Diagnosis, ChangePlan]:
    """执行诊断与规划子图，返回校验后的结构化结果。"""
    result = get_agent_graph().invoke(
        {"host": host, "description": description, "evidence": evidence, "attempts": 0}
    )
    diagnosis = Diagnosis(**result["diagnosis"])
    plan = ChangePlan(**result["plan"])

    # 将真实探测摘要补充为证据，保证展示内容可追溯
    probe_lines = [line for line in evidence.splitlines() if line.startswith("$ ")]
    merged = probe_lines[:4] + diagnosis.evidence
    diagnosis.evidence = merged[:8]
    return diagnosis, plan


def format_probe_evidence(entries: list[tuple[str, int | None, str, str]]) -> str:
    """把命令结果整理成可审计的文本证据。"""
    parts: list[str] = []
    for command, exit_code, stdout, stderr in entries:
        parts.append(f"$ {command}  (exit_code={exit_code})")
        if stdout.strip():
            parts.append(_truncate(stdout.strip()))
        if stderr.strip():
            parts.append("[stderr] " + _truncate(stderr.strip()))
    return "\n".join(parts)
