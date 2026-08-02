"""沙箱隔离 — 参考 pi-mono sandbox.ts，支持 host 和 docker 两种执行模式

- host 模式：命令直接在宿主机执行（开发方便）
- docker 模式：命令通过 docker exec 在容器里执行（生产安全，Agent 无法破坏宿主机）
"""
import os
import subprocess
from typing import Optional


class Executor:
    """执行器接口"""

    def exec(self, command: str, timeout: int = 30) -> str:
        raise NotImplementedError

    def get_workspace_path(self, host_path: str) -> str:
        """把宿主机路径转换为执行环境内的路径"""
        raise NotImplementedError


class HostExecutor(Executor):
    """直接在本机执行（开发模式）"""

    def __init__(self, workspace: str):
        self.workspace = workspace

    def exec(self, command: str, timeout: int = 30) -> str:
        try:
            result = subprocess.run(
                command, shell=True, capture_output=True, text=True, timeout=timeout,
                cwd=self.workspace, encoding="utf-8", errors="ignore",
            )
            output = result.stdout[-3000:]
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr[-1000:]}"
            return f"退出码: {result.returncode}\n{output}"
        except subprocess.TimeoutExpired:
            return f"命令超时（{timeout}s），已终止"
        except Exception as e:
            return f"执行失败: {e}"

    def get_workspace_path(self, host_path: str) -> str:
        return host_path


class DockerExecutor(Executor):
    """通过 docker exec 在容器里执行（生产模式，Agent 隔离在容器内）"""

    def __init__(self, container: str, workspace: str):
        self.container = container
        self.workspace = workspace

    def exec(self, command: str, timeout: int = 30) -> str:
        # 包装成 docker exec <container> sh -c '<command>'
        escaped = command.replace("'", "'\\''")
        docker_cmd = f"docker exec {self.container} sh -c '{escaped}'"
        try:
            result = subprocess.run(
                docker_cmd, shell=True, capture_output=True, text=True, timeout=timeout,
                encoding="utf-8", errors="ignore",
            )
            output = result.stdout[-3000:]
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr[-1000:]}"
            return f"退出码: {result.returncode}\n{output}"
        except subprocess.TimeoutExpired:
            return f"命令超时（{timeout}s），已终止"
        except Exception as e:
            return f"执行失败: {e}"

    def get_workspace_path(self, host_path: str) -> str:
        """容器内的工作区路径固定为 /workspace"""
        if host_path.startswith(self.workspace):
            return "/workspace" + host_path[len(self.workspace):]
        return host_path


def parse_sandbox_arg(value: str, workspace: str) -> Executor:
    """解析沙箱参数：host 或 docker:<container>"""
    if value == "host" or value is None:
        return HostExecutor(workspace)
    if value.startswith("docker:"):
        container = value[len("docker:"):]
        if not container:
            raise ValueError("docker 沙箱需要容器名，如 docker:coding-agent-sandbox")
        return DockerExecutor(container, workspace)
    raise ValueError(f"无效的沙箱类型: {value}，可用 host 或 docker:<容器名>")


def validate_sandbox(executor: Executor):
    """启动前验证沙箱可用"""
    if isinstance(executor, HostExecutor):
        return True
    # Docker 模式：检查容器是否存在且在运行
    try:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", executor.container],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != 0 or result.stdout.strip() != "true":
            raise RuntimeError(
                f"容器 {executor.container} 未运行。\n"
                f"请先启动：docker start {executor.container}\n"
                f"或创建：docker run -d --name {executor.container} -v <项目目录>:/workspace alpine tail -f /dev/null"
            )
    except FileNotFoundError:
        raise RuntimeError("Docker 未安装或不在 PATH 中")
    return True
