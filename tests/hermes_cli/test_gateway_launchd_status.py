"""Regression tests for launchd-owned gateway status detection."""

from types import SimpleNamespace

import hermes_cli.gateway as gateway_cli
from gateway import status


def test_launchd_status_falls_back_to_authoritative_print(tmp_path, monkeypatch, capsys):
    calls = []
    plist = tmp_path / "ai.hermes.gateway.plist"
    plist.write_text("plist", encoding="utf-8")

    def fake_run(command, **_kwargs):
        calls.append(command)
        if command[:2] == ["launchctl", "list"]:
            return SimpleNamespace(returncode=113, stdout="", stderr="not found")
        if command[:2] == ["launchctl", "print"]:
            return SimpleNamespace(
                returncode=0,
                stdout="state = running\n\tpid = 7957\nlast exit code = (never exited)\n",
                stderr="",
            )
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr(gateway_cli.subprocess, "run", fake_run)
    monkeypatch.setattr(gateway_cli, "get_launchd_label", lambda: "ai.hermes.gateway")
    monkeypatch.setattr(gateway_cli, "_launchd_domain", lambda: "gui/502")
    monkeypatch.setattr(
        gateway_cli,
        "get_launchd_plist_path",
        lambda: plist,
    )
    monkeypatch.setattr(gateway_cli, "launchd_plist_is_current", lambda: True)
    monkeypatch.setattr(gateway_cli, "_launchd_unsupported_marker_exists", lambda: False)
    monkeypatch.setattr(status, "get_running_pid", lambda cleanup_stale=False: 7957)

    assert gateway_cli._probe_launchd_service_running() is True
    gateway_cli.launchd_status()

    output = capsys.readouterr().out
    assert calls == [
        ["launchctl", "list", "ai.hermes.gateway"],
        ["launchctl", "print", "gui/502/ai.hermes.gateway"],
        ["launchctl", "list", "ai.hermes.gateway"],
        ["launchctl", "print", "gui/502/ai.hermes.gateway"],
    ]
    assert "Gateway is supervised by launchd (PID 7957)" in output
    assert "Gateway service is not loaded" not in output
    assert "detached gateway process" not in output


def test_get_service_pids_uses_authoritative_print_fallback(monkeypatch):
    calls = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        if command[:2] == ["launchctl", "list"]:
            return SimpleNamespace(returncode=113, stdout="", stderr="not found")
        if command[:2] == ["launchctl", "print"]:
            return SimpleNamespace(
                returncode=0,
                stdout="state = running\n\tpid = 7957\n",
                stderr="",
            )
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr(gateway_cli, "supports_systemd_services", lambda: False)
    monkeypatch.setattr(gateway_cli, "is_macos", lambda: True)
    monkeypatch.setattr(gateway_cli, "get_launchd_label", lambda: "ai.hermes.gateway")
    monkeypatch.setattr(gateway_cli, "_launchd_domain", lambda: "gui/502")
    monkeypatch.setattr(gateway_cli.subprocess, "run", fake_run)

    assert gateway_cli._get_service_pids() == {7957}
    assert calls == [
        ["launchctl", "list", "ai.hermes.gateway"],
        ["launchctl", "print", "gui/502/ai.hermes.gateway"],
    ]


def test_print_registration_without_pid_is_not_running_or_protected(
    tmp_path, monkeypatch
):
    plist = tmp_path / "ai.hermes.gateway.plist"
    plist.write_text("plist", encoding="utf-8")

    def fake_run(command, **_kwargs):
        if command[:2] == ["launchctl", "list"]:
            return SimpleNamespace(returncode=113, stdout="", stderr="not found")
        if command[:2] == ["launchctl", "print"]:
            return SimpleNamespace(
                returncode=0,
                stdout="state = waiting\nlast exit code = 1\n",
                stderr="",
            )
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr(gateway_cli, "supports_systemd_services", lambda: False)
    monkeypatch.setattr(gateway_cli, "is_macos", lambda: True)
    monkeypatch.setattr(gateway_cli, "get_launchd_plist_path", lambda: plist)
    monkeypatch.setattr(gateway_cli, "_launchd_domain", lambda: "gui/502")
    monkeypatch.setattr(gateway_cli.subprocess, "run", fake_run)

    assert gateway_cli._probe_launchd_service_running() is False
    assert gateway_cli._get_service_pids() == set()


def test_list_success_remains_authoritative(monkeypatch):
    output = '{\n    "PID" = 7957;\n}'
    calls = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        if command[:2] == ["launchctl", "list"]:
            return SimpleNamespace(returncode=0, stdout=output, stderr="")
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr(gateway_cli.subprocess, "run", fake_run)

    assert gateway_cli._query_launchd_service_status("ai.hermes.gateway") == (
        True,
        output,
    )
    assert gateway_cli._parse_launchd_pid_from_list_output(output) == 7957
    assert calls == [["launchctl", "list", "ai.hermes.gateway"]]
