#!/usr/bin/env bash
# Downloads, starts and stops ClickHouse without Docker, for running experiments on a server.
# Works on Linux and macOS without root. Everything is kept in data/clickhouse/.
#
#   scripts/clickhouse.sh start | stop | status
set -euo pipefail

# Pinned, because small version changes can alter query plans.
# Keep it the same as the version in compose.yaml.
VERSION=26.8.68.13
RELEASE="https://github.com/ClickHouse/ClickHouse/releases/download/v$VERSION-lts"
URL=http://127.0.0.1:18123

cd "$(dirname "$0")/.."
HOME_DIRECTORY="$PWD/data/clickhouse"
PROGRAM="$HOME_DIRECTORY/clickhouse-$VERSION"
PID_FILE="$HOME_DIRECTORY/server.pid"

export TZ=UTC  # the same on every machine
export CLICKHOUSE_DATA="$HOME_DIRECTORY/server/"
export CLICKHOUSE_ACCESS="$HOME_DIRECTORY/server/access/"
export CLICKHOUSE_LOG="$HOME_DIRECTORY/server.log"
export CLICKHOUSE_CONFIG="$PWD/configs/clickhouse.yaml"
export CLICKHOUSE_ADMIN_PASSWORD="${CLICKHOUSE_ADMIN_PASSWORD:-admin}"

download() {
    [[ -x "$PROGRAM" ]] && return
    echo "Downloading ClickHouse $VERSION"
    case "$(uname -s)-$(uname -m)" in
        Linux-x86_64) download_linux amd64 ;;
        Linux-aarch64) download_linux arm64 ;;
        Darwin-arm64) curl -fL -o "$PROGRAM.partial" "$RELEASE/clickhouse-macos-aarch64" ;;
        Darwin-x86_64) curl -fL -o "$PROGRAM.partial" "$RELEASE/clickhouse-macos" ;;
        *) echo "No ClickHouse download for this system" >&2; exit 1 ;;
    esac
    chmod +x "$PROGRAM.partial"
    mv "$PROGRAM.partial" "$PROGRAM"
}

download_linux() {
    local package="clickhouse-common-static-$VERSION-$1.tgz"
    local folder
    folder="$(mktemp -d)"
    curl -fsSL -o "$folder/$package" "$RELEASE/$package"
    curl -fsSL -o "$folder/$package.sha512" "$RELEASE/$package.sha512"
    (cd "$folder" && sha512sum --check "$package.sha512")
    tar -xzf "$folder/$package" -C "$folder"
    mv "$folder/clickhouse-common-static-$VERSION/usr/bin/clickhouse" "$PROGRAM.partial"
    rm -r "$folder"
}

is_running() { [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; }
is_ready() { curl -fs "$URL/ping" >/dev/null 2>&1; }

start() {
    if is_running; then echo "Already running"; return; fi
    if is_ready; then echo "Another server is already using $URL" >&2; exit 1; fi
    mkdir -p "$CLICKHOUSE_DATA"
    download
    ulimit -n "$(ulimit -Hn)" 2>/dev/null || true
    nohup "$PROGRAM" server --config-file="$CLICKHOUSE_CONFIG" \
        >"$HOME_DIRECTORY/startup.log" 2>&1 </dev/null &
    echo $! >"$PID_FILE"
    for _ in $(seq 60); do
        if is_ready; then echo "ClickHouse $VERSION is ready at $URL"; return; fi
        is_running || break
        sleep 1
    done
    echo "ClickHouse did not start. See $HOME_DIRECTORY/startup.log" >&2
    exit 1
}

stop() {
    if ! is_running; then echo "Not running"; return; fi
    kill "$(cat "$PID_FILE")"
    while is_running; do sleep 1; done
    rm "$PID_FILE"
    echo "Stopped"
}

status() { if is_running; then echo "Running"; else echo "Not running"; fi; }

case "${1:-}" in
    start | stop | status) "$1" ;;
    *) echo "Usage: scripts/clickhouse.sh start | stop | status" >&2; exit 1 ;;
esac
