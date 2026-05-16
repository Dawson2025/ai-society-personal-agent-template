# Personal Agent — your own Claude-Code-style AI agent in Discord

A self-hosted, ~300-line Python bot that runs on **your** machine, reads
markdown files from a directory **you** control, and talks back through a
Discord bot **you** registered. No middlemen, no analytics, no remote logging.

This is the template repo. Clone it, fill in three env vars, and you have
your own personal agent.

## What is this?

A minimal personal AI assistant that lives in your Discord. You DM the bot
or @-mention it in a channel; it reads your local context files
(identity, projects, skills, communication preferences, anything you write)
and replies through your chosen LLM provider.

It's the same idea as Claude Code, but:

- Lives in Discord instead of a CLI
- Reads markdown files you write by hand, not auto-discovered code
- Uses whatever model you want (OpenRouter free models work, so does anything
  OpenAI-compatible)
- Is yours — you own the bot account, the context files, and the process

## Why use it?

- **Local data.** Your context never leaves your machine except as system-prompt
  content to the LLM provider you chose. Nothing is uploaded anywhere else.
- **Full control.** Edit a markdown file, run `!reload` in a DM, and the bot's
  knowledge updates. No retraining, no embeddings, no vector DB.
- **Your model.** Plug in any OpenAI-compatible API: OpenRouter, a local Ollama
  with the OpenAI shim, vLLM, LiteLLM, whatever.
- **Tiny.** One Python file, ~350 lines. Easy to read, easy to fork, easy to
  trust.

## Quick start (5 commands)

```bash
git clone <your-fork-url> personal-agent && cd personal-agent
cp .env.example .env && $EDITOR .env       # fill in 3 required vars
cp -r context_template ~/my-agent-context  # this becomes your CONTEXT_DIR
$EDITOR ~/my-agent-context/identity.md     # tell the bot who you are
pip install -r requirements.txt && python personal_agent.py
```

See **[SETUP.md](SETUP.md)** for the full step-by-step (including creating the
Discord bot and getting an OpenRouter key).

## Features

- DM-first: send the bot a DM and it replies
- Optional channel responses when @-mentioned (toggleable)
- Recursive markdown loading: every `.md` under `CONTEXT_DIR/` is injected
- Optional YAML frontmatter on context files (parsed if present, otherwise
  the whole file is treated as body)
- `!show` — list loaded files
- `!reload` — re-scan your context dir (edit a file, run `!reload`, done)
- `!skill <name>` — show one skill file's content
- `!help` — list commands
- Per-user conversation history (in-memory only)
- Optional Docker / docker-compose / systemd deployment

## Privacy guarantee

Your context files **never leave your machine** except as the system-prompt
content of the LLM call you make to your chosen provider. That provider sees
them (they have to, to answer); nobody else does.

- No phone-home: this code has no analytics, no telemetry, no remote logging.
- No upload: nothing in your CONTEXT_DIR is ever sent anywhere besides your
  chosen LLM endpoint.
- Logs are local: by default they live in
  `~/.local/share/personal-agent/personal-agent.log`. Override with `LOG_DIR`.
- Log content is minimal: message previews are truncated to 60 characters in
  logs to limit accidental leakage if someone grabs your log file.

If your chosen LLM provider's privacy is your concern, run a local model
(Ollama with the OpenAI shim, or vLLM) and point `LLM_API_URL` at it.

## Files in this repo

| Path | What it is |
|---|---|
| `personal_agent.py` | The bot. One file, ~350 lines. Read it. |
| `requirements.txt` | `discord.py`, `requests`, `PyYAML`. |
| `.env.example` | Annotated config template. Copy to `.env`. |
| `context_template/` | Starter `CONTEXT_DIR/` to copy and edit. |
| `Dockerfile` | Optional container image. |
| `docker-compose.example.yml` | Optional compose file. |
| `systemd/personal-agent.service.template` | Optional Linux user service. |
| `tests/test_smoke.py` | Local smoke tests (no Discord, no LLM). |
| `SETUP.md` | Step-by-step setup for non-experts. |
| `ARCHITECTURE.md` | How it works internally. |

## Extending

The code is intentionally small so you can fork it. Common extensions:

- Add MCP tool support so the agent can call local tools
- Persist conversation history to disk
- Replace the markdown loader with a richer trigger-based system
- Add a web UI in front of the markdown editor

See [ARCHITECTURE.md](ARCHITECTURE.md) for where to plug in.

## License / contributing

This is a template. Fork it, run it, modify it. The upstream is meant as a
starting point — not a maintained product. If you find something that should
be fixed for everyone (a bug, a security issue), a PR is welcome; for new
features, just keep them in your fork.
