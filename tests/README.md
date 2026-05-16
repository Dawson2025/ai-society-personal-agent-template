# Tests

Smoke tests that run entirely locally — no Discord, no LLM, no network.

## Run

```bash
pip install pytest        # if not already installed
python3 -m pytest tests/test_smoke.py -v
```

## What they cover

1. `personal_agent.py` imports cleanly and exposes its expected API
2. The context loader walks directories recursively and concatenates files
3. Env validation catches missing / empty required vars
4. Special-command parsing produces the right (command, args) tuples
5. System-prompt assembly includes all expected sections
6. The agent file contains zero references to society-specific modules
   (verifies this template is genuinely standalone)

## What they don't cover

- The actual Discord connection (requires a real bot token)
- The actual LLM call (requires a real API key + network)
- Long-running behavior (no integration tests)

For end-to-end testing, run the bot against a private Discord server with a
test bot and observe behavior manually.
