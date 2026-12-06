"""Suites can prepare the baseline site with extra WP-CLI commands."""
from __future__ import annotations

import base64
from typing import Any

import pytest
from pydantic import ValidationError

from wp_bench.config import GraderConfig
from wp_bench.environment import WordPressEnvironment

FAKE_SNAPSHOT = base64.b64encode(b"SQLite format 3\0" + bytes(512)).decode()

WOOCOMMERCE_STEPS = [
    ["wp", "config", "set", "WP_MEMORY_LIMIT", "256M"],
    ["wp", "option", "update", "active_plugins", '["woocommerce/woocommerce.php"]', "--format=json"],
    ["wp", "wc", "hpos", "enable"],
]


def _capture_script(config: GraderConfig, monkeypatch: pytest.MonkeyPatch) -> str:
    environment = WordPressEnvironment(config)
    calls: list[list[str]] = []

    def fake_exec(command: list[str], **kwargs: Any) -> tuple[str, str, int, bool]:
        calls.append(command)
        return FAKE_SNAPSHOT, "", 0, False

    monkeypatch.setattr(environment, "_exec", fake_exec)
    environment._capture_baseline()
    assert len(calls) == 1
    return calls[0][2]


def test_default_baseline_has_no_extra_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _capture_script(GraderConfig(), monkeypatch)
    assert "plugin activate" not in script
    assert script.index("wp core install") < script.index("export")


def test_baseline_commands_run_after_install_and_before_export(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _capture_script(GraderConfig(baseline_commands=WOOCOMMERCE_STEPS), monkeypatch)
    install = script.index("wp core install")
    memory = script.index("wp config set WP_MEMORY_LIMIT 256M")
    enable = script.index("wp option update active_plugins")
    hpos = script.index("wp wc hpos enable")
    export = script.index("export")
    assert install < memory < enable < hpos < export
    # The JSON value survives shell quoting as one argument.
    assert "'[\"woocommerce/woocommerce.php\"]' --format=json >/dev/null" in script
    # Command output must not mix into the snapshot that export prints.
    assert "wp wc hpos enable >/dev/null" in script


def test_baseline_commands_are_shell_quoted(monkeypatch: pytest.MonkeyPatch) -> None:
    config = GraderConfig(baseline_commands=[["wp", "option", "update", "blogname", "Shop; rm -rf /"]])
    script = _capture_script(config, monkeypatch)
    assert "'Shop; rm -rf /'" in script


@pytest.mark.parametrize("command", [[], ["wp"], ["php", "-r", "echo 1;"], ["bash", "-c", "wp plugin list"]])
def test_baseline_commands_must_be_wp_cli(command: list[str]) -> None:
    with pytest.raises(ValidationError, match="baseline_commands"):
        GraderConfig(baseline_commands=[command])
