#!/usr/bin/env bash
# =================================================================================================
# scripts/dev-phone.sh: run Marsad locally and open it on a phone (iPhone or any other) over the
# same Wi-Fi network.
#
# HOW TO RUN (any teammate, right after `git pull`):
#
#     bash scripts/dev-phone.sh                 # from the repo root (from elsewhere, give its path)
#
#   Always start it with `bash`, like start.sh. Then the file's executable bit does not matter,
#   and it runs the same on Windows (Git Bash), macOS and Linux. Nothing in it is specific to one
#   machine. It finds the repo from its own location and asks the operating system for this
#   computer's Wi-Fi address each time it runs. There is no IP address, user name or absolute
#   path to edit. Line endings: .gitattributes keeps *.sh files LF on every checkout, so Windows
#   clones run it too (bash fails on CRLF).
#
#   First-time setup is the same as for start.sh (README.md, "First-time setup"): the Python venv
#   in marsad/backend/.venv, `npm install` in SIS/backend_sis and marsad/frontend, the .env files,
#   and Docker running.
#
# OPTIONAL SETTINGS (environment variables; the defaults are the normal dev ports):
#
#     LAN_IP=192.168.1.50 bash scripts/dev-phone.sh   # use this address instead of detecting one
#     UI_PORT=5174  API_PORT=8000  SIS_PORT=4000      # ports for the UI, the Marsad API, the SIS
#     bash scripts/dev-phone.sh --open                # extra arguments go to the Vite dev server
#
# WHAT IT STARTS: the two databases (Docker, exactly as start.sh does), the SIS API (reused if one
# is already running), the Marsad API and the Marsad UI. The last two listen on every network
# interface, so the phone can reach them. The SIS UI is not started: the phone only needs Marsad.
# Everything this script started is stopped by Ctrl+C. The databases keep running, as with
# stop.sh.
#
# -------------------------------------------------------------------------------------------------
# ON THE IPHONE, STEP BY STEP
#
#   1. Connect the iPhone to the SAME Wi-Fi network as this computer (Settings > Wi-Fi). A phone
#      on mobile data, a guest network or a different router cannot see this computer.
#   2. Open Safari (or any browser).
#   3. In the address bar, type the address this script prints, for example
#      http://192.168.0.196:5174. Type it exactly, including "http://" and the ":5174" port.
#   4. Do NOT type "localhost" on the phone. On the phone, "localhost" means the phone itself, not
#      this computer, so it would find nothing. Use the numeric address printed below.
#   5. Sign in as usual. If the page never loads:
#        - check both devices really are on the same network;
#        - on Windows, allow node.exe and python.exe through the firewall on Private networks, and
#          make sure this Wi-Fi network is set to "Private", not "Public" (the notes printed at
#          the end say how);
#        - some routers isolate devices from each other ("AP/client isolation"). Turn that off, or
#          use another network.
#
#   What does not work on the phone over plain http:
#     - The camera pages. Browsers only allow the camera on https:// or on localhost, so
#       Attendance and Proctoring cannot use the phone's camera here. Everything else works.
#     - The university logo, if the SIS stores its URL as http://localhost:4000/... (the dev seed
#       does). The phone then shows a broken image, because to the phone "localhost" is itself.
#
#   Security: on plain http the password you type on the phone crosses the Wi-Fi unencrypted, and
#   the two servers accept connections from any device on the network. Use this on a network you
#   trust (home), with demo accounts, and stop it when you are done.
# =================================================================================================

# -u: an unset variable is an error. pipefail: a pipeline fails if any part fails. No -e: several
# steps below expect commands to fail (polling a port that is not up yet) and handle it.
set -uo pipefail

# ---- 0. Where the repo is ------------------------------------------------------------------------
# BASH_SOURCE[0] is this file. Its folder's parent is the repo root, wherever it was cloned. Every
# other path in this script is built from ROOT, so nothing depends on the user name or the folder
# the repo lives in.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

UI_PORT="${UI_PORT:-5174}"
API_PORT="${API_PORT:-8000}"
SIS_PORT="${SIS_PORT:-4000}"
VITE_ARGS=("$@") # anything after the script name goes to Vite (for example --open or --debug)

fail() {
  echo
  echo "Not started: $*" >&2
  exit 1
}

case "${1:-}" in
  -h | --help)
    # Print the comment block at the top of this file (every line up to `set -uo`).
    sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

# ---- 1. Which operating system ---------------------------------------------------------------------
# `uname -s` names the kernel. Git Bash on Windows reports MINGW64_NT-..., MSYS_NT-... or CYGWIN_...
# Each system finds its network address differently (step 2), keeps the Python venv's executable in
# a different folder, and stops processes differently (step 6).
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*) OS=windows ;;
  Darwin) OS=mac ;;
  Linux) OS=linux ;;
  *) OS=other ;;
esac

# WSL 2 runs Linux in a small virtual machine with its own private address, which a phone cannot
# reach. Say so instead of printing an address that will never work.
if [ "$OS" = linux ] && grep -qi microsoft /proc/version 2>/dev/null; then
  echo "Note: this looks like WSL. A phone usually cannot reach WSL 2's address; run this script"
  echo "      from Git Bash on Windows instead, or set LAN_IP to Windows' Wi-Fi address and forward"
  echo "      the ports yourself."
fi

# ---- 2. This computer's address on the Wi-Fi (LAN IPv4) ---------------------------------------------
# The phone needs an address it can reach: this computer's IPv4 address on the local network,
# typically 192.168.x.x or 10.x.x.x. A computer often has several (Wi-Fi, Ethernet, VPN, and on
# Windows the virtual adapters of WSL, Hyper-V and Docker). The right one is the address of the
# interface that holds the DEFAULT ROUTE, the one with a gateway to the router. Virtual adapters
# have none, so they are skipped. Each branch below asks the operating system for exactly that,
# at run time, and nothing is stored.

is_ipv4() { [[ "$1" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] && [[ "$1" != 127.* ]] && [[ "$1" != 169.254.* ]]; }

detect_lan_ip() {
  local ip=""
  case "$OS" in
    windows)
      # PowerShell's Get-NetIPConfiguration lists each adapter with its IPv4 address and gateway.
      # Keep the adapters that are up and have an IPv4 default gateway, prefer the lowest route
      # metric (the one Windows itself uses), and print its first IPv4 address. Unlike parsing
      # ipconfig's text, this does not depend on the display language. `tr -d '\r'` removes the
      # Windows line ending.
      ip=$(powershell.exe -NoProfile -NonInteractive -Command '
        Get-NetIPConfiguration |
          Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } |
          Sort-Object { $_.IPv4DefaultGateway[0].RouteMetric + $_.NetIPv4Interface.InterfaceMetric } |
          Select-Object -First 1 -ExpandProperty IPv4Address |
          Select-Object -First 1 -ExpandProperty IPAddress' 2>/dev/null | tr -d '\r' | head -n1)

      # Fallback: `ipconfig` text. Its labels are translated ("Default Gateway", "Standardgateway",
      # "Passerelle par défaut"...), so this reads the layout, not the words. Each adapter's block
      # starts at a line with no indent. Within a block, remember the value of the line containing
      # "IPv4". After it, a line ending in an address that is not a subnet mask (255.x) is the
      # gateway. Print that block's IPv4 address. Only adapters with a gateway qualify, as above.
      if ! is_ipv4 "$ip"; then
        ip=$(ipconfig 2>/dev/null | tr -d '\r' | awk '
          /^[^ \t]/ { addr = "" }
          /IPv4/ { if (match($0, /[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/)) addr = substr($0, RSTART, RLENGTH); next }
          addr != "" && /[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+[ \t]*$/ {
            if (match($0, /[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+[ \t]*$/)) {
              value = substr($0, RSTART, RLENGTH); gsub(/[ \t]/, "", value)
              if (value !~ /^255\./) { print addr; exit }
            }
          }')
      fi
      ;;
    mac)
      # `route -n get default` names the interface the default route uses (en0 is usually Wi-Fi),
      # and `ipconfig getifaddr` (macOS's own ipconfig, not Windows') prints its IPv4 address.
      # Fallback: the usual Wi-Fi and Ethernet interface names.
      local iface
      iface=$(route -n get default 2>/dev/null | awk '/interface:/ { print $2; exit }')
      [ -n "$iface" ] && ip=$(ipconfig getifaddr "$iface" 2>/dev/null)
      if ! is_ipv4 "$ip"; then
        for iface in en0 en1 en2; do
          ip=$(ipconfig getifaddr "$iface" 2>/dev/null) && is_ipv4 "$ip" && break
        done
      fi
      ;;
    linux | other)
      # `ip route get 1.1.1.1` asks the kernel which source address it WOULD use to reach the
      # internet. It is a lookup only and sends nothing. The word after "src" is the LAN address.
      # Fallback: the first address from `hostname -I`.
      ip=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{ for (i = 1; i < NF; i++) if ($i == "src") { print $(i + 1); exit } }')
      is_ipv4 "$ip" || ip=$(hostname -I 2>/dev/null | awk '{ print $1 }')
      ;;
  esac
  is_ipv4 "$ip" && echo "$ip"
}

if [ -n "${LAN_IP:-}" ]; then
  is_ipv4 "$LAN_IP" || fail "LAN_IP='$LAN_IP' is not an IPv4 address like 192.168.1.50"
else
  LAN_IP=$(detect_lan_ip) || true
  [ -n "$LAN_IP" ] || fail "could not find this computer's Wi-Fi address. Are you connected to a
  network? Set it yourself: LAN_IP=192.168.x.x bash scripts/dev-phone.sh
  (Windows: ipconfig; macOS: ipconfig getifaddr en0; Linux: hostname -I)"
fi
echo "This computer's address on the local network: $LAN_IP"

# ---- 3. Prerequisites (the same checks as start.sh) -----------------------------------------------
# The venv's Python lives in .venv/Scripts on Windows and in .venv/bin elsewhere.
if [ "$OS" = windows ]; then
  PYTHON="$ROOT/marsad/backend/.venv/Scripts/python.exe"
else
  PYTHON="$ROOT/marsad/backend/.venv/bin/python"
fi
[ -x "$PYTHON" ] || fail "marsad/backend/.venv is missing (README.md, First-time setup, step 3)"
for app in SIS/backend_sis marsad/frontend; do
  [ -d "$ROOT/$app/node_modules" ] || fail "$app/node_modules is missing. Run: npm install (in $app)"
done
command -v node >/dev/null 2>&1 || fail "Node.js is not installed or not on PATH"
command -v curl >/dev/null 2>&1 || fail "curl is not installed (it is used to check each server)"

# Is something already listening on a port?
#   - Windows: ask netstat for LISTENING sockets on that port (the same test start.sh uses). Probing
#     with curl would mislead here: Windows retries a refused localhost connection for about two
#     seconds, so a free port looks like a timeout, not a refusal.
#   - macOS/Linux: try to connect. curl's exit code 7 means "connection refused", so the port is
#     free; anything else means something answered.
port_busy() {
  if [ "$OS" = windows ]; then
    netstat -ano | grep LISTENING | grep -qE "[:.]$1 "
  else
    curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$1/"
    [ $? -ne 7 ]
  fi
}

# The API and the UI must be started here with phone settings (step 5), so their ports must be
# free. If the normal stack from start.sh is running, stop it first.
for port in "$API_PORT" "$UI_PORT"; do
  if port_busy "$port"; then
    fail "port $port is already in use (probably the normal dev stack). Stop it first:
  Windows: bash stop.sh    macOS/Linux: stop the servers you started (Ctrl+C in their terminals)"
  fi
done

# ---- 4. The databases --------------------------------------------------------------------------------
# Exactly what start.sh does: start both Postgres containers in the background (-d) and wait until
# each accepts connections. `up -d` does nothing to a container that is already running.
docker info >/dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and wait until it is ready."
echo "Starting the databases..."
docker compose -f "$ROOT/SIS/docker-compose.yml" up -d >/dev/null 2>&1 \
  || fail "the SIS database did not start: docker compose -f SIS/docker-compose.yml up -d"
docker compose -f "$ROOT/marsad/docker-compose.yml" up -d >/dev/null 2>&1 \
  || fail "the Marsad database did not start: docker compose -f marsad/docker-compose.yml up -d"
for db in mock-sis-db mrsad-db; do
  for _ in $(seq 1 60); do docker exec "$db" pg_isready -q >/dev/null 2>&1 && break; sleep 1; done
  docker exec "$db" pg_isready -q >/dev/null 2>&1 || fail "the $db container did not become ready"
done

# ---- 5. The servers ----------------------------------------------------------------------------------
# Each server runs in the background (&) of this one terminal, and its output is shown with a
# prefix, such as [api], so you can tell the logs apart. `> >(prefix api)` sends the output
# through a small sed that adds the prefix. It is process substitution, not a pipe, so $! is still
# the server's own process id, which is what step 6 needs to stop it.
#
# Binding: a server that listens on 127.0.0.1 (localhost) can only be reached from this computer.
# Listening on 0.0.0.0 means "every network interface", which includes the Wi-Fi one. That is
# what lets the phone in. The Marsad API gets --host 0.0.0.0, and Vite gets --host 0.0.0.0.
#
# (Step 6 below installs the clean-up before step 7 starts anything.)
#
# The phone's view of the URLs: the UI runs in the phone's browser, so it must call the API at
# http://<LAN_IP>:<API_PORT>, not localhost. VITE_MRSAD_API_URL sets that when Vite starts. Vite
# gives variables already in the environment priority over .env files, so nothing on disk changes.
# The API in turn only accepts calls and WebSockets from origins listed in CORS_ORIGINS (exact
# scheme://host:port, comma-separated). Both the PC's and the phone's address of the UI are
# listed. The environment variable outranks marsad/backend/.env, which is left untouched.

prefix() { sed -u "s/^/[$1] /" 2>/dev/null || sed "s/^/[$1] /"; }
STARTED=()      # process ids this script started (step 6 stops exactly these)
STARTED_PORTS=() # their ports, for the Windows clean-up

start_server() { # name port dir command...
  local name=$1 port=$2 dir=$3
  shift 3
  # A subshell changes into the app's folder and `exec`s the server, so the background process
  # IS the server (no extra npm or shell in between to forward signals through).
  (cd "$ROOT/$dir" && exec "$@") > >(prefix "$name") 2>&1 &
  STARTED+=("$!")
  STARTED_PORTS+=("$port")
}

wait_for() { # url seconds: wait until the URL answers 200, for at most that many seconds
  # $SECONDS is bash's own clock (seconds since the script started). A deadline on it, rather than
  # a number of attempts, keeps the limit honest when one failed attempt itself takes seconds.
  local deadline=$((SECONDS + $2))
  while true; do
    [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$1")" = 200 ] && return 0
    [ "$SECONDS" -ge "$deadline" ] && return 1
    sleep 1
  done
}

# ---- 6. Stopping everything on Ctrl+C (and on any exit) -----------------------------------------------
# Installed BEFORE the first server starts, so even a failed start leaves nothing running.
# `trap cleanup EXIT` runs cleanup however the script ends: Ctrl+C, a failed start, or a server
# that crashed. INT (Ctrl+C) and TERM are turned into a normal exit, so cleanup runs once.
#   - macOS/Linux: send TERM to each server this script started. uvicorn and node shut down
#     cleanly on TERM (the API also stops its face-recognition worker processes). Anything still
#     alive after 10 seconds is killed.
#   - Windows: Git Bash's signals do not reach native Windows programs reliably, and the venv's
#     python.exe is a launcher with the real Python, and its worker processes, beneath it. So the
#     whole process tree is ended with `taskkill /T /F`, using the Windows process id that Git
#     Bash records in /proc/<pid>/winpid. Then whatever still listens on our ports (node.exe or
#     python.exe only, the same rule as stop.sh) is ended too.
# The databases are left running, as stop.sh does. `bash stop.sh --all` stops them on Windows.
CLEANED=0
cleanup() {
  [ "$CLEANED" = 1 ] && return
  CLEANED=1
  [ ${#STARTED[@]} -eq 0 ] && return
  echo
  echo "Stopping what this script started..."
  local pid port winpid name
  if [ "$OS" = windows ]; then
    for pid in "${STARTED[@]}"; do
      winpid=$(cat "/proc/$pid/winpid" 2>/dev/null) && taskkill //PID "$winpid" //T //F >/dev/null 2>&1
    done
    for port in "${STARTED_PORTS[@]}"; do
      for winpid in $(netstat -ano | grep LISTENING | grep -E "[:.]$port " | awk '{print $5}' | sort -u); do
        name=$(tasklist //FI "PID eq $winpid" //FO CSV //NH | cut -d, -f1 | tr -d '"')
        case "$name" in node.exe | python.exe) taskkill //PID "$winpid" //T //F >/dev/null 2>&1 ;; esac
      done
    done
  else
    kill -TERM "${STARTED[@]}" 2>/dev/null
    for _ in $(seq 1 10); do
      local alive=0
      for pid in "${STARTED[@]}"; do kill -0 "$pid" 2>/dev/null && alive=1; done
      [ "$alive" = 0 ] && break
      sleep 1
    done
    kill -KILL "${STARTED[@]}" 2>/dev/null
  fi
  echo "Stopped. (The databases are still running.)"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# ---- 7. Start the servers --------------------------------------------------------------------------------
# The SIS API. Marsad's backend calls it server-to-server on this computer, so it never needs to be
# reachable from the phone. If one is already running (from start.sh, say), reuse it, and leave
# it running afterwards. `node src/server.js` is `npm start` without the npm wrapper (plain node,
# not --watch; see README "Running it").
if wait_for "http://localhost:$SIS_PORT/health" 1; then
  echo "Using the SIS API already running on :$SIS_PORT"
else
  echo "Starting the SIS API on :$SIS_PORT..."
  start_server sis "$SIS_PORT" SIS/backend_sis env PORT="$SIS_PORT" node src/server.js
  wait_for "http://localhost:$SIS_PORT/health" 60 || fail "the SIS API did not answer on :$SIS_PORT (see the [sis] lines above)"
fi

# The Marsad API: one uvicorn worker (the app keeps state in memory and must run as one process),
# listening on all interfaces. PYTHONUNBUFFERED makes its log lines appear at once.
echo "Starting the Marsad API on 0.0.0.0:$API_PORT..."
start_server api "$API_PORT" marsad/backend env \
  PYTHONUNBUFFERED=1 \
  CORS_ORIGINS="http://localhost:$UI_PORT,http://$LAN_IP:$UI_PORT" \
  SIS_BASE_URL="http://localhost:$SIS_PORT" \
  "$PYTHON" -m uvicorn app.main:app --host 0.0.0.0 --port "$API_PORT" --workers 1

# The Marsad UI: Vite's dev server, called through node directly (no npx or npm wrapper). --host
# 0.0.0.0 opens it to the network. --strictPort fails rather than silently moving to another
# port the phone would not know. --clearScreen false keeps Vite from wiping the address printed
# at the end. Any arguments given to this script are added last.
echo "Starting the Marsad UI on 0.0.0.0:$UI_PORT..."
start_server ui "$UI_PORT" marsad/frontend env \
  VITE_MRSAD_API_URL="http://$LAN_IP:$API_PORT" \
  node node_modules/vite/bin/vite.js --host 0.0.0.0 --port "$UI_PORT" --strictPort --clearScreen false \
  ${VITE_ARGS[@]+"${VITE_ARGS[@]}"}

wait_for "http://localhost:$UI_PORT/" 60 || fail "the Marsad UI did not answer on :$UI_PORT (see the [ui] lines above)"
echo "Waiting for the Marsad API (loading face recognition can take a minute)..."
wait_for "http://localhost:$API_PORT/api/health" 180 || fail "the Marsad API did not answer on :$API_PORT (see the [api] lines above)"

# Check the network addresses from this computer too. It proves the servers really listen on the
# Wi-Fi interface. It cannot prove the firewall lets the PHONE in, because local traffic skips
# the firewall.
lan_ok=1
wait_for "http://$LAN_IP:$UI_PORT/" 5 || lan_ok=0
wait_for "http://$LAN_IP:$API_PORT/api/health" 5 || lan_ok=0

# ---- 8. What to open -----------------------------------------------------------------------------------
cat <<EOF

=====================================================================================
  Marsad is running. Open it on your iPhone:

      http://$LAN_IP:$UI_PORT

  On this computer:      http://localhost:$UI_PORT
  API health (optional): http://$LAN_IP:$API_PORT/api/health

  - The phone must be on the SAME Wi-Fi as this computer. On the phone, type the
    address above in Safari. "localhost" on the phone means the phone itself.
  - Windows: if a firewall prompt appears for node.exe or python.exe, click Allow (Private
    networks). Also set this Wi-Fi to "Private" (Settings > Network & internet > Wi-Fi >
    your network > Private). If you once clicked Cancel, an administrator can open the
    two ports with:
      netsh advfirewall firewall add rule name="Marsad dev phone" dir=in action=allow protocol=TCP localport=$UI_PORT,$API_PORT profile=private
  - Over plain http the camera pages cannot use the phone's camera (browsers require
    https), and your password crosses the Wi-Fi unencrypted: use a trusted network and
    demo accounts.

  Press Ctrl+C to stop everything this script started.
=====================================================================================
EOF
[ "$lan_ok" = 1 ] || echo "WARNING: http://$LAN_IP:$UI_PORT did not answer even from this computer. Is $LAN_IP this computer's current address? Set LAN_IP=... to override."

# Keep running while all the servers we started are alive. If one stops on its own (a crash), say
# which one and exit, which triggers the clean-up above. `kill -0` sends no signal: it only
# checks that the process exists.
while true; do
  for i in "${!STARTED[@]}"; do
    if ! kill -0 "${STARTED[$i]}" 2>/dev/null; then
      echo "A server on :${STARTED_PORTS[$i]} stopped on its own; see its log lines above." >&2
      exit 1
    fi
  done
  sleep 2
done
