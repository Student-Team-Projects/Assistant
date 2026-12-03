# Bash Assistant

An AI assistant in your shell. Type a line starting with `#`, press Enter, and the answer streams below.

```
$ # find the 10 largest files here
✻ Cooking… 1s
du -ah . | sort -rh | head -10
1.4s · gpt-5.5
```

`## goal` starts an agent: it proposes one command at a time, you press Enter to run it
(or edit it, leave it empty to skip, or type `# text` to tell it something), and it sees the output.

Currently zsh only. Uses OpenAI by default (`OPENAI_API_KEY`).

## Setup

```zsh
./install.sh          # or, for the current shell only: source shell/asst.zsh
```

Requires Python 3.11+.

## Settings

| Variable        | Default   |
|-----------------|-----------|
| `ASST_BACKEND`  | `openai` (or `dummy` for testing) |
| `ASST_MODEL`    | `gpt-5.5` |
| `ASST_BASE_URL` | `https://api.openai.com/v1` (any OpenAI-compatible server) |

Local model with Ollama:

```zsh
export ASST_BASE_URL=http://localhost:11434/v1 ASST_MODEL=qwen2.5-coder:3b ASST_REASONING_EFFORT=
```

## Tests

```zsh
python3 -m pytest
```
