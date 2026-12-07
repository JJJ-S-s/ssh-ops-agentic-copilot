import re

# 高危命令黑名单：无论是否审批，一律拒绝执行
FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rf][a-zA-Z]*\s+/(\s|$)", "禁止递归删除根目录"),
    (r"\brm\s+-[a-zA-Z]*[rf][a-zA-Z]*\s+/\*", "禁止递归删除根目录内容"),
    (r"\bmkfs(\.\w+)?\b", "禁止格式化文件系统"),
    (r"\bdd\b[^\n]*\bof=/dev/(sd|nvme|hd|vd)", "禁止直接写入磁盘设备"),
    (r">\s*/dev/(sd|nvme|hd|vd)", "禁止重定向写入磁盘设备"),
    (r"\b(shutdown|reboot|halt|poweroff)\b", "禁止关闭或重启主机"),
    (r"\binit\s+[06]\b", "禁止切换运行级别"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "禁止 fork 炸弹"),
    (r"\bchmod\s+(-[a-zA-Z]+\s+)*777\s+/\s*$", "禁止将根目录权限设为 777"),
    (r"\bchown\s+(-[a-zA-Z]+\s+)*\S+\s+/\s*$", "禁止修改根目录属主"),
    (r"\b(curl|wget)\b[^\n]*\|\s*(sudo\s+)?(ba|z|k)?sh\b", "禁止下载后直接执行脚本"),
    (r"\buserdel\b", "禁止删除系统用户"),
    (r"\bpasswd\s+root\b", "禁止修改 root 密码"),
    (r"\biptables\s+-F\b", "禁止清空防火墙规则"),
    (r"\bmv\s+/\S+\s+/dev/null\b", "禁止丢弃系统目录"),
]

# 允许的风险等级，防止 LLM 返回异常值
VALID_RISK_LEVELS = {"high", "medium", "low"}


class CommandRejected(RuntimeError):
    pass


def assert_command_allowed(command: str) -> None:
    """执行前二次校验，任何高危命令直接拒绝。"""
    normalized = re.sub(r"\s+", " ", command.strip())
    for pattern, reason in FORBIDDEN_PATTERNS:
        if re.search(pattern, normalized):
            raise CommandRejected(f"命令被安全策略拒绝（{reason}）：{command}")


def assert_plan_safe(commands: list[str]) -> None:
    for command in commands:
        assert_command_allowed(command)
