"""Static pins for the Codex npm publication contract.

These tests guard the hand-off between the npm package, the plugin manifest and
the repo-scoped marketplace catalog used by Codex. They are pure/static: no
network, no npm and no server process is required.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]

PACKAGE_JSON = REPO_ROOT / "codex" / "package.json"
PLUGIN_JSON = REPO_ROOT / "codex" / "plugin.json"
MARKETPLACE_JSON = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"

PUBLISHED_VERSION = "1.0.1"
NPM_PACKAGE = "codex-individual-subagent-model-plugin"
PLUGIN_NAME = "individual-subagent-model"
PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"

# Assembled from parts so this audit file does not match its own token scan.
FORBIDDEN_LITERALS = (
    "/" + "mnt" + "/",
    "wsl" + chr(46) + "exe",
    "wsl" + "path",
    "WSL" + chr(95) + "DISTRO_NAME",
    "WSL" + chr(95) + "ENV",
)
FORBIDDEN_PATTERN = re.compile(r"\bWSL" + chr(95) + r"[A-Z]")

PUBLICATION_FILES = (PACKAGE_JSON, PLUGIN_JSON, MARKETPLACE_JSON)


def _read_json(path: Path) -> dict:
    assert path.is_file(), f"missing publication file: {path.relative_to(REPO_ROOT).as_posix()}"
    return json.loads(path.read_text(encoding="utf-8"))


def test_package_and_plugin_versions_match_and_are_pinned() -> None:
    package = _read_json(PACKAGE_JSON)
    plugin = _read_json(PLUGIN_JSON)

    assert package["version"] == plugin["version"], "version drift between package and manifest"
    assert package["version"] == PUBLISHED_VERSION
    assert plugin["version"] == PUBLISHED_VERSION


def test_package_files_allowlist_ships_manifest_and_skills() -> None:
    package = _read_json(PACKAGE_JSON)

    files = package.get("files", [])
    assert isinstance(files, list), "package.json files must be an array"
    for required in ("dist", "plugin.json", "skills"):
        assert required in files, f"npm tarball omits {required!r}"


def test_plugin_manifest_has_schema_identity_and_interface() -> None:
    plugin = _read_json(PLUGIN_JSON)

    assert plugin.get("$schema") == PLUGIN_SCHEMA
    assert plugin.get("name") == PLUGIN_NAME
    interface = plugin.get("interface")
    assert isinstance(interface, dict), "plugin.json needs an interface object"
    assert interface, "plugin.json needs a non-empty interface"
    display_name = interface.get("displayName")
    assert isinstance(display_name, str), "interface.displayName must be a string"
    assert display_name.strip(), "interface.displayName is missing"


def test_root_marketplace_has_single_npm_sourced_plugin() -> None:
    marketplace = _read_json(MARKETPLACE_JSON)

    assert marketplace.get("name") == PLUGIN_NAME

    plugins = marketplace.get("plugins")
    assert isinstance(plugins, list), "marketplace plugins must be an array"
    assert len(plugins) == 1, "marketplace must pin one plugin"
    entry = plugins[0]
    assert entry.get("name") == PLUGIN_NAME

    source = entry.get("source")
    assert isinstance(source, dict)
    assert source.get("source") == "npm"
    assert source.get("package") == NPM_PACKAGE
    assert source.get("version") == PUBLISHED_VERSION
    assert "registry" not in source, "npm source must omit the optional registry key"
    assert "registry" not in entry, "plugin entry must not carry a registry key"


def test_publication_files_have_no_platform_subsystem_tokens() -> None:
    violations: list[str] = []
    for path in PUBLICATION_FILES:
        assert path.is_file(), f"missing publication file: {path.relative_to(REPO_ROOT).as_posix()}"
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            location = f"{path.relative_to(REPO_ROOT).as_posix()}:{line_number}"
            violations.extend(
                f"{location}: literal {token!r}" for token in FORBIDDEN_LITERALS if token in line
            )
            match = FORBIDDEN_PATTERN.search(line)
            if match is not None:
                violations.append(f"{location}: pattern {match.group()!r}")

    assert violations == [], "platform-subsystem coupling found:\n" + "\n".join(violations)
