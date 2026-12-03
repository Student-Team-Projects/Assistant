"""Conversation memory: one file per shell (session id = shell PID)."""

import json
import os
from pathlib import Path

MAX_MESSAGES = 20  # how many past messages are sent to the model


def sessions_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/asst-{os.getuid()}"
    return Path(base) / "asst"


class Session:
    def __init__(self, session_id: str = ""):
        self.path = sessions_dir() / f"{session_id}.jsonl" if session_id else None

    def messages(self) -> list[dict]:
        if self.path is None or not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines()[-MAX_MESSAGES:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # skip a damaged line instead of failing
        return out

    def add(self, role: str, content: str) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"role": role, "content": content}, ensure_ascii=False) + "\n")
