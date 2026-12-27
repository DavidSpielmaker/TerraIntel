#!/bin/bash
# Follows docs/HOSTING.md on a small Debian 13 computer, the system that Raspberry Pi OS is built on. The computer is
# a Docker container that boots, shuts down and boots again like a real one. Needs Docker and the internet.
#   tests/linux_setup.sh            with polkit, as on a Raspberry Pi: a user may keep their own services on
#   tests/linux_setup.sh minimal    without it, as on some cloud servers: that takes an administrator
set -euo pipefail

shows() {  # PATTERN COMMAND...: print what the command says, and stop unless the pattern is in it
    local pattern=$1 text
    shift
    text=$("$@" 2>&1) || true
    echo "$text"
    grep -qE "$pattern" <<<"$(tr -s '\n ' '  ' <<<"$text")" || { echo "MISSING: $pattern"; exit 1; }
}

kind=${1:-pi}
work=$(mktemp -d)
root() { docker exec small-computer "$@"; }
login() {  # COMMAND: as if typed after logging in over SSH
    ssh -i "$work/key" -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        reader@127.0.0.1 "bash -lc $(printf %q "$*")"
}
wait_for() {  # SECONDS COMMAND...
    local tries=$1
    shift
    for _ in $(seq "$tries"); do "$@" >/dev/null 2>&1 && return; sleep 1; done
    echo "GAVE UP: $*"
    exit 1
}
dashboard() { root curl -fsS -H "Host: news.example.ts.net" http://127.0.0.1:5050/api/status; }
finish() {
    local code=$?
    [ $code = 0 ] || root journalctl --no-pager -n 80 || true
    docker rm -f small-computer >/dev/null 2>&1 || true
    rm -rf "$work"
    exit $code
}
trap finish EXIT

echo "== Starting the computer ($kind)"
docker build -q -t small-computer --build-arg EXTRA="$([ "$kind" = minimal ] || echo polkitd)" - <<'END'
FROM debian:13
ARG EXTRA
RUN apt-get -qq update && apt-get -qq install -y systemd-sysv dbus-user-session libpam-systemd openssh-server curl python3 $EXTRA >/dev/null 2>&1
RUN useradd --create-home --shell /bin/bash reader && install -d -m 700 -o reader /home/reader/.ssh
CMD ["/sbin/init"]
END
docker run -d --name small-computer --privileged --cgroupns private --memory 1g --tmpfs /run -p 127.0.0.1:2222:22 small-computer
ssh-keygen -q -t ed25519 -N "" -f "$work/key"
docker cp "$work/key.pub" small-computer:/home/reader/.ssh/authorized_keys
docker cp "$(git rev-parse --show-toplevel)" small-computer:/home/reader/TerraIntel
root chown -R reader: /home/reader
wait_for 60 login true

echo "== Installing"
shows "apt install python3-venv" login "cd TerraIntel && ./install.sh"
root sh -c "apt-get -qq install -y python3-venv >/dev/null 2>&1"
login "cd TerraIntel && ./install.sh"
shows "Missing keys" login terraintel status  # a new login finds the command

echo "== The dashboard, reachable by the names it was given only"
if [ "$kind" = minimal ]; then
    shows "stays on at .*sudo loginctl enable-linger" login terraintel web --background --name news.example.ts.net
    root loginctl enable-linger reader
else
    login terraintel web --background --name news.example.ts.net | tee "$work/out"
    if grep -q sudo "$work/out"; then exit 1; fi
fi
[ "$(root curl -s -o /dev/null -w '%{http_code}' -H 'Host: other.example' http://127.0.0.1:5050/)" = 403 ]
login "systemd-analyze --user verify .config/systemd/user/terraintel-web.service"

echo "== The power fails, and a run is due while it is off"
login 'terraintel settings set schedule_times "$(date -d "+90 seconds" +%H:%M)" && terraintel schedule on' | tee "$work/out"
if grep -q sudo "$work/out"; then exit 1; fi  # that is done by now
login "systemd-analyze --user verify .config/systemd/user/terraintel.service .config/systemd/user/terraintel.timer"
sleep 5
dashboard >/dev/null  # nobody is logged in now
docker kill small-computer
sleep 90
docker start small-computer

echo "== Everything comes back by itself, before anyone logs in"
wait_for 60 dashboard
finished() { dashboard | grep -q '"running":false,.*"last_run":{"id"'; }
wait_for 240 finished
shows "every day at.*always on at.*Last run.*scheduled, (ok|partial)" login terraintel status
login "systemctl --user show terraintel.service terraintel-web.service -p Id -p ExecMainStatus -p MemoryPeak"

echo "== Moving the data"
login "terraintel backup copy --keys && TERRAINTEL_HOME=second terraintel import copy"

echo "== Updating restarts the dashboard"
before=$(login systemctl --user show terraintel-web.service -p MainPID)
login "cd TerraIntel && ./install.sh"
wait_for 30 dashboard
[ "$before" != "$(login systemctl --user show terraintel-web.service -p MainPID)" ]

echo "== Turning it off"
login "terraintel web --stop && terraintel schedule off"
[ -z "$(login ls .config/systemd/user/*.service .config/systemd/user/*.timer 2>/dev/null)" ]
echo "== All good"
