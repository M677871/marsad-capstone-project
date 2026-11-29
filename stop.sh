#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

powershell.exe -NoProfile -Command '
  Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq "cmd.exe" -and $_.CommandLine -match "\\scripts\\run-(sis|mrsad)-(api|ui)\.cmd" } |
    ForEach-Object {
      taskkill /PID $_.ProcessId /T /F | Out-Null
      "closed the window running " + [regex]::Match($_.CommandLine, "run-[a-z-]+\.cmd").Value
    }
'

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

if [ "${1:-}" = "--all" ]; then
  docker compose -f "$ROOT/SIS/docker-compose.yml" stop >/dev/null 2>&1 && echo "stopped the SIS database"
  docker compose -f "$ROOT/marsad/docker-compose.yml" stop >/dev/null 2>&1 && echo "stopped the Marsad database"
fi
echo "Stopped."
