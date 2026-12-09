"""Model backends. Each has `name` and `stream(messages, tools=None)`.

stream() yields text pieces (str) as they arrive, then a ToolCall for each tool the model called.
messages use the OpenAI chat format; tools are [{"name", "description", "parameters"}].
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


DUMMY_ANSWER = """Test answer (dummy backend) to: "{question}".
This is message #{number} in this session.

Example command:

    ls -lah

For a real model: ASST_BACKEND=openai."""


class DummyLLM:
    """Fake model for tests.

    Env: ASST_DUMMY_DELAY (seconds, default 1.5), ASST_DUMMY_REPLY,
    ASST_DUMMY_COMMANDS (JSON list of commands the fake agent runs before finishing).
    """

    name = "dummy"

    def stream(self, messages: list[dict], tools: list[dict] | None = None) -> Iterator[str | ToolCall]:
        delay = float(os.environ.get("ASST_DUMMY_DELAY", "1.5"))
        time.sleep(delay)
        if tools:
            yield from self._agent_step(messages)
            return
        users = [m["content"] for m in messages if m["role"] == "user"]
        answer = os.environ.get("ASST_DUMMY_REPLY") or DUMMY_ANSWER.format(
            question=users[-1] if users else "", number=len(users))
        for piece in re.split(r"(\s+)", answer):
            yield piece
            if delay:
                time.sleep(0.02)

    def _agent_step(self, messages: list[dict]) -> Iterator[str | ToolCall]:
        commands = json.loads(os.environ.get("ASST_DUMMY_COMMANDS", '["echo hello-from-agent"]'))
        step = sum(1 for m in messages if m["role"] == "tool")
        if step < len(commands):
            yield f"Step {step + 1}."
            yield ToolCall(f"call_{step}", "run_command", {"command": commands[step]})
        else:
            yield ToolCall("call_done", "finish", {"summary": f"Dummy agent finished after {step} step(s)."})


class OpenAILLM:
    """OpenAI Chat Completions with streaming (stdlib only). Works with any compatible server, e.g. Ollama.

    Env: ASST_MODEL, ASST_BASE_URL, ASST_API_KEY (or OPENAI_API_KEY),
    ASST_REASONING_EFFORT (empty = don't send, for models without reasoning).
    """

    def __init__(self):
        self.model = os.environ.get("ASST_MODEL", "gpt-5.5")
        self.name = self.model
        self.base_url = os.environ.get("ASST_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.api_key = os.environ.get("ASST_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        self.effort = os.environ.get("ASST_REASONING_EFFORT", "low")

    def stream(self, messages: list[dict], tools: list[dict] | None = None) -> Iterator[str | ToolCall]:
        if not self.api_key and "api.openai.com" in self.base_url:
            raise RuntimeError("no API key: set OPENAI_API_KEY (or ASST_BACKEND=dummy)")
        body = {"model": self.model, "messages": messages, "stream": True}
        if self.effort:
            # Chat Completions rejects tools combined with reasoning on gpt-5.5 (the Responses API allows it).
            body["reasoning_effort"] = "none" if tools else self.effort
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
            body["parallel_tool_calls"] = False
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        try:
            response = urllib.request.urlopen(request, timeout=120)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"API error {e.code}: {_error_message(e)}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"cannot connect to {self.base_url}: {e.reason}") from None

        with response:
            if not tools:
                yield from parse_sse(response)
                return
            parts, calls = [], []
            for event in parse_sse(response):
                (parts if isinstance(event, str) else calls).append(event)
            text = "".join(parts)
            if not calls:
                calls = extract_text_tool_calls(text, tools)
                if calls:
                    text = ""
            if text:
                yield text
            yield from calls


def parse_sse(lines: Iterable[bytes]) -> Iterator[str | ToolCall]:
    """Parse an OpenAI streaming response: lines "data: {json}" ending with "data: [DONE]".
    Tool calls arrive in fragments (name and JSON arguments split across chunks)."""
    calls: dict[int, dict] = {}
    for raw in lines:
        line = raw.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if data == "[DONE]":
            break
        for choice in json.loads(data).get("choices", []):
            delta = choice.get("delta") or {}
            if delta.get("content"):
                yield delta["content"]
            for fragment in delta.get("tool_calls") or []:
                call = calls.setdefault(fragment.get("index", 0), {"id": "", "name": "", "arguments": ""})
                call["id"] = fragment.get("id") or call["id"]
                function = fragment.get("function") or {}
                call["name"] += function.get("name") or ""
                call["arguments"] += function.get("arguments") or ""
    for index in sorted(calls):
        call = calls[index]
        try:
            arguments = json.loads(call["arguments"] or "{}")
        except json.JSONDecodeError:
            arguments = {}
        yield ToolCall(call["id"], call["name"], arguments)


def extract_text_tool_calls(text: str, tools: list[dict]) -> list[ToolCall]:
    """Fallback: some models write the tool call as JSON text instead of using tool_calls."""
    names = {t["name"] for t in tools}
    decoder, calls, i = json.JSONDecoder(), [], 0
    while (start := text.find("{", i)) != -1:
        try:
            item, i = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            i = start + 1
            continue
        args = item.get("arguments", {}) if isinstance(item, dict) else {}
        if isinstance(item, dict) and item.get("name") in names and isinstance(args, dict):
            args = {k: v["value"] if isinstance(v, dict) and "value" in v else v
                    for k, v in args.items()}
            calls.append(ToolCall(f"text_call_{len(calls)}", item["name"], args))
    return calls


def _error_message(e: urllib.error.HTTPError) -> str:
    try:
        return json.loads(e.read())["error"]["message"]
    except Exception:
        return e.reason


BACKENDS = {"openai": OpenAILLM, "dummy": DummyLLM}


def get_llm():
    name = os.environ.get("ASST_BACKEND", "openai")
    if name not in BACKENDS:
        raise ValueError(f"unknown backend '{name}' (available: {', '.join(BACKENDS)})")
    return BACKENDS[name]()
