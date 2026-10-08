#!/usr/bin/env bash
# Stops what start.sh started (run.md). From Git Bash, in the repo root:
#
#     bash stop.sh          closes the four app windows
#     bash stop.sh --all    ... and stops the two database containers too
#
# It only ever ends this project's own app processes. A port held by Docker or any other program
# is reported and left alone.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# -- 1. The windows start.sh opened: each runs one of scripts/run-*.cmd. End each with its children
#       (npm, node, the Python API and its face-recognition worker).
powershell.exe -NoProfile -Command '
  Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq "cmd.exe" -and $_.CommandLine -match "\\scripts\\run-(sis|mrsad)-(api|ui)\.cmd" } |
    ForEach-Object {
      taskkill /PID $_.ProcessId /T /F | Out-Null
      "closed the window running " + [regex]::Match($_.CommandLine, "run-[a-z-]+\.cmd").Value
    }
'

# -- 2. Anything of ours still on the app ports, such as an app started by hand in a terminal.
#       Only node and python are ended.
for port in 4000 5173 8000 5174; do
  for pid in $(netstat -ano | grep LISTENING | grep -E "[:.]$port " | awk '{print $5}' | sort -u); do
    name=$(tasklist //FI "PID eq $pid" //FO CSV //NH | cut -d, -f1 | tr -d '"')
    case "$name" in
      node.exe | python.exe) taskkill //PID "$pid" //T //F >/dev/null 2>&1 && echo "stopped $name on :$port" ;;
      "") ;;
      *) echo "left alone: $name holds :$port (not part of this project)" ;;
    esac
  done
done

# -- 3. --all: the databases too ---------------------------------------------------------------------
if [ "${1:-}" = "--all" ]; then
  docker compose -f "$ROOT/SIS/docker-compose.yml" stop >/dev/null 2>&1 && echo "stopped the SIS database"
  docker compose -f "$ROOT/marsad/docker-compose.yml" stop >/dev/null 2>&1 && echo "stopped the Mrsad database"
fi
echo "Stopped."
