from dataclasses import dataclass

import paramiko

from ..config import settings


class SSHError(RuntimeError):
    pass


@dataclass
class CommandResult:
    exit_code: int | None
    stdout: str
    stderr: str


class SSHExecutor:
    """受控 SSH 执行器：凭据仅来自服务端配置，命令逐条执行并返回原始结果。"""

    def __init__(self, host: str, username: str | None = None) -> None:
        self.host = host
        self.username = username or settings.ssh_username
        self._client: paramiko.SSHClient | None = None

    def __enter__(self) -> "SSHExecutor":
        self.connect()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def connect(self) -> None:
        if not self.username:
            raise SSHError("未提供 SSH 账号，请检查任务账号或配置 SSH_USERNAME")

        client = paramiko.SSHClient()
        # 演示环境便于接入；生产建议改为加载固定 known_hosts
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=self.host,
                port=settings.ssh_port,
                username=self.username,
                password=settings.ssh_password or None,
                key_filename=settings.ssh_key_path or None,
                timeout=settings.ssh_connect_timeout,
                banner_timeout=settings.ssh_connect_timeout,
                auth_timeout=settings.ssh_connect_timeout,
                look_for_keys=False,
                allow_agent=False,
            )
        except Exception as exc:  # paramiko 异常类型较多，统一转为业务错误
            client.close()
            raise SSHError(f"SSH 连接 {self.host} 失败：{exc}") from exc
        self._client = client

    def run(self, command: str, timeout: int | None = None) -> CommandResult:
        if self._client is None:
            raise SSHError("SSH 连接尚未建立")

        try:
            _, stdout, stderr = self._client.exec_command(
                command, timeout=timeout or settings.ssh_command_timeout
            )
            out = stdout.read().decode("utf-8", errors="replace")
            err = stderr.read().decode("utf-8", errors="replace")
            exit_code = stdout.channel.recv_exit_status()
        except Exception as exc:
            raise SSHError(f"命令执行失败：{exc}") from exc

        return CommandResult(exit_code=exit_code, stdout=out, stderr=err)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
