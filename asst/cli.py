"""Entry point, called by the shell integration (shell/asst.zsh).

    asst [--session ID] [--cwd DIR] [--exit N] [--history TEXT] [--shell NAME] [--prefill-file PATH] LINE

LINE is what the user typed, with the prefix ('# ...', '## ...').
Output goes straight to the terminal. Exit code: 0 ok, 1 error, 2 not a prompt, 130 Ctrl+C.
"""

import argparse
import os

from asst import ui
from asst.context import ShellContext
from asst.llm import get_llm
from asst.modes import agent, chat
from asst.session import Session

# prefix -> mode; longer prefixes are checked first
MODES = {
    "##": agent.run,
    "#": chat.run,
}


def find_mode(line: str):
    """Return (mode, query without prefix) or None."""
    line = line.strip()
    for prefix in sorted(MODES, key=len, reverse=True):
        if line.startswith(prefix):
            return MODES[prefix], line[len(prefix):].strip()
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="asst", description="AI assistant in the shell")
    p.add_argument("line", help="the line the user typed, including the prefix")
    p.add_argument("--session", default="", help="session id (shell PID); empty = no memory")
    p.add_argument("--cwd", default=os.getcwd())
    p.add_argument("--exit", type=int, default=0, dest="last_exit")
    p.add_argument("--history", default="", help="recent commands, one per line")
    p.add_argument("--shell", default="zsh")
    p.add_argument("--prefill-file", default="", help="file for a command to put into the next prompt")
    args = p.parse_args(argv)

    found = find_mode(args.line)
    if found is None:
        return 2
    mode, query = found

    history = [h.strip() for h in args.history.splitlines() if h.strip()]
    if history and history[-1] == args.line.strip():
        history.pop()  # the question itself is already in history; don't send it twice
    ctx = ShellContext(shell=args.shell, cwd=args.cwd, last_exit=args.last_exit, history=history,
                       prefill_file=args.prefill_file)

    try:
        return mode(query, ctx, Session(args.session), get_llm())
    except KeyboardInterrupt:
        print()
        ui.info("Interrupted.")
        return 130
    except Exception as e:  # never show a traceback in the user's terminal
        ui.error(str(e))
        return 1
