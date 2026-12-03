"""Runs the agent's commands: output goes live to the screen and is captured for the model."""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

MAX_OUTPUT = 4000  # characters of output sent back to the model


@dataclass
class Result:
    output: str
    exit_code: int
    cwd: str          # directory after the command, so `cd` carries over to the next step
    seconds: float
    interrupted: bool = False


def run(command: str, cwd: str, shell: str = "zsh") -> Result:
    shell = shell if shutil.which(shell) else "sh"
    with tempfile.NamedTemporaryFile("r", prefix="asst-pwd-") as pwd_file:
        # Record where the command ended up, even if it calls `exit`.
        script = f"trap 'pwd > {shlex.quote(pwd_file.name)}' EXIT\n{command}"
        start = time.monotonic()
        proc = subprocess.Popen([shell, "-c", script], cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        chunks: list[bytes] = []
        interrupted = False
        try:
            while data := os.read(proc.stdout.fileno(), 4096):
                chunks.append(data)
                sys.stdout.buffer.write(data)
                sys.stdout.flush()
        except KeyboardInterrupt:  # Ctrl+C stops this command, not the agent
            interrupted = True
            proc.kill()
        exit_code = proc.wait()
        new_cwd = pwd_file.read().strip() or cwd

    output = b"".join(chunks).decode("utf-8", errors="replace")
    if output and not output.endswith("\n"):
        print()
    return Result(truncate(output), exit_code, new_cwd, time.monotonic() - start, interrupted)


def truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    half = MAX_OUTPUT // 2
    return f"{text[:half]}\n... [{len(text) - MAX_OUTPUT} characters cut] ...\n{text[-half:]}"
