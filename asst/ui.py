"""Everything the user sees: spinner, streamed answers, agent steps."""

import random
import sys
import threading
import time
from collections.abc import Iterable

FRAMES = "·✢✳✶✻✽✻✶✳✢"
WORDS = ["Cooking", "Brewing", "Simmering", "Stirring", "Seasoning", "Baking"]


def _tty() -> bool:
    return sys.stdout.isatty()


def _style(code: str, text: str) -> str:
    return f"\x1b[{code}m{text}\x1b[0m" if _tty() else text


def dim(text: str) -> str:
    return _style("2", text)


def info(text: str) -> None:
    print(_style("36", text))


def error(text: str) -> None:
    print(_style("31", f"asst: {text}"), file=sys.stderr)


class Spinner:
    """'✻ Cooking… 3s (Ctrl+C to stop)' on one line until stop(). No-op without a terminal."""

    def __init__(self):
        self.enabled = _tty()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.start_time = time.monotonic()
        self.first_word = random.randrange(len(WORDS))  # different word each question

    def start(self) -> "Spinner":
        if self.enabled:
            sys.stdout.write("\x1b[?25l")  # hide cursor
            self._thread.start()
        return self

    def _run(self) -> None:
        i = 0
        while not self._stop.is_set():
            secs = int(time.monotonic() - self.start_time)
            word = WORDS[(self.first_word + secs // 3) % len(WORDS)]
            frame = FRAMES[i % len(FRAMES)]
            line = f"{_style('33', frame + ' ' + word + '…')} {secs}s {dim('(Ctrl+C to stop)')}"
            sys.stdout.write("\r\x1b[2K" + line)
            sys.stdout.flush()
            i += 1
            self._stop.wait(0.1)

    def stop(self) -> None:
        if self.enabled and not self._stop.is_set():
            self._stop.set()
            self._thread.join()
            sys.stdout.write("\r\x1b[2K\x1b[?25h")  # clear line, show cursor
            sys.stdout.flush()


def show_stream(events: Iterable) -> tuple[str, list]:
    """Spinner until the model starts answering, then print text as it arrives.
    Returns (full text, tool calls)."""
    spinner = Spinner().start()
    parts: list[str] = []
    calls = []
    try:
        for event in events:
            spinner.stop()
            if isinstance(event, str):
                parts.append(event)
                sys.stdout.write(event)
                sys.stdout.flush()
            else:
                calls.append(event)
    finally:
        spinner.stop()
    text = "".join(parts)
    if text and not text.endswith("\n"):
        print()
    return text, calls


def stream_answer(chunks: Iterable[str], model: str) -> str:
    start = time.monotonic()
    answer, _ = show_stream(chunks)
    print(dim(f"{time.monotonic() - start:.1f}s · {model}"))
    return answer


EDIT_HINT = "Enter: run · edit freely · empty: skip · '# text': tell the agent · Ctrl+C: stop"


def edit_command(command: str) -> str | None:
    """Show the agent's command as an editable line. Returns the edited line, or None on Ctrl+D."""
    import readline  # stdlib; enables arrow keys and line editing in input()

    prompt = "\001\x1b[33m\002▶ \001\x1b[0m\002" if _tty() else "▶ "
    readline.set_pre_input_hook(lambda: (readline.insert_text(command), readline.redisplay()))
    try:
        return input(prompt)
    except EOFError:
        print()
        return None
    finally:
        readline.set_pre_input_hook()


def command_result(exit_code: int, seconds: float, interrupted: bool) -> None:
    status = "interrupted" if interrupted else f"exit {exit_code}"
    text = f"  {status} · {seconds:.1f}s"
    print(_style("31", text) if exit_code or interrupted else dim(text))


def agent_done(summary: str, steps: int, seconds: float, model: str) -> None:
    if summary:
        print(_style("32", f"✔ {summary}"))
    print(_style("32", "✔ ") + dim(f"{steps} step(s) · {seconds:.1f}s · {model}"))
