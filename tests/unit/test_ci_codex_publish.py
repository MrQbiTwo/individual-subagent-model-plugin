"""Static contract for publishing the Codex npm package from the release workflow.

The assertions read the workflow and runner scripts as plain text: no PyYAML and
no npm/Node process is needed. They pin the Codex build, version gate,
already-published check, artifact hand-off and token-authenticated publish while
keeping the existing OpenCode release path intact.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]
PUBLISH = REPO_ROOT / ".github" / "workflows" / "publish.yml"
RUNNERS = (
    REPO_ROOT / "scripts" / "run_tests.sh",
    REPO_ROOT / "scripts" / "run_tests.ps1",
)
CODEX_PACKAGE = "codex-individual-subagent-model-plugin"
BUILD_COMMANDS = ("npm ci --prefix codex", "npm run build --prefix codex")
JOB_KEY = re.compile(r"^  [A-Za-z_][A-Za-z0-9_-]*:\s*$")


def _read(path: Path) -> str:
    assert path.is_file(), f"{path.relative_to(REPO_ROOT)} is missing"
    return path.read_text(encoding="utf-8")


def _job_block(text: str, job_id: str) -> str:
    heading = re.compile(rf"^  {re.escape(job_id)}:\s*$")
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if heading.match(line):
            collected = [line]
            for following in lines[index + 1 :]:
                if JOB_KEY.match(following):
                    break
                collected.append(following)
            return "\n".join(collected)
    raise AssertionError(f"job {job_id!r} is missing from publish.yml")


def _steps(job: str) -> list[str]:
    lines = job.splitlines()
    starts = [i for i, line in enumerate(lines) if re.match(r"^      - name:", line)]
    return [
        "\n".join(lines[start : starts[i + 1] if i + 1 < len(starts) else len(lines)])
        for i, start in enumerate(starts)
    ]


def _builds_codex(step: str) -> bool:
    """Accept either --prefix invocations or a ./codex working-directory pair."""
    if all(command in step for command in BUILD_COMMANDS):
        return True
    return (
        "working-directory: ./codex" in step
        and "npm ci" in step
        and "npm run build" in step
    )


def test_publish_build_job_builds_codex() -> None:
    build = _job_block(_read(PUBLISH), "build")
    builders = [step for step in _steps(build) if _builds_codex(step)]
    assert len(builders) == 1, f"build job must build Codex exactly once, found {len(builders)}"


def test_publish_codex_artifact_is_uploaded_and_restored() -> None:
    workflow = _read(PUBLISH)
    build = _job_block(workflow, "build")
    publish_job = _job_block(workflow, "gate-and-publish")

    uploads = [
        step for step in _steps(build)
        if "uses: actions/upload-artifact" in step and "path: codex/dist/" in step
    ]
    assert len(uploads) == 1, "build job must upload codex/dist for the publish job"
    artifact = re.search(r"^\s+name:\s*(\S+)\s*$", uploads[0], re.MULTILINE)
    assert artifact is not None, uploads[0]

    restores = [
        step for step in _steps(publish_job)
        if "uses: actions/download-artifact" in step and "path: codex/dist" in step
    ]
    assert len(restores) == 1, "gate-and-publish must restore codex/dist before publishing"
    assert f"name: {artifact.group(1)}" in restores[0], restores[0]


def test_publish_has_independent_per_package_version_gates() -> None:
    """A single tag may publish one package when the two versions differ."""
    publish_job = _job_block(_read(PUBLISH), "gate-and-publish")
    steps = _steps(publish_job)
    gates = [
        step for step in steps
        if step.splitlines()[0] == "      - name: Verify tag matches a release package SemVer"
    ]
    assert len(gates) == 1, "gate-and-publish must check release versions once, together"
    gate = gates[0]
    assert "id: version_gate" in gate, gate
    assert "require('./codex/package.json').version" in gate, gate
    assert "require('./opencode/package.json').version" in gate, gate
    assert 'echo "codex=true" >> "$GITHUB_OUTPUT"' in gate, gate
    assert 'echo "opencode=true" >> "$GITHUB_OUTPUT"' in gate, gate
    assert "Tag $REF does not match" in gate, gate

    publishes = [
        step for step in steps
        if "npm publish --access public" in step
    ]
    assert len(publishes) == 2, "each package keeps its own publish step"
    assert any("steps.version_gate.outputs.codex == 'true'" in s for s in publishes)
    assert any("steps.version_gate.outputs.opencode == 'true'" in s for s in publishes)


def test_publish_codex_already_published_check() -> None:
    publish_job = _job_block(_read(PUBLISH), "gate-and-publish")
    checks = [step for step in _steps(publish_job) if CODEX_PACKAGE in step]
    assert len(checks) == 1, "gate-and-publish must check the Codex npm package once"
    check = checks[0]
    assert "npm view" in check, check
    assert "$version" in check, check
    assert 'echo "publish=false" >> "$GITHUB_OUTPUT"' in check, check
    assert 'echo "publish=true" >> "$GITHUB_OUTPUT"' in check, check


def test_publish_codex_npm_publish_uses_repository_token() -> None:
    publish_job = _job_block(_read(PUBLISH), "gate-and-publish")
    publishes = [
        step for step in _steps(publish_job)
        if "working-directory: ./codex" in step and "npm publish --access public" in step
    ]
    assert len(publishes) == 1, "gate-and-publish must publish Codex from ./codex exactly once"
    step = publishes[0]
    assert "NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}" in step, step
    assert "steps.codex_publish_check.outputs.publish == 'true'" in step, (
        "publish must respect the already-published gate"
    )


def test_publish_keeps_opencode_publish_step() -> None:
    publish_job = _job_block(_read(PUBLISH), "gate-and-publish")
    publishes = [
        step for step in _steps(publish_job)
        if "working-directory: ./opencode" in step and "npm publish --access public" in step
    ]
    assert len(publishes) == 1, "the existing OpenCode publish step must stay intact"
    assert "NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}" in publishes[0], publishes[0]
    assert "steps.version_gate.outputs.opencode == 'true'" in publishes[0], publishes[0]


def test_publish_does_not_request_oidc() -> None:
    workflow = _read(PUBLISH)
    assert "id-token: write" not in workflow, "npm publishing uses NPM_TOKEN, not OIDC"
    assert re.search(r"^permissions:\s*\{\}\s*$", workflow, re.MULTILINE) is not None, (
        "top-level permissions must stay empty"
    )


@pytest.mark.parametrize("runner", RUNNERS, ids=lambda path: path.name)
def test_runner_scripts_build_codex(runner: Path) -> None:
    script = _read(runner)
    for command in BUILD_COMMANDS:
        assert command in script, f"{runner.name} does not run {command!r}"
