"""SettingsManager — 跨会话用户偏好和行为规则（参考 pi-mono settings.json）

和 MEMORY.md 的区别：
- MEMORY.md = Agent 自己写的任务记忆
- settings.json = 用户/系统设置的规则，约束 Agent 行为，跨会话生效
"""
import json
import os
import threading
from pathlib import Path


class SettingsManager:
    """管理工作区 settings.json"""

    def __init__(self, workspace: str):
        self.file = Path(workspace) / "settings.json"
        # RLock 可重入：set() 内调 _write() 不会重复加锁死锁
        self._lock = threading.RLock()

    def _read(self) -> dict:
        if not self.file.exists():
            return {}
        try:
            return json.loads(self.file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _write(self, data: dict):
        with self._lock:  # 并发安全：多个 Agent 同时写不冲突
            self.file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(self, key: str, default=None):
        return self._read().get(key, default)

    def set(self, key: str, value):
        """设置一个偏好（withLock 并发安全）"""
        with self._lock:
            data = self._read()
            data[key] = value
            self._write(data)

    def update(self, updates: dict):
        with self._lock:
            data = self._read()
            data.update(updates)
            self._write(data)

    def delete(self, key: str):
        with self._lock:
            data = self._read()
            if key in data:
                del data[key]
                self._write(data)

    def load_prompt(self) -> str:
        """把设置转成 System Prompt 片段，注入 Agent"""
        data = self._read()
        if not data:
            return ""
        lines = [f"- {k}: {v}" for k, v in data.items()]
        return "## 用户设置（必须遵守）\n" + "\n".join(lines) + "\n"

    def all(self) -> dict:
        return self._read()
