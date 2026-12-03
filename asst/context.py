"""What the shell tells us about itself."""

from dataclasses import dataclass, field


@dataclass
class ShellContext:
    shell: str = "zsh"
    cwd: str = ""
    last_exit: int = 0
    history: list[str] = field(default_factory=list)  # oldest first
    prefill_file: str = ""  # write a command here to put it into the next prompt

    def describe(self) -> str:
        history = "\n".join(self.history) or "(none)"
        return (
            f"Shell: {self.shell}\n"
            f"Directory: {self.cwd}\n"
            f"Exit code of the last command: {self.last_exit}\n"
            f"Recent commands (oldest first):\n{history}"
        )
