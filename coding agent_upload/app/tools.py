"""CodingAgent 工具注册 — 参考 pi-mono 工具集 + 沙箱执行 + HITL 确认"""
import os
import subprocess
from pathlib import Path
from langchain_core.tools import tool

from .sandbox import HostExecutor

# 工作区根目录（Agent 只能在这个目录下操作）
WORKSPACE = Path(os.getcwd()).resolve() if "WORKSPACE" not in os.environ else Path(os.environ["WORKSPACE"]).resolve()

# 执行器（沙箱）：默认 host，可通过 SANDBOX 环境变量切换为 docker:<container>
_executor = None


def get_executor():
    global _executor
    if _executor is None:
        from .sandbox import parse_sandbox_arg
        _executor = parse_sandbox_arg(os.getenv("SANDBOX", "host"), str(WORKSPACE))
    return _executor


# 危险命令模式：即使 AUTO_APPROVE=true 也强制确认
DANGEROUS_CMDS = ["rm -rf", "rm -r", "sudo ", "mkfs", "dd if=", "git push --force",
                  "git push -f", "chmod 777", ": >", "> /dev/sda", "shutdown", "reboot"]


def _is_dangerous(command: str) -> bool:
    """检查命令是否危险（删除/提权/强制推送等）"""
    cmd = command.lower()
    return any(d in cmd for d in DANGEROUS_CMDS)


def _confirm(action: str, detail: str, command: str = None) -> bool:
    """危险操作确认。
    - AUTO_APPROVE=true 时自动通过
    - 但危险命令（rm -rf 等）即使 auto 模式也强制确认
    每次运行时读取环境变量，保证 CLI 的 auto 切换即时生效。"""
    auto = os.getenv("AUTO_APPROVE", "false").lower() == "true"
    dangerous = command is not None and _is_dangerous(command)

    if auto and not dangerous:
        return True
    if dangerous:
        print(f"\n  🚨 危险命令！即使自动批准模式也需要确认: {command[:60]}")
    else:
        print(f"\n  ⚠️ 需要确认: {action}")

    print(f"     {detail}")
    choice = input("     输入 yes 批准 / no 拒绝: ").strip().lower()
    return choice == "yes"


def _safe_path(p: str) -> Path:
    """把相对路径解析为工作区内的绝对路径，防止 Agent 越界访问"""
    full = Path(p)
    if not full.is_absolute():
        full = WORKSPACE / full
    full = full.resolve()
    # 越界检查：路径必须在工作区内
    if not str(full).startswith(str(WORKSPACE)):
        raise PermissionError(f"路径 {p} 在工作区之外，已阻止")
    return full


@tool("read", description="读取文件内容。支持 offset/limit 分页读取大文件。")
def read_file(path: str, offset: int = 0, limit: int = 200) -> str:
    """读取文件，返回指定行范围（默认前 200 行）。"""
    full = _safe_path(path)
    if not full.exists():
        return f"文件不存在: {path}"
    if full.is_dir():
        return f"{path} 是目录，请用 ls 列出内容"
    try:
        lines = full.read_text(encoding="utf-8").splitlines()
        selected = lines[offset:offset + limit]
        result = "\n".join(f"{i + offset + 1}: {line}" for i, line in enumerate(selected))
        total = len(lines)
        return f"文件共 {total} 行，显示 {offset + 1}-{min(offset + limit, total)} 行：\n{result}"
    except Exception as e:
        return f"读取失败: {e}"


@tool("write", description="创建或覆盖写入文件。注意：此操作会覆盖已有文件，请先 read 确认。")
def write_file(path: str, content: str) -> str:
    """写入文件（覆盖）。"""
    if not _confirm("write_file", f"写入 {path}（{len(content)} 字符）"):
        return "用户拒绝了写入操作"
    full = _safe_path(path)
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(content, encoding="utf-8")
    return f"已写入 {path}（{len(content)} 字符）"


@tool("edit", description="编辑文件：把 old_text 替换为 new_text（只替换第一个匹配）。")
def edit_file(path: str, old_text: str, new_text: str) -> str:
    """在文件中做精确替换。old_text 必须能唯一匹配。"""
    if not _confirm("edit_file", f"编辑 {path}，替换 {old_text[:40]}..."):
        return "用户拒绝了编辑操作"
    full = _safe_path(path)
    if not full.exists():
        return f"文件不存在: {path}"
    content = full.read_text(encoding="utf-8")
    if old_text not in content:
        return f"未找到要替换的内容: {old_text[:50]}..."
    new_content = content.replace(old_text, new_text, 1)
    full.write_text(new_content, encoding="utf-8")
    return f"已替换 1 处"


@tool("bash", description="执行 Shell 命令（在沙箱中执行）。注意：命令可能修改工作区文件，可能有副作用。")
def run_bash(command: str, timeout: int = 30) -> str:
    """在沙箱中执行 shell 命令，返回输出。危险命令（rm -rf 等）强制确认。"""
    if not _confirm("run_bash", command[:80], command=command):
        return "用户拒绝了命令执行"
    return get_executor().exec(command, timeout)


@tool("ls", description="列出目录内容。")
def list_dir(path: str = ".") -> str:
    """列出目录内容。"""
    full = _safe_path(path)
    if not full.exists():
        return f"目录不存在: {path}"
    items = sorted(full.iterdir())
    lines = []
    for item in items[:100]:
        kind = "📁" if item.is_dir() else "📄"
        size = "" if item.is_dir() else f"  {item.stat().st_size}B"
        lines.append(f"{kind} {item.name}{size}")
    if len(items) > 100:
        lines.append(f"... 还有 {len(items) - 100} 项未显示")
    return "\n".join(lines)


@tool("grep", description="在目录中搜索文本内容（支持正则）。")
def grep_text(pattern: str, glob: str = "*.py") -> str:
    """搜索文件内容。"""
    import re, fnmatch
    results = []
    regex = re.compile(pattern)
    for root, dirs, files in os.walk(WORKSPACE):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "sessions")]
        for name in files:
            if glob != "*" and not fnmatch.fnmatch(name, glob):
                continue
            fp = Path(root) / name
            try:
                for i, line in enumerate(fp.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if regex.search(line):
                        rel = fp.relative_to(WORKSPACE)
                        results.append(f"{rel}:{i}: {line.strip()[:120]}")
            except Exception:
                continue
    if not results:
        return f"未找到匹配: {pattern}"
    return "\n".join(results[:50])


@tool("find", description="按文件名查找文件（支持通配符，如 *.py、test_*.py）。")
def find_file(pattern: str) -> str:
    """按文件名模式查找文件。"""
    results = []
    for root, dirs, files in os.walk(WORKSPACE):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "sessions")]
        for name in files:
            if Path(name).match(pattern):
                rel = Path(root).relative_to(WORKSPACE) / name
                results.append(str(rel))
    if not results:
        return f"未找到文件: {pattern}"
    return "\n".join(results[:50])


# 交付目录：Agent 产出的文件放到这里，方便用户取用
DELIVERY_DIR = Path(os.getenv("DELIVERY_DIR", str(WORKSPACE / "deliverables")))


@tool("attach", description="把工作区中的文件标记为交付物（复制到 deliverables 目录），用于交付给用户。")
def attach_file(path: str) -> str:
    """把文件复制到交付目录，Agent 产出物交付。"""
    full = _safe_path(path)
    if not full.exists():
        return f"文件不存在: {path}"
    if full.is_dir():
        return f"不能交付目录: {path}，请交付具体文件"
    DELIVERY_DIR.mkdir(parents=True, exist_ok=True)
    import shutil
    target = DELIVERY_DIR / full.name
    shutil.copy2(full, target)
    return f"已交付: {full.name} → {target}"


def get_tools() -> list:
    """返回所有工具（Agent 引擎用）"""
    return [read_file, write_file, edit_file, run_bash, list_dir, grep_text, find_file, attach_file]
