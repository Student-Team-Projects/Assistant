import json

import pytest

from asst import runner, ui
from asst.context import ShellContext
from asst.llm import DummyLLM, ToolCall, parse_sse
from asst.modes import agent
from asst.session import Session


@pytest.fixture(autouse=True)
def fast_dummy(monkeypatch):
    monkeypatch.setenv("ASST_DUMMY_DELAY", "0")


def test_runner_captures_output_exit_code_and_cwd(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    result = runner.run("echo hi; cd sub; exit 3", str(tmp_path))
    assert result.output == "hi\n"
    assert result.exit_code == 3
    assert result.cwd == str(tmp_path / "sub")
    assert capsys.readouterr().out == "hi\n"  # also shown live


def test_runner_truncates_long_output():
    text = runner.truncate("x" * 10_000)
    assert len(text) < 4100 and "characters cut" in text


def test_parse_sse_text_and_fragmented_tool_call():
    events = [
        {"choices": [{"delta": {"content": "Let me look."}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "run_command", "arguments": '{"comm'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'and": "ls"}'}}]}}]},
    ]
    lines = [f"data: {json.dumps(e)}\n".encode() for e in events] + [b"data: [DONE]\n"]
    assert list(parse_sse(lines)) == ["Let me look.", ToolCall("c1", "run_command", {"command": "ls"})]


def run_agent(tmp_path, monkeypatch, commands, *replies):
    monkeypatch.setenv("ASST_DUMMY_COMMANDS", json.dumps(commands))
    replies = list(replies)
    seen = []

    def edit(command):
        seen.append(command)
        reply = replies.pop(0)
        return command if reply == "ENTER" else reply

    monkeypatch.setattr(ui, "edit_command", edit)
    ctx = ShellContext(cwd=str(tmp_path), prefill_file=str(tmp_path / "prefill"))
    assert agent.run("goal", ctx, Session(), DummyLLM()) == 0
    return seen


def test_agent_runs_approved_commands_and_finishes(tmp_path, monkeypatch, capsys):
    seen = run_agent(tmp_path, monkeypatch, ["echo one", "echo two"], "ENTER", "ENTER")
    out = capsys.readouterr().out
    assert seen == ["echo one", "echo two"]
    assert "one\n" in out and "two\n" in out
    assert "finished after 2 step(s)" in out


def test_agent_runs_edited_command_and_skips_empty(tmp_path, monkeypatch, capsys):
    run_agent(tmp_path, monkeypatch, ["echo original", "echo skipped"], "echo edited", "")
    out = capsys.readouterr().out
    assert "edited\n" in out and "original\n" not in out and "skipped\n" not in out


def test_agent_offers_cd_to_final_directory(tmp_path, monkeypatch):
    (tmp_path / "deep").mkdir()
    run_agent(tmp_path, monkeypatch, ["cd deep"], "ENTER")
    assert (tmp_path / "prefill").read_text() == f"cd {tmp_path / 'deep'}"


def test_agent_ctrl_d_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "edit_command", lambda command: None)
    with pytest.raises(KeyboardInterrupt):
        agent.run("goal", ShellContext(cwd=str(tmp_path)), Session(), DummyLLM())
