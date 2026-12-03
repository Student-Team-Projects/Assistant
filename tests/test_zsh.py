"""End-to-end: a real interactive zsh with shell/asst.zsh, driven through a pseudo-terminal."""

import os
import pty
import select
import shutil
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ASST_ZSH = ROOT / "shell" / "asst.zsh"

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")


class Zsh:
    def __init__(self, tmp_path, **env):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execvpe("zsh", ["zsh", "-f", "-i"], {
                "PATH": os.environ["PATH"], "HOME": str(tmp_path), "TERM": "xterm",
                "PS1": "$ ", "XDG_RUNTIME_DIR": str(tmp_path), "ASST_BACKEND": "dummy", **env,
            })
        self.out = b""
        self.send(f'source "{ASST_ZSH}"; echo READY\r')
        self.expect(b"READY\r\n")

    def send(self, text: str):
        os.write(self.fd, text.encode())

    def expect(self, marker: bytes, timeout: float = 15) -> bytes:
        end = time.time() + timeout
        while marker not in self.out and time.time() < end:
            if select.select([self.fd], [], [], 0.1)[0]:
                try:
                    self.out += os.read(self.fd, 4096)
                except OSError:
                    break
        assert marker in self.out, f"{marker!r} not in {self.out[-2000:]!r}"
        before, _, self.out = self.out.partition(marker)
        return before

    def close(self):
        self.send("exit\r")
        os.close(self.fd)
        os.waitpid(self.pid, 0)


@pytest.fixture
def zsh(tmp_path):
    shells = []

    def start(**env):
        shells.append(Zsh(tmp_path, **env))
        return shells[-1]
    yield start
    for s in shells:
        s.close()


def test_question_shows_answer(zsh):
    z = zsh(ASST_DUMMY_DELAY="0")
    z.send("# hello world\r")
    z.expect(b'"hello world"')
    z.expect(b"dummy")


def test_question_stays_in_history_and_normal_commands_work(zsh):
    z = zsh(ASST_DUMMY_DELAY="0")
    z.send("# q1\r")
    z.expect(b"dummy")
    z.send("echo normal-$((1+1)); fc -ln -1 -1\r")
    z.expect(b"normal-2\r\n# q1\r\n")


def test_spinner_and_ctrl_c(zsh):
    z = zsh(ASST_DUMMY_DELAY="10")
    z.send("# slow\r")
    z.expect(b"(Ctrl+C to stop)")  # spinner is on screen
    z.send("\x03")
    z.expect(b"Interrupted")
    z.send("echo alive\r")
    z.expect(b"alive\r\n")


def test_agent_runs_command_and_hands_over_cd(zsh, tmp_path):
    (tmp_path / "work").mkdir()
    z = zsh(ASST_DUMMY_DELAY="0", ASST_DUMMY_COMMANDS=f'["cd {tmp_path}/work", "echo agent-was-here"]')
    z.send("## do something\r")
    z.expect(b"cd ")             # first command shown in the editable line
    z.send("\r")                 # approve
    z.expect(b"echo agent-was-here")
    z.send("\r")
    z.expect(b"agent-was-here\r\n")
    z.expect(b"finished after 2 step(s)")
    z.expect(f"cd {tmp_path}/work".encode())   # handed over into the next prompt
    z.send("\r")
    z.send("pwd\r")
    z.expect(f"\r\n{tmp_path}/work\r\n".encode())


def test_session_memory_across_questions(zsh):
    z = zsh(ASST_DUMMY_DELAY="0")
    z.send("# one\r")
    z.expect(b"dummy")
    z.send("# two\r")
    z.expect(b"message #2")
