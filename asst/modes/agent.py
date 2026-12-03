"""'##' - agent that works towards a goal: proposes commands, the user approves or edits each one."""

import json
import shlex
import time
from pathlib import Path

from asst import runner, ui

MAX_STEPS = 20

SYSTEM = (
    "You are an agent working in the user's terminal towards a goal. Use run_command to run one "
    "shell command at a time; the user approves or edits each command and you see its output. "
    "Use non-interactive commands only (no editors or pagers; e.g. git --no-pager). "
    "Inspect before changing or deleting anything. Keep text between commands to one short sentence. "
    "When the goal is done or impossible, call finish with a short summary. "
    "Reply in the language the user writes in.\n\n{context}"
)

TOOLS = [
    {
        "name": "run_command",
        "description": "Run one shell command in the user's terminal and get its output and exit code.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "finish",
        "description": "Stop working: the goal is done or cannot be done.",
        "parameters": {
            "type": "object",
            "properties": {"summary": {"type": "string", "description": "One or two sentences for the user."}},
            "required": ["summary"],
        },
    },
]


def run(query, ctx, session, llm) -> int:
    if not query:
        ui.info("Type a goal after '##', e.g.: ## delete .log files older than a week")
        return 0

    messages = [
        {"role": "system", "content": SYSTEM.format(context=ctx.describe())},
        {"role": "user", "content": query},
    ]
    cwd, steps, start = ctx.cwd, 0, time.monotonic()
    summary = None
    last_text = ""
    ui.info(ui.EDIT_HINT)

    while summary is None and steps < MAX_STEPS:
        text, calls = ui.show_stream(llm.stream(messages, tools=TOOLS))
        messages.append(_assistant_message(text, calls))
        last_text = text.strip()
        if not calls:  # answered without a tool: the text is the final answer
            summary = last_text or "Done."
            break
        for call in calls:
            if call.name == "finish":
                summary = call.arguments.get("summary", "Done.")
                break
            steps += 1
            result, cwd = _run_command(call, cwd, ctx.shell)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})

    if summary is None:
        summary = f"Stopped after {MAX_STEPS} steps."
    # Don't print the summary twice if the model just wrote it as text.
    ui.agent_done("" if summary.strip() == last_text else summary, steps, time.monotonic() - start, llm.name)

    session.add("user", f"(agent goal) {query}")
    session.add("assistant", summary)
    if cwd != ctx.cwd and ctx.prefill_file:
        # The agent's `cd` happened in a subprocess; offer the same `cd` in the user's prompt.
        Path(ctx.prefill_file).write_text(f"cd {shlex.quote(cwd)}")
    return 0


def _run_command(call, cwd: str, shell: str) -> tuple[str, str]:
    """Let the user approve/edit the command, run it. Returns (result for the model, new cwd)."""
    if call.name != "run_command":
        return f"Unknown tool: {call.name}", cwd
    command = ui.edit_command(call.arguments.get("command", ""))
    if command is None:
        raise KeyboardInterrupt  # Ctrl+D: stop the agent
    command = command.strip()
    if not command:
        return "The user skipped this command.", cwd
    if command.startswith("#"):
        return f"The user did not run the command and said: {command.lstrip('#').strip()}", cwd

    result = runner.run(command, cwd, shell)
    ui.command_result(result.exit_code, result.seconds, result.interrupted)
    report = {"command": command, "exit_code": result.exit_code, "output": result.output}
    if result.interrupted:
        report["note"] = "The user interrupted this command."
    return json.dumps(report, ensure_ascii=False), result.cwd


def _assistant_message(text: str, calls: list) -> dict:
    message = {"role": "assistant", "content": text or None}
    if calls:
        message["tool_calls"] = [
            {"id": c.id, "type": "function",
             "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)}}
            for c in calls
        ]
    return message
