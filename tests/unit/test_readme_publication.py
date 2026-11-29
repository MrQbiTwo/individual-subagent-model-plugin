"""Static pins for the public Codex installation instructions in README.md.

These checks are pure and offline: they read only the two documentation files
owned by the docs agent. No npm, host client, or network access is involved.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
README = REPO_ROOT / "README.md"
CONTRIBUTING = REPO_ROOT / "CONTRIBUTING.md"

MARKETPLACE_ADD = "codex plugin marketplace add MrQbiTwo/individual-subagent-model-plugin"
PLUGIN_ADD = "codex plugin add individual-subagent-model@individual-subagent-model"
PLUGIN_LIST = "codex plugin list --available -m individual-subagent-model --json"
NPM_PACKAGE = "codex-individual-subagent-model-plugin@1.0.1"
OLD_LOCAL_INSTALL = "<path-to-repo>/codex"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("command", "label"),
    [
        (MARKETPLACE_ADD, "marketplace add"),
        (PLUGIN_ADD, "plugin add"),
        (PLUGIN_LIST, "plugin list --available"),
    ],
    ids=["marketplace-add", "plugin-add", "plugin-list-available"],
)
def test_readme_documents_public_codex_install_command(command: str, label: str) -> None:
    assert command in _text(README), f"README is missing the public Codex {label} command"


def test_readme_names_the_published_codex_npm_package() -> None:
    assert NPM_PACKAGE in _text(README), "README is missing the Codex npm package name and version"


def test_readme_states_that_npm_is_the_distribution_channel() -> None:
    match = re.search(r"npm[^.\n]{0,120}distribution channel", _text(README), re.IGNORECASE)
    assert match is not None, "README does not say npm is the distribution channel"


def test_readme_does_not_keep_the_local_path_install_instruction() -> None:
    assert OLD_LOCAL_INSTALL not in _text(README), "README still teaches the old local-path install"


def test_readme_does_not_reference_the_local_development_plugin_id() -> None:
    assert "individual-subagent-model-local" not in _text(README)


def test_contributing_keeps_the_codex_build_command() -> None:
    assert "npm run build --prefix codex" in _text(CONTRIBUTING)
