"""Events 事件系统 — 参考 pi-mono events.ts
- 工作区 events/ 目录下放 JSON 事件文件
- 三种类型：immediate（立即触发）/ one-shot（定时触发一次）/ periodic（cron 定时循环）
- Agent 或用户可以通过 bash 创建事件文件
"""
import json
import os
import threading
import time
from pathlib import Path
from datetime import datetime


class EventsWatcher:
    """定时任务监视器：扫描 events/ 目录，触发到期事件"""

    def __init__(self, workspace: str, on_event=None):
        self.workspace = Path(workspace)
        self.events_dir = self.workspace / "events"
        self.events_dir.mkdir(parents=True, exist_ok=True)
        self.on_event = on_event  # 回调：on_event(text) 处理触发的事件
        self._running = False
        self._thread = None
        # 已触发记录，防止重复触发
        self._triggered = set()

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print(f"[events] 监视器已启动，监听 {self.events_dir}")

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            try:
                self._check_events()
            except Exception as e:
                print(f"[events] 检查出错: {e}")
            time.sleep(5)  # 每 5 秒检查一次

    def _check_events(self):
        if not self.events_dir.exists():
            return
        now = time.time()
        for f in self.events_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue

            event_type = data.get("type", "immediate")
            text = data.get("text", "")

            # 立即触发：看到就触发，然后删除
            if event_type == "immediate":
                if self._trigger(f, data):
                    self._fire(text, "immediate")
                    self._delete(f)
                continue

            # 一次性定时：at 时间触发一次
            if event_type == "one-shot":
                at = data.get("at")
                if not at:
                    self._delete(f)
                    continue
                try:
                    target = datetime.fromisoformat(at).timestamp()
                except ValueError:
                    self._delete(f)
                    continue
                if now >= target and f.name not in self._triggered:
                    self._triggered.add(f.name)
                    self._fire(text, "one-shot")
                    self._delete(f)
                continue

            # 周期触发：schedule 字段（格式 "HH:MM" 每日触发）
            if event_type == "periodic":
                schedule = data.get("schedule", "")
                if ":" in schedule:
                    hh, mm = schedule.split(":")
                    current = datetime.now()
                    key = f"{f.name}-{current.strftime('%Y-%m-%d')}"
                    if int(current.hour) == int(hh) and int(current.minute) == int(mm) and key not in self._triggered:
                        self._triggered.add(key)
                        self._fire(text, "periodic")

    def _trigger(self, f: Path, data) -> bool:
        """判断是否触发（防抖：5 秒内同文件不重复）"""
        key = f.name
        if key in self._triggered:
            return False
        self._triggered.add(key)
        return True

    def _fire(self, text: str, event_type: str):
        print(f"\n[events] ⏰ 定时任务触发（{event_type}）: {text}")
        if self.on_event:
            self.on_event(text)

    def _delete(self, f: Path):
        try:
            f.unlink()
        except OSError:
            pass


def create_event(workspace: str, event_type: str, text: str, **kwargs):
    """创建事件文件（供 bash 或外部调用）"""
    events_dir = Path(workspace) / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    data = {"type": event_type, "text": text}
    data.update(kwargs)
    # 用时间戳 + 微秒 + 自增序号保证文件名唯一
    import random
    ts = int(time.time() * 1_000_000)  # 微秒级
    suffix = random.randint(1000, 9999)
    fname = f"{ts}_{suffix}_{event_type}.json"
    path = events_dir / fname
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)
