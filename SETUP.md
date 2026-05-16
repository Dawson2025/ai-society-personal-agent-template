# Setup — step-by-step

This guide assumes you've never built a Discord bot before. If you have, skim
to step 3.

The whole thing takes about 15 minutes if you already have Python installed.

---

## 1. Create a Discord bot (5 minutes)

The bot is a Discord application that you own. Discord gives you a token; the
bot logs in as that application.

1. Go to <https://discord.com/developers/applications>
2. Click **New Application**. Name it whatever you want (e.g. "Yourname's
   Agent"). This name is private to you; users see whatever you set as the
   bot's display name later.
3. In the left sidebar, click **Bot**.
4. Under **Privileged Gateway Intents**, enable:
   - **MESSAGE CONTENT INTENT** (required — without this the bot can't read
     message text)
   - **SERVER MEMBERS INTENT** is NOT required for personal use; leave it off.
5. Scroll up and click **Reset Token**, then **Copy**. Save the token in your
   `.env` as `DISCORD_BOT_TOKEN`. **You only see this token once** — if you
   lose it, you have to reset and copy again.
6. (Optional, if you want the bot in a server.) In the sidebar, click
   **OAuth2 -> URL Generator**:
   - Scopes: check `bot`
   - Bot permissions: check `Send Messages`, `Read Message History`
   - Copy the generated URL at the bottom, open it in a browser, pick a
     server, authorize.

   If you only want to DM your bot, you can skip step 6 — DMs work as long as
   you and the bot share at least one server. Easiest path: invite the bot
   to a private personal server.

You now have a token.

---

## 2. Get an LLM API key (2 minutes)

The agent calls an OpenAI-compatible chat-completions endpoint. The simplest
option is **OpenRouter**, which has free models.

1. Sign up at <https://openrouter.ai>.
2. Go to <https://openrouter.ai/keys> and create a key.
3. Save it in `.env` as `OPENROUTER_API_KEY`.

That's all you need for the free Nemotron model. If you want a different
model, edit `LLM_MODEL` in `.env` (e.g. `meta-llama/llama-3.1-70b-instruct`).

**Want fully local?** Run Ollama or vLLM with an OpenAI-compatible endpoint and
point `LLM_API_URL` at it. Then any string works for `OPENROUTER_API_KEY` —
local endpoints typically don't check it.

---

## 3. Clone this template

```bash
git clone <your-fork-url> personal-agent
cd personal-agent
```

You should now see `personal_agent.py`, `.env.example`, `requirements.txt`,
and the `context_template/` folder.

---

## 4. Fill in your `.env`

```bash
cp .env.example .env
$EDITOR .env  # use any text editor
```

Three values are **required**:

| Variable | What |
|---|---|
| `DISCORD_BOT_TOKEN` | From step 1. |
| `OPENROUTER_API_KEY` | From step 2. |
| `CONTEXT_DIR` | An absolute path you'll create in step 5. |

Everything else is optional with sensible defaults — see the comments in
`.env.example`.

---

## 5. Create your `CONTEXT_DIR/`

This is the folder of markdown files the bot reads on every message. You can
put it anywhere — your home directory, your Dropbox, your encrypted Documents
folder, whatever.

```bash
cp -r context_template ~/my-agent-context
```

Then point your `.env`'s `CONTEXT_DIR` at the absolute path:

```
CONTEXT_DIR=/home/youruser/my-agent-context
```

---

## 6. Edit your context files

Open `~/my-agent-context/identity.md` first. Replace the template content
with a few paragraphs about you. The bot reads this file (and every other
`.md` in the directory) on every message.

Recommended starting points:

- `identity.md` — who you are
- `communication_style.md` — how you want the bot to talk to you
- `skills/example_skill.md` — replace with one of your real interest areas
- `projects/example_project.md` — replace with a current project

You can add as many files as you want, in any directory structure under
`CONTEXT_DIR`. The bot recursively loads every `.md` it finds.

---

## 7. Install Python dependencies

You need Python 3.10 or newer.

```bash
python3 -m venv .venv         # optional but recommended
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 8. Run

```bash
python personal_agent.py
```

You should see:

```
... [INFO] Starting Personal Agent (model=..., context_dir=...)
... [INFO] Logged in as YourBot#1234 | N context files loaded | channels=True
```

In Discord, find your bot in the member list of whichever server you invited
it to, click their name, and send a DM:

```
hello
```

The bot should reply within a couple seconds.

---

## 9. (Optional) Run it on a schedule

### Linux — systemd user service

```bash
export REPO_DIR=$(pwd)
export ENV_FILE=$(pwd)/.env
mkdir -p ~/.config/systemd/user
envsubst < systemd/personal-agent.service.template \
   > ~/.config/systemd/user/personal-agent.service
loginctl enable-linger $USER
systemctl --user daemon-reload
systemctl --user enable --now personal-agent.service
journalctl --user -u personal-agent -f
```

### Docker

```bash
docker build -t personal-agent .
docker run --rm --env-file .env \
    -v $HOME/my-agent-context:/context:ro \
    -e CONTEXT_DIR=/context \
    personal-agent
```

Or via compose — edit `docker-compose.example.yml`'s volume path then
`docker compose up -d`.

### macOS — launchd

Wrap `python personal_agent.py` in a `~/Library/LaunchAgents/*.plist` file
(plenty of guides online). The systemd unit's `ExecStart` line and
`EnvironmentFile` pattern translate directly.

---

## Troubleshooting

### `ERROR: missing required environment variables`

You didn't fill in one of the three required values in `.env`. Re-read step 4.

### `Improper token has been passed`

Your `DISCORD_BOT_TOKEN` is wrong or expired. Go back to the Developer
Portal, reset the token, copy fresh.

### Bot doesn't reply to DMs

- Confirm you enabled **MESSAGE CONTENT INTENT** in the Developer Portal (step 1).
- Confirm you and the bot share at least one server (Discord won't deliver
  DMs to a bot you don't share a server with).
- Tail the log:
  `tail -f ~/.local/share/personal-agent/personal-agent.log`
  You should see a `msg from=...` line when you DM. If not, the bot isn't
  receiving the event — usually intents.

### Bot replies with `Sorry, I'm having trouble reaching the LLM right now.`

- Check `OPENROUTER_API_KEY` is correct.
- Check the model name in `LLM_MODEL` is current — free models churn. Try
  `meta-llama/llama-3.1-8b-instruct:free` if Nemotron's gone.
- If you're using a local endpoint, confirm it's running and reachable.

### `discord.errors.PrivilegedIntentsRequired`

You didn't enable MESSAGE CONTENT INTENT in the Developer Portal. Step 1.4.

---

## What's next

- Read [ARCHITECTURE.md](ARCHITECTURE.md) if you want to extend the bot.
- Edit your context files. The agent re-loads them on `!reload` — no restart
  needed for content changes.
