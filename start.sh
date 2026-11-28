#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORTS=(4000 5173 8000 5174)

fail() {
  echo
  echo "Not started: $*"
  exit 1
}

docker info >/dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and wait until it is ready.
  (If it cannot start and its log says 'WSL update required', run: wsl --update)"
echo "Starting the databases..."
docker compose -f "$ROOT/SIS/docker-compose.yml" up -d >/dev/null 2>&1 \
  || fail "the SIS database did not start: docker compose -f SIS/docker-compose.yml up -d"
docker compose -f "$ROOT/marsad/docker-compose.yml" up -d >/dev/null 2>&1 \
  || fail "the Marsad database did not start: docker compose -f marsad/docker-compose.yml up -d"
for db in mock-sis-db mrsad-db; do
  for _ in $(seq 1 60); do docker exec "$db" pg_isready -q >/dev/null 2>&1 && break; sleep 1; done
  docker exec "$db" pg_isready -q >/dev/null 2>&1 || fail "the $db container did not become ready"
done

busy=0
for port in "${PORTS[@]}"; do
  pid=$(netstat -ano | grep LISTENING | grep -E "[:.]$port " | awk '{print $5}' | sort -u | head -1)
  [ -z "$pid" ] && continue
  name=$(tasklist //FI "PID eq $pid" //FO CSV //NH | cut -d, -f1 | tr -d '"')
  container=$(docker ps --filter "publish=$port" --format '{{.Names}}')
  echo "Port $port is in use by $name (pid $pid)${container:+, the Docker container '$container'}."
  busy=1
done
[ "$busy" = 0 ] || fail "free the ports above first. 'bash stop.sh' ends an earlier run of this
  project; stop anything else yourself (a container with: docker stop <name>)."

PYTHON="$ROOT/marsad/backend/.venv/Scripts/python.exe"
[ -x "$PYTHON" ] || fail "marsad/backend/.venv is missing (README.md, First-time setup, step 3)"
"$PYTHON" -c "import mrsad_ml" >/dev/null 2>&1 \
  || fail "the virtual environment lacks mrsad_ml. Run: marsad/backend/.venv/Scripts/python -m pip install -e marsad/ML"
for app in SIS/backend_sis SIS/frontend_sis marsad/frontend; do
  [ -d "$ROOT/$app/node_modules" ] || fail "$app/node_modules is missing. Run npm install in $app"
done

open_window() {
  MSYS_NO_PATHCONV=1 cmd.exe /c start "" "$(cygpath -w "$ROOT/scripts/$1")" </dev/null >/dev/null 2>&1
}
wait_for() {
  for _ in $(seq 1 "$2"); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' "$1")" = 200 ] && return 0
    sleep 1
  done
  return 1
}

echo "Opening the SIS API..."
open_window run-sis-api.cmd
wait_for http://localhost:4000/health 60 || fail "the SIS API did not answer on :4000. See its window."
echo "Opening the SIS UI, the Marsad API and the Marsad UI..."
open_window run-sis-ui.cmd
open_window run-mrsad-api.cmd
open_window run-mrsad-ui.cmd
wait_for http://localhost:5173/ 60 || fail "the SIS UI did not answer on :5173. See its window."
wait_for http://localhost:5174/ 60 || fail "the Marsad UI did not answer on :5174. See its window."
wait_for http://localhost:8000/api/health 180 || fail "the Marsad API did not answer on :8000. See its window."

for _ in $(seq 1 90); do
  health=$(curl -s http://localhost:8000/api/health)
  case "$health" in *'"face_recognition":"ready"'*) break ;; esac
  sleep 2
done
echo
echo "Everything is running:"
echo "  Marsad      http://localhost:5174"
echo "  SIS        http://localhost:5173"
echo "  Marsad API  http://localhost:8000/docs"
echo "  health     $health"
case "$health" in
  *'"face_recognition":"ready"'*) ;;
  *) echo "  (face recognition is still loading: watch the Marsad API window for 'inference ready')" ;;
esac
echo
echo "Stop everything with: bash stop.sh   (add --all to stop the databases too)"
