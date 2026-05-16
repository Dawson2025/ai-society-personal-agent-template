# Projects

One markdown file per active project. Keep this current — projects you're
no longer working on add noise.

Suggested template per project:

```markdown
# Project name

**Status**: active / paused / done
**Started**: YYYY-MM
**Goal**: one sentence

## Current state
What's working, what's blocked.

## Next steps
3-5 bullets.

## Stack / tools
What you're using.

## Notes for the bot
What context the bot would need to be useful here.
```

When a project wraps, archive the file (move it to an `archive/` subfolder
or delete it). The bot only sees what's in `CONTEXT_DIR` *right now*.
