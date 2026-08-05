"""记忆系统 — 三层

- MemoryStore: MEMORY.md 长期记忆（项目结构、跨任务经验）
- SessionStore: context.jsonl 会话记忆（LLM 上下文用）
- LogStore: log.jsonl 人类可读日志（可 grep 检索，参考 pi-mono）
"""
import json
import os
from datetime import datetime
from pathlib import Path


class MemoryStore:
    """长期记忆 — MEMORY.md"""

    def __init__(self, workspace: str):
        self.file = Path(workspace) / "MEMORY.md"

    def load(self) -> str:
        if not self.file.exists():
            return ""
        return self.file.read_text(encoding="utf-8")

    def append(self, section: str, text: str):
        content = self.load()
        content += f"\n## {section}\n{text}\n"
        self.file.write_text(content, encoding="utf-8")


class SessionStore:
    """会话记忆 — context.jsonl（给 LLM 的对话历史）"""

    def __init__(self, workspace: str, session_id: str = "default"):
        self.session_dir = Path(workspace) / "sessions"
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.session_dir / f"{session_id}.jsonl"

    def load_messages(self) -> list[dict]:
        if not self.file.exists():
            return []
        msgs = []
        for line in self.file.read_text(encoding="utf-8").strip().splitlines():
            if line:
                try:
                    msgs.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return msgs

    def append(self, role: str, content: str):
        with open(self.file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"role": role, "content": content}, ensure_ascii=False) + "\n")

    def clear(self):
        if self.file.exists():
            self.file.unlink()


class LogStore:
    """日志历史 — log.jsonl（人类可读，可 grep 检索历史对话）"""

    def __init__(self, workspace: str):
        self.workspace = Path(workspace)
        self.file = self.workspace / "log.jsonl"

    def log_message(self, role: str, text: str, is_bot: bool = False):
        """记录一条消息（参考 pi-mono log.jsonl 格式）"""
        entry = {
            "date": datetime.now().isoformat(timespec="seconds"),
            "role": role,
            "text": text,
            "isBot": is_bot,
        }
        with open(self.file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def recent(self, n: int = 30) -> list[dict]:
        """最近 n 条历史（人类可读）"""
        if not self.file.exists():
            return []
        lines = self.file.read_text(encoding="utf-8").strip().splitlines()
        results = []
        for l in lines[-n:]:
            if not l:
                continue
            try:
                results.append(json.loads(l))
            except json.JSONDecodeError:
                continue
        return results

    def search(self, keyword: str, limit: int = 10) -> list[dict]:
        """按关键词搜索历史（参考 pi-mono grep log.jsonl 的设计）"""
        if not self.file.exists():
            return []
        results = []
        for line in self.file.read_text(encoding="utf-8").strip().splitlines():
            if keyword in line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
                if len(results) >= limit:
                    break
        return results
