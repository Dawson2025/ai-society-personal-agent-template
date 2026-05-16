# Your context directory

Everything in this directory (and all subdirectories) is read by the bot on
every message. Edit it freely — the bot only needs `!reload` in a DM to pick
up changes (no restart).

## Suggested layout

```
context/
├── identity.md            # who you are
├── communication_style.md # how you want the bot to talk to you
├── skills/                # one file per area of expertise / interest
│   ├── ml.md
│   ├── python.md
│   └── ...
├── projects/              # one file per current project
│   ├── senior_thesis.md
│   └── ...
└── (anything else you want)
```

## Format

Each `.md` file is read whole. Optional YAML frontmatter is parsed but
currently ignored:

```markdown
---
topic: machine learning
updated: 2026-05-15
---

# ML

Long-form notes go here.
```

If you don't write frontmatter, no problem — the whole file is treated as
content.

## Tips

- **Be specific.** "I prefer terse responses with concrete examples" works
  better than "be helpful".
- **Recent is good.** If you change topics, update the file rather than
  adding a new one — the bot has no notion of "this file is from last year".
- **One topic per file** scales better than one giant file.
- **Privacy:** files never leave your machine except as system-prompt content
  to your chosen LLM. If that LLM provider is one you don't fully trust,
  point `LLM_API_URL` at a local model.

## What goes here vs. what doesn't

| Belongs here | Doesn't |
|---|---|
| Stable facts about you | Volatile state (today's mood, current weather) |
| Communication style | Secrets (passwords, tokens) |
| Current projects + goals | Conversation history (the bot maintains that itself) |
| Skills, interests, expertise | Things you'd be uncomfortable sending to your LLM provider |
