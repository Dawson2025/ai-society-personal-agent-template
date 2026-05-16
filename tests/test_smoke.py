"""Smoke tests for personal_agent.py.

These tests run entirely locally — no Discord, no LLM, no network. They
verify:

1. The module imports cleanly
2. The context loader walks directories and concatenates files correctly
3. Env validation catches missing required vars
4. Special-command parsing produces the right shape
5. The system prompt assembly is well-formed

Run with:
    python3 -m pytest tests/test_smoke.py -v
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

# Add repo root to path so we can import personal_agent without installing
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(scope="module")
def agent():
    """Import the module once for the whole test module."""
    import personal_agent
    return personal_agent


# ---------------------------------------------------------------------------
# 1. Import cleanly
# ---------------------------------------------------------------------------


def test_module_imports():
    """personal_agent.py should import without errors."""
    spec = importlib.util.spec_from_file_location(
        "personal_agent", str(REPO_ROOT / "personal_agent.py")
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # Sanity: expected top-level names exist
    for name in (
        "load_context_tree",
        "render_context_tree",
        "build_system_prompt",
        "validate_env",
        "parse_command",
        "PersonalAgent",
        "main",
    ):
        assert hasattr(mod, name), f"missing expected symbol: {name}"


# ---------------------------------------------------------------------------
# 2. Context loader
# ---------------------------------------------------------------------------


def test_load_context_tree_walks_recursively(agent, tmp_path):
    """All .md files under CONTEXT_DIR should be loaded; non-md ignored."""
    (tmp_path / "identity.md").write_text("I am the user.")
    (tmp_path / "ignore.txt").write_text("not markdown, should be ignored")
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "ml.md").write_text("# ML\nNotes about ML.")
    nested = skills / "deep" / "nest"
    nested.mkdir(parents=True)
    (nested / "leaf.md").write_text("Leaf content.")

    tree = agent.load_context_tree(str(tmp_path))

    assert "identity.md" in tree
    assert os.path.join("skills", "ml.md") in tree
    assert os.path.join("skills", "deep", "nest", "leaf.md") in tree
    assert "ignore.txt" not in tree
    assert tree["identity.md"]["body"] == "I am the user."
    assert tree["identity.md"]["size"] == len("I am the user.")


def test_load_context_tree_empty_dir(agent, tmp_path):
    """Empty dir returns empty dict (no exception)."""
    assert agent.load_context_tree(str(tmp_path)) == {}


def test_load_context_tree_missing_dir(agent):
    """Missing dir returns empty dict (no exception)."""
    assert agent.load_context_tree("/nonexistent/path/12345") == {}


def test_load_context_tree_parses_frontmatter(agent, tmp_path):
    """YAML frontmatter is stripped from body and stored in meta."""
    (tmp_path / "with_fm.md").write_text(
        "---\ntopic: testing\nupdated: 2026-05-15\n---\n\nActual content here."
    )
    tree = agent.load_context_tree(str(tmp_path))
    entry = tree["with_fm.md"]
    assert entry["body"] == "Actual content here."
    # Frontmatter parsing requires pyyaml; if unavailable, body keeps frontmatter
    if entry["meta"]:
        assert entry["meta"].get("topic") == "testing"


def test_render_context_tree_concatenates_with_headers(agent, tmp_path):
    """Rendered context has file paths as section headers."""
    (tmp_path / "a.md").write_text("aaa")
    (tmp_path / "b.md").write_text("bbb")
    tree = agent.load_context_tree(str(tmp_path))
    rendered = agent.render_context_tree(tree)
    assert "### a.md" in rendered
    assert "### b.md" in rendered
    assert "aaa" in rendered
    assert "bbb" in rendered


def test_render_context_tree_empty(agent):
    """Empty tree renders to empty string."""
    assert agent.render_context_tree({}) == ""


# ---------------------------------------------------------------------------
# 3. Env validation
# ---------------------------------------------------------------------------


def test_validate_env_rejects_all_missing(agent, monkeypatch):
    """With no env vars set, all three required should be reported missing."""
    for v in ("DISCORD_BOT_TOKEN", "OPENROUTER_API_KEY", "CONTEXT_DIR"):
        monkeypatch.delenv(v, raising=False)
    missing = agent.validate_env()
    assert set(missing) == {"DISCORD_BOT_TOKEN", "OPENROUTER_API_KEY", "CONTEXT_DIR"}


def test_validate_env_rejects_empty_string(agent, monkeypatch):
    """Empty strings count as missing."""
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "  ")  # whitespace too
    monkeypatch.setenv("CONTEXT_DIR", "/some/path")
    missing = agent.validate_env()
    assert "DISCORD_BOT_TOKEN" in missing
    assert "OPENROUTER_API_KEY" in missing
    assert "CONTEXT_DIR" not in missing


def test_validate_env_accepts_all_present(agent, monkeypatch):
    """All three set -> no missing."""
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key")
    monkeypatch.setenv("CONTEXT_DIR", "/tmp")
    assert agent.validate_env() == []


# ---------------------------------------------------------------------------
# 4. Special commands
# ---------------------------------------------------------------------------


def test_parse_command_recognizes_help(agent):
    cmd, args = agent.parse_command("!help")
    assert cmd == "help"
    assert args == ""


def test_parse_command_with_args(agent):
    cmd, args = agent.parse_command("!skill ml")
    assert cmd == "skill"
    assert args == "ml"


def test_parse_command_multi_word_args(agent):
    cmd, args = agent.parse_command("!skill machine learning")
    assert cmd == "skill"
    assert args == "machine learning"


def test_parse_command_case_insensitive(agent):
    cmd, _ = agent.parse_command("!SHOW")
    assert cmd == "show"


def test_parse_command_plain_message_is_not_command(agent):
    cmd, args = agent.parse_command("hello there")
    assert cmd is None
    assert args == "hello there"


def test_parse_command_leading_whitespace(agent):
    cmd, args = agent.parse_command("   !reload  ")
    assert cmd == "reload"


def test_cmd_help_lists_all_commands(agent):
    msg = agent.cmd_help()
    for c in ("!help", "!show", "!reload", "!skill"):
        assert c in msg


def test_cmd_show_summarizes_loaded_files(agent, tmp_path):
    (tmp_path / "a.md").write_text("aaa")
    tree = agent.load_context_tree(str(tmp_path))
    msg = agent.cmd_show(tree, str(tmp_path))
    assert "a.md" in msg
    assert "1 files" in msg or "Loaded context" in msg


def test_cmd_show_empty(agent, tmp_path):
    msg = agent.cmd_show({}, str(tmp_path))
    assert "No context files" in msg


def test_cmd_skill_substring_match(agent, tmp_path):
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "machine_learning.md").write_text("ML content")
    tree = agent.load_context_tree(str(tmp_path))
    msg = agent.cmd_skill(tree, "machine")
    assert "ML content" in msg


def test_cmd_skill_no_match(agent, tmp_path):
    (tmp_path / "a.md").write_text("aaa")
    tree = agent.load_context_tree(str(tmp_path))
    msg = agent.cmd_skill(tree, "nonexistent")
    assert "No file matched" in msg


def test_cmd_skill_no_args_lists_skills(agent, tmp_path):
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "ml.md").write_text("ML")
    (tmp_path / "skills" / "python.md").write_text("Py")
    (tmp_path / "identity.md").write_text("me")
    tree = agent.load_context_tree(str(tmp_path))
    msg = agent.cmd_skill(tree, "")
    assert "ml.md" in msg
    assert "python.md" in msg
    # identity.md is not in skills/, should not be listed
    assert "identity.md" not in msg


# ---------------------------------------------------------------------------
# 5. System prompt assembly
# ---------------------------------------------------------------------------


def test_build_system_prompt_includes_all_sections(agent):
    prompt = agent.build_system_prompt("### identity.md\nI am the user.")
    assert "personal AI agent" in prompt
    assert "Current date and time" in prompt
    assert "I am the user." in prompt
    assert "CRITICAL OUTPUT FORMAT" in prompt


def test_build_system_prompt_without_context(agent):
    prompt = agent.build_system_prompt("")
    # Still has base + time + guard
    assert "personal AI agent" in prompt
    assert "Current date and time" in prompt
    assert "CRITICAL OUTPUT FORMAT" in prompt


def test_now_context_block_well_formed(agent):
    block = agent.now_context_block()
    assert "UTC:" in block
    assert "Local:" in block
    assert "Day of week:" in block


# ---------------------------------------------------------------------------
# 6. Misc helpers
# ---------------------------------------------------------------------------


def test_truthy(agent):
    for v in ("true", "True", "1", "yes", "YES", "on"):
        assert agent.truthy(v) is True
    for v in ("false", "0", "no", "off", "", "maybe"):
        assert agent.truthy(v) is False


def test_no_society_imports():
    """Verify the agent file doesn't import from any society-specific module."""
    src = (REPO_ROOT / "personal_agent.py").read_text()
    forbidden = (
        "from agent",
        "from ai_society",
        "import ai_society",
        "from short_ai_society",
        "short_ai_society_private",
        "short_ai_society_public",
        "short_ai_society_leadership",
        "mirror_archive",
        "user_accounts",
        "user_polls",
    )
    for needle in forbidden:
        assert needle not in src, f"society-tier name '{needle}' should not appear in personal_agent.py"
