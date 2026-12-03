import pytest

from asst.cli import find_mode, main
from asst.modes import agent, chat


@pytest.fixture(autouse=True)
def fast_dummy(monkeypatch, tmp_path):
    monkeypatch.setenv("ASST_BACKEND", "dummy")
    monkeypatch.setenv("ASST_DUMMY_DELAY", "0")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))  # sessions go to a temp dir


@pytest.mark.parametrize("line, mode, query", [
    ("# big files", chat.run, "big files"),
    ("  #   big files ", chat.run, "big files"),
    ("#", chat.run, ""),
    ("## clean logs", agent.run, "clean logs"),
])
def test_find_mode(line, mode, query):
    assert find_mode(line) == (mode, query)


def test_not_a_prompt():
    assert find_mode("ls -la") is None
    assert main(["ls -la"]) == 2


def test_chat_prints_answer_and_time(capsys):
    assert main(["# big files"]) == 0
    out = capsys.readouterr().out
    assert "big files" in out
    assert out.rstrip().endswith("· dummy")


def test_session_remembers_conversation(capsys):
    main(["--session", "42", "# first"])
    main(["--session", "42", "# second"])
    assert "message #2" in capsys.readouterr().out


def test_no_session_no_memory(capsys):
    main(["# first"])
    main(["# second"])
    assert "message #2" not in capsys.readouterr().out


def test_unknown_backend_is_error(capsys, monkeypatch):
    monkeypatch.setenv("ASST_BACKEND", "nope")
    assert main(["# x"]) == 1
    assert "nope" in capsys.readouterr().err


def test_ctrl_c(capsys, monkeypatch):
    def interrupted(*args):
        raise KeyboardInterrupt
    monkeypatch.setitem(__import__("asst.cli").cli.MODES, "#", interrupted)
    assert main(["# x"]) == 130
    assert "Interrupted" in capsys.readouterr().out
