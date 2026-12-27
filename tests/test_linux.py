"""Background jobs on Linux. The real systemd is never called here."""

import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from terraintel import notify, scheduler, systemd
from terraintel.cli import cli
from terraintel.webapp import create_app


def call(*arguments):
    return CliRunner().invoke(cli, arguments)


@pytest.fixture
def linux(monkeypatch):
    """A computer whose systemd accepts everything. Records what it was asked."""
    calls, state = [], {"active": set(), "linger": 0, "allowed": "no", "RUN": ""}

    def systemctl(*arguments):
        calls.append(arguments)
        verb, unit = arguments[0], arguments[-1]
        if verb == "restart":
            state["active"].add(unit)
        elif verb in ("disable", "stop"):
            state["active"].discard(unit)
        elif verb == "is-active":
            return SimpleNamespace(returncode=0 if unit in state["active"] else 3, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout=state["RUN"], stderr="")

    monkeypatch.setattr(scheduler.sys, "platform", "linux")
    monkeypatch.setattr(systemd, "available", lambda: True)
    monkeypatch.setattr(systemd, "_systemctl", systemctl)
    monkeypatch.setattr(systemd, "_loginctl", lambda *a: SimpleNamespace(
        returncode=state["linger"], stdout=f"Linger={state['allowed']}\n", stderr=""))
    return SimpleNamespace(calls=calls, state=state)


def test_unit_files_keep_odd_characters_in_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("TERRAINTEL_HOME", str(tmp_path / "my 100% news"))
    monkeypatch.setattr(sys, "executable", "/opt/a $b/python")
    run = systemd.build_run()
    assert f'Environment="TERRAINTEL_HOME={tmp_path}/my 100%% news"' in run
    assert 'ExecStart="/opt/a $$b/python" "-m" "terraintel" "run" "--trigger" "scheduled"' in run
    assert f"StandardOutput=append:{tmp_path}/my 100%% news/logs/scheduler.log" in run


def test_schedule_turns_on_reports_and_turns_off(linux):
    call("settings", "set", "schedule_times", "18:30,07:00")
    linux.calls.clear()
    result = call("schedule", "on")
    assert result.exit_code == 0 and "every day at 07:00, 18:30" in result.output and "logged" not in result.output
    assert [c for c in linux.calls if c[0] != "show"] == [("daemon-reload",), ("enable", systemd.TIMER), ("restart", systemd.TIMER)]
    timer = (systemd.units_dir() / systemd.TIMER).read_text()
    assert "OnCalendar=*-*-* 07:00:00\nOnCalendar=*-*-* 18:30:00\n" in timer and "Persistent=true" in timer

    status = scheduler.status()
    assert status["loaded"] and status["times"] == ["07:00", "18:30"] and status["last_exit"] is None and status["next"]
    linux.state["RUN"] = "ExecMainStatus=1\nExecMainExitTimestamp=Sun 2026-12-27 07:01:00 UTC\n"
    assert scheduler.status()["last_exit"] == 1
    assert "every day at 07:00, 18:30" in call("status").output

    assert "is off" in call("schedule", "off").output and not list(systemd.units_dir().iterdir())
    assert not scheduler.status()["loaded"] and scheduler.status()["next"] is None
    assert "was not on" in call("schedule", "off").output


def test_schedule_says_when_an_administrator_is_needed(linux, monkeypatch):
    linux.state["linger"] = 1
    monkeypatch.setattr(systemd.getpass, "getuser", lambda: "reader-with-a-long-name")
    assert "\n  sudo loginctl enable-linger reader-with-a-long-name\n" in call("schedule", "on").output
    linux.state["allowed"] = "yes"
    assert "sudo" not in call("schedule", "on").output
    monkeypatch.setattr(systemd, "available", lambda: False)
    result = call("schedule", "on")
    assert result.exit_code == 1 and "cron" in result.output


def test_background_dashboard(linux, monkeypatch):
    answers = iter([False, True])
    monkeypatch.setattr(systemd, "_answers", lambda port, seconds: next(answers))
    result = call("web", "--background", "--port", "5051", "--name", "https://MyPi.example.ts.net/")
    assert result.exit_code == 0 and "http://127.0.0.1:5051" in result.output
    unit = (systemd.units_dir() / systemd.WEB).read_text()
    assert '"web" "--port" "5051" "--name" "mypi.example.ts.net"' in unit and "WantedBy=default.target" in unit
    assert "always on at http://127.0.0.1:5051" in call("status").output
    assert "is off" in call("web", "--stop").output and systemd.dashboard_port() is None

    monkeypatch.setattr(systemd, "_answers", lambda port, seconds: True)
    taken = call("web", "--background")
    assert taken.exit_code == 1 and "already using port 5050" in taken.output and not (systemd.units_dir() / systemd.WEB).exists()


@pytest.mark.parametrize("arguments", [("--host", "0.0.0.0"), ("--name", "bad name")])
def test_background_dashboard_stays_private(linux, arguments):
    assert call("web", "--background", *arguments).exit_code == 1
    assert not systemd.units_dir().exists()


def test_dashboard_answers_only_to_names_it_was_given(database):
    client = create_app(database.path, names=["mypi.example.ts.net"]).test_client()
    for host, code in [("127.0.0.1:5050", 200), ("mypi.example.ts.net", 200), ("evil.example.ts.net", 403), ("ts.net", 403)]:
        assert client.get("/api/status", headers={"Host": host}).status_code == code


def test_next_run_is_the_nearest_time():
    now = datetime.now().replace(second=0, microsecond=0)
    soon, passed = now + timedelta(minutes=2), now - timedelta(minutes=2)
    upcoming = scheduler.next_run([f"{passed:%H:%M}", f"{soon:%H:%M}"])
    assert upcoming == soon.astimezone(timezone.utc).replace(tzinfo=None)
    assert scheduler.next_run([f"{passed:%H:%M}"]) > upcoming and scheduler.next_run([]) is None


def test_no_notification_without_a_desktop(monkeypatch):
    monkeypatch.setattr(notify.sys, "platform", "linux")
    monkeypatch.setattr(notify.shutil, "which", lambda name: None)
    assert notify.notify("Brief", "ready") is False
