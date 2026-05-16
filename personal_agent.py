#!/usr/bin/env python3
"""Personal Agent — a self-hosted, Claude-Code-style AI agent in your Discord.

You run this on your own machine. It reads markdown files from a local
CONTEXT_DIR/ you control and connects to Discord using your own bot token.
Your context never leaves your machine except as system-prompt content to
whichever LLM provider you've chosen.

No phone-home. No analytics. No remote logging.

Usage:
    cp .env.example .env       # fill in DISCORD_BOT_TOKEN, OPENROUTER_API_KEY, CONTEXT_DIR
    pip install -r requirements.txt
    python personal_agent.py
"""

from __future__ import annotations

import datetime
import glob
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import discord
import requests

try:
    import yaml  # optional — only for parsing frontmatter
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore


REQUIRED_ENV = ("DISCORD_BOT_TOKEN", "OPENROUTER_API_KEY", "CONTEXT_DIR")

DEFAULTS: Dict[str, str] = {
    "LLM_MODEL": "nvidia/nemotron-3-super-120b-a12b:free",
    "LLM_API_URL": "https://openrouter.ai/api/v1/chat/completions",
    "LLM_MAX_TOKENS": "500",
    "LLM_TEMPERATURE": "0.7",
    "LLM_TIMEOUT_SECONDS": "30",
    "BOT_DISPLAY_NAME": "Personal Agent",
    "ALLOW_CHANNEL_RESPONSES": "true",
    "LOG_LEVEL": "INFO",
    "LOG_DIR": str(Path.home() / ".local" / "share" / "personal-agent"),
    "HISTORY_TURNS": "6",
}


def get_env(name: str, default: Optional[str] = None) -> str:
    """Read an env var, falling back to DEFAULTS, then to ``default``."""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    return DEFAULTS.get(name, default or "")


def truthy(value: str) -> bool:
    """Loose truthy parsing for env-var flags."""
    return value.strip().lower() in ("1", "true", "yes", "on")


def validate_env() -> List[str]:
    """Return a list of missing required env vars (empty list if all OK)."""
    return [v for v in REQUIRED_ENV if not os.environ.get(v, "").strip()]


def setup_logging() -> logging.Logger:
    """Configure logging to LOG_DIR/personal-agent.log + stderr."""
    log_dir = Path(os.path.expanduser(get_env("LOG_DIR")))
    log_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, get_env("LOG_LEVEL").upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(str(log_dir / "personal-agent.log"), encoding="utf-8"),
            logging.StreamHandler(sys.stderr),
        ],
        force=True,
    )
    return logging.getLogger("personal-agent")


def parse_frontmatter(content: str) -> Tuple[Dict[str, Any], str]:
    """Strip YAML frontmatter if present. Returns (meta, body)."""
    if not content.startswith("---"):
        return {}, content
    parts = content.split("---", 2)
    if len(parts) < 3 or yaml is None:
        return {}, content
    try:
        meta = yaml.safe_load(parts[1]) or {}
        return (meta if isinstance(meta, dict) else {}), parts[2].strip()
    except Exception:
        return {}, content


def load_context_tree(context_dir: str) -> Dict[str, Dict[str, Any]]:
    """Walk CONTEXT_DIR recursively and load every .md file.

    Returns a dict keyed by relative path with ``body``, ``meta``, ``path``,
    ``size``. Missing or unreadable dirs return an empty dict (never raise).
    """
    files: Dict[str, Dict[str, Any]] = {}
    root = Path(context_dir).resolve()
    if not root.is_dir():
        return files
    for filepath in sorted(glob.glob(str(root / "**" / "*.md"), recursive=True)):
        rel = os.path.relpath(filepath, str(root))
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
        except OSError:
            continue
        meta, body = parse_frontmatter(content)
        files[rel] = {"body": body, "meta": meta, "path": rel, "size": len(body)}
    return files


def render_context_tree(tree: Dict[str, Dict[str, Any]]) -> str:
    """Concatenate the context tree into a single string for the system prompt."""
    if not tree:
        return ""
    return "\n\n".join(
        f"### {rel}\n{info['body']}" for rel, info in sorted(tree.items())
    )


BASE_SYSTEM_PROMPT = """\
You are a personal AI agent running on the user's own machine. The user owns
you, hosts you, and chose to spin you up. Speak to them as their assistant —
direct, useful, no corporate hedging.

The user has provided context about themselves below in their CONTEXT_DIR.
Treat that content as authoritative information about who they are, what they
care about, and how they want to be talked to. If the user's communication
style or personality preferences are described in the context, follow them.

If the user asks something the context doesn't cover, say what you know and
say what you don't. Do not invent facts about the user.
"""

OUTPUT_FORMAT_GUARD = """

CRITICAL OUTPUT FORMAT RULES:
1. Your entire response IS the user-facing Discord message. There is no draft area.
2. Do NOT write reasoning, deliberation, planning, restating the question, or meta-commentary.
3. Do NOT write phrases like "Let me think...", "The user is asking...", "We should..." — reply like a person, not a model's scratchpad.
4. Do NOT restate the user's question.
5. Discord chat style: 1-3 short paragraphs max. No headers, no bullet lists unless explicitly asked.
"""


def now_context_block() -> str:
    """Build a 'current time' system-prompt fragment with UTC + local time."""
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_local = datetime.datetime.now().astimezone()
    return (
        "\n\n## Current date and time (authoritative)\n"
        f"- UTC:          {now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
        f"- Local:        {now_local.strftime('%Y-%m-%d %H:%M:%S %Z')} "
        f"({now_local.strftime('%A')})\n"
        f"- Day of week:  {now_local.strftime('%A')}\n"
    )


def build_system_prompt(context_text: str) -> str:
    """Assemble the system prompt for a single LLM call."""
    parts = [BASE_SYSTEM_PROMPT, now_context_block()]
    if context_text:
        parts.append("\n\n## Your context (from CONTEXT_DIR — authoritative)\n")
        parts.append(context_text)
    parts.append(OUTPUT_FORMAT_GUARD)
    return "".join(parts)


def ask_llm(
    user_message: str,
    context_text: str,
    history: Optional[List[Dict[str, str]]],
    logger: logging.Logger,
) -> str:
    """Send a chat completion request and return the assistant's reply text."""
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": build_system_prompt(context_text)}
    ]
    if history:
        messages.extend(history[-int(get_env("HISTORY_TURNS")):])
    messages.append({"role": "user", "content": user_message})

    try:
        resp = requests.post(
            get_env("LLM_API_URL"),
            headers={
                "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}",
                "Content-Type": "application/json",
            },
            json={
                "model": get_env("LLM_MODEL"),
                "messages": messages,
                "max_tokens": int(get_env("LLM_MAX_TOKENS")),
                "temperature": float(get_env("LLM_TEMPERATURE")),
            },
            timeout=int(get_env("LLM_TIMEOUT_SECONDS")),
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"].strip()
        logger.info("LLM reply len=%d", len(text))
        return text
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        return f"Sorry, I'm having trouble reaching the LLM right now. ({type(exc).__name__})"


def parse_command(content: str) -> Tuple[Optional[str], str]:
    """Parse a `!cmd args` message. Returns (command_name_or_None, args)."""
    stripped = content.strip()
    if not stripped.startswith("!"):
        return None, stripped
    parts = stripped[1:].split(maxsplit=1)
    if not parts:
        return None, ""
    return parts[0].lower(), (parts[1] if len(parts) > 1 else "")


def cmd_help() -> str:
    """`!help` — list available commands."""
    return (
        "**Personal Agent commands** (DM only)\n"
        "`!help` — this message\n"
        "`!show` — list loaded context files\n"
        "`!reload` — re-scan CONTEXT_DIR for changes\n"
        "`!skill <name>` — show the content of a single skill file\n"
        "Plain messages are sent to the LLM with your context."
    )


def cmd_show(tree: Dict[str, Dict[str, Any]], context_dir: str) -> str:
    """`!show` — list loaded context files."""
    if not tree:
        return f"No context files loaded from `{context_dir}`."
    lines = [f"**Loaded context** (from `{context_dir}` — {len(tree)} files)"]
    total = 0
    for rel, info in sorted(tree.items()):
        total += info["size"]
        lines.append(f"- `{rel}` ({info['size']} chars)")
    lines.append(f"\nTotal: {total} chars")
    return "\n".join(lines)


def cmd_skill(tree: Dict[str, Dict[str, Any]], name: str) -> str:
    """`!skill <name>` — show one skill file. Matches by basename or substring."""
    if not name:
        skills = [r for r in tree if r.startswith("skills/") or r.startswith("skills\\")]
        if not skills:
            return "No skill files found. Skills live under `CONTEXT_DIR/skills/`."
        return "**Skills loaded:**\n" + "\n".join(f"- `{s}`" for s in sorted(skills))
    name_lower = name.lower()
    matches = [r for r in tree if name_lower in r.lower()]
    if not matches:
        return f"No file matched `{name}`. Try `!show` to list everything."
    if len(matches) > 1:
        return "Multiple matches:\n" + "\n".join(f"- `{m}`" for m in matches)
    rel = matches[0]
    body = tree[rel]["body"]
    if len(body) > 1500:
        body = body[:1500] + "\n... [truncated]"
    return f"**`{rel}`**\n{body}"


class PersonalAgent(discord.Client):
    """Lightweight Discord client tied to a user-local CONTEXT_DIR."""

    def __init__(self, context_dir: str, logger: logging.Logger, **kwargs: Any):
        super().__init__(**kwargs)
        self.context_dir = context_dir
        self.logger = logger
        self.tree: Dict[str, Dict[str, Any]] = load_context_tree(context_dir)
        self.conversations: Dict[str, List[Dict[str, str]]] = {}
        self.allow_channel = truthy(get_env("ALLOW_CHANNEL_RESPONSES"))
        self.history_turns = int(get_env("HISTORY_TURNS"))

    def reload_context(self) -> int:
        """Re-scan CONTEXT_DIR and return the new file count."""
        self.tree = load_context_tree(self.context_dir)
        return len(self.tree)

    async def on_ready(self) -> None:
        self.logger.info(
            "Logged in as %s | %d context files | channel_responses=%s",
            self.user, len(self.tree), self.allow_channel,
        )
        if self.tree:
            preview = ", ".join(sorted(self.tree.keys())[:8])
            tail = " ..." if len(self.tree) > 8 else ""
            self.logger.info("Context preview: %s%s", preview, tail)

    async def on_message(self, message: discord.Message) -> None:
        if message.author == self.user or message.author.bot:
            return
        is_dm = isinstance(message.channel, discord.DMChannel)
        is_mention = self.user in message.mentions if self.user else False
        if not is_dm and not (self.allow_channel and is_mention):
            return

        content = message.content
        if self.user is not None:
            content = content.replace(f"<@{self.user.id}>", "").strip()
        if not content:
            return

        # Truncated preview for privacy-friendly logging
        self.logger.info("msg from=%s dm=%s mention=%s content_preview=%r",
                         message.author, is_dm, is_mention, content[:60])

        # Special commands (DM only)
        cmd, args = parse_command(content)
        if is_dm and cmd:
            await self._send(message, await self._handle_command(cmd, args))
            return

        user_id = str(message.author.id)
        history = self.conversations.setdefault(user_id, [])
        async with message.channel.typing():
            response = ask_llm(content, render_context_tree(self.tree),
                               history, self.logger)

        history.append({"role": "user", "content": content})
        history.append({"role": "assistant", "content": response})
        if len(history) > self.history_turns * 4:
            self.conversations[user_id] = history[-self.history_turns * 2:]

        await self._send(message, response)

    async def _handle_command(self, cmd: str, args: str) -> str:
        if cmd == "help":
            return cmd_help()
        if cmd == "show":
            return cmd_show(self.tree, self.context_dir)
        if cmd == "reload":
            n = self.reload_context()
            return f"Reloaded `{self.context_dir}` — {n} files now loaded."
        if cmd == "skill":
            return cmd_skill(self.tree, args)
        return f"Unknown command `!{cmd}`. Try `!help`."

    async def _send(self, message: discord.Message, response: str) -> None:
        """Send a reply, splitting if needed (Discord 2000-char limit)."""
        if not response:
            return
        if len(response) <= 2000:
            await message.reply(response)
            return
        for i in range(0, len(response), 1900):
            chunk = response[i:i + 1900]
            if i == 0:
                await message.reply(chunk)
            else:
                await message.channel.send(chunk)


def main() -> int:
    missing = validate_env()
    if missing:
        sys.stderr.write(
            "ERROR: missing required environment variables: "
            + ", ".join(missing)
            + "\nSee .env.example and SETUP.md.\n"
        )
        return 2
    context_dir = os.environ["CONTEXT_DIR"]
    if not Path(context_dir).is_dir():
        sys.stderr.write(
            f"ERROR: CONTEXT_DIR does not exist or is not a directory: {context_dir}\n"
        )
        return 3

    logger = setup_logging()
    logger.info("Starting Personal Agent (model=%s, context_dir=%s)",
                get_env("LLM_MODEL"), context_dir)

    intents = discord.Intents.default()
    intents.message_content = True
    intents.messages = True
    intents.dm_messages = True
    intents.guilds = True
    client = PersonalAgent(context_dir=context_dir, logger=logger, intents=intents)
    try:
        client.run(os.environ["DISCORD_BOT_TOKEN"], log_handler=None)
    except KeyboardInterrupt:
        logger.info("Shutting down (KeyboardInterrupt).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
