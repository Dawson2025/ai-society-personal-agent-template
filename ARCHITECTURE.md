# Architecture

The whole bot is one file, `personal_agent.py`, around 350 lines. This doc
walks through it so you can extend it.

## High-level flow

```
[Discord]  -- DM or @-mention -->  PersonalAgent.on_message
                                      |
                                      v
                            parse_command (!help, !reload, ...)
                                      |
                              no command? fall through
                                      |
                                      v
                            render_context_tree (all .md concatenated)
                                      |
                                      v
                            build_system_prompt
                            (BASE + time + context + OUTPUT_FORMAT_GUARD)
                                      |
                                      v
                            ask_llm (POST to LLM_API_URL)
                                      |
                                      v
                            reply on Discord (split if >2000 chars)
```

No persistence. No background tasks. Each message is processed
synchronously inside a typing indicator.

## File loader (`load_context_tree`)

`CONTEXT_DIR/**/*.md` is walked recursively. Each file is:

1. Read as UTF-8
2. Optionally stripped of YAML frontmatter (between `---` fences at top)
3. Stored in an in-memory dict keyed by relative path

The whole dict is concatenated into one big string per request — there's no
retrieval / embedding / trigger-matching. The system prompt always contains
the entire context tree. For a few dozen pages of markdown this is fine; if
you grow your context past ~30k tokens you'll want a smarter loader.

**Frontmatter is parsed but currently unused.** Hook for the future: you
could add a `triggers:` list to a file's frontmatter and load only matching
files per request (this is what the society's bot does).

## System prompt assembly (`build_system_prompt`)

Three sections, in order:

1. **`BASE_SYSTEM_PROMPT`** — short paragraph telling the model it's a
   personal agent and the context files describe the user.
2. **`now_context_block()`** — current UTC + local time, so the model can
   resolve "today" / "this week".
3. **Context tree** — every `.md` file under `CONTEXT_DIR`, with file paths
   as section headers (`### identity.md`, `### skills/ml.md`, etc.).
4. **`OUTPUT_FORMAT_GUARD`** — appended last, instructs the model to output
   only the user-facing reply (no chain-of-thought, no preamble, no
   restating the question). Last position = freshest in the model's context.

There is **no chain-of-thought stripping** post-hoc — the upstream society
bot has a complex stripper, but here we rely on the prompt guard. If you
switch to a model that leaks reasoning anyway, lift the
`strip_chain_of_thought` function from the society bot's `bot.py`.

## LLM call (`ask_llm`)

A plain `requests.post` to `LLM_API_URL`. Standard OpenAI chat-completions
shape:

```json
{
  "model": "...",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "earlier message"},
    {"role": "assistant", "content": "earlier reply"},
    ...
    {"role": "user", "content": "current message"}
  ],
  "max_tokens": 500,
  "temperature": 0.7
}
```

Per-user history (`PersonalAgent.conversations`) is in-memory only, trimmed
to ~6 turns by default. On restart, history is gone — by design, to keep
memory bounded and avoid disk persistence concerns.

## Discord integration (`PersonalAgent`)

Subclasses `discord.Client`. Intents:

- `message_content` — required to read message text
- `messages`, `dm_messages` — receive DM and channel-message events
- `guilds` — needed to know what guilds the bot is in

Filters in `on_message`:

1. Skip the bot's own messages
2. Skip messages from other bots (avoids loops)
3. Always answer DMs
4. Answer channel messages only if `ALLOW_CHANNEL_RESPONSES=true` AND the
   bot is @-mentioned

The mention's `<@id>` token is stripped from the message body before the
LLM call so the model doesn't see `<@123456789>` and try to interpret it.

## Special commands

| Command | Effect |
|---|---|
| `!help` | List commands |
| `!show` | List all loaded context files + sizes |
| `!reload` | Re-walk `CONTEXT_DIR`. Edit a file, run `!reload`, no restart |
| `!skill <name>` | Show one file's content (substring match) |

Commands are **DM-only** (channel `!commands` would be noise and a possible
abuse vector if your bot ends up in a multi-user server).

## Where to extend

| Want | Touch |
|---|---|
| Add a new `!command` | `parse_command` + `PersonalAgent._handle_command` |
| Trigger-based file loading | Replace `render_context_tree` with a function that inspects the user message and the `meta['triggers']` field on each file |
| Persist conversation history | Pickle/JSON `self.conversations` on shutdown, load on startup |
| Add MCP tools | `ask_llm` already returns plain text; you'd hook a tool-call loop around it |
| Use a different LLM | Set `LLM_API_URL` + `LLM_MODEL` in `.env`. As long as the endpoint is OpenAI-compatible, no code change |
| Block specific users | Add an allowlist check at the top of `on_message` |
| Per-channel personality | Branch on `message.channel.id` before `build_system_prompt` |

## Differences from the society's central bot

This template was designed alongside the BYU-Idaho AI Society's central bot
(`agent/bot.py` in the parent repo). Intentional differences:

| Society bot | This template |
|---|---|
| 2300+ lines, multi-tier knowledge isolation, mirror archive, user accounts, polls, capability registry | ~350 lines, single CONTEXT_DIR, one user |
| Process-boundary isolation between bots | Not relevant — one user, one bot, one machine |
| systemd hardening with `DynamicUser`, `ProtectHome=tmpfs` | Optional user service, basic hardening only |
| Hierarchical trigger-pointer context system | Whole tree always in context |
| Per-user opt-in account files | Per-user conversation history in RAM only |
| Chain-of-thought stripper | Prompt guard only |

The template is deliberately the **simplest thing that works** so users can
read and trust every line.
