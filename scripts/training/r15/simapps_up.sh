#!/bin/bash
# Start the simulated-app servers (eval/pool/simapps_cfg.py ports) on this pool host if not running; the emulator reaches
# them at 10.0.2.2:<port>. One set per runner: pass the runner's SIMAPPS_PORT_OFFSET (0, 100, 200, ...) so concurrent
# runners never share an app's data. Usage (on the host): bash scripts/training/r15/simapps_up.sh [offset]
# Env: REPO (default ~/lfm3), PY (default ~/venv/bin/python).
OFF=${1:-0}; REPO=${REPO:-$HOME/lfm3}; PY=${PY:-$HOME/venv/bin/python}
cd "$REPO"; mkdir -p logs /tmp/simapps; SETSID=$(command -v setsid)
$PY -c "import flask" 2>/dev/null || $PY -m pip -q install flask==3.1.2 > /dev/null 2>&1
for spec in shop:18501 travel:18502 food:18503 chat:18504 dating:18505; do
  k=${spec%%:*}; p=$(( ${spec##*:} + OFF ))
  curl -s --max-time 3 "127.0.0.1:$p/state" > /dev/null && continue
  ($SETSID nohup $PY simapps/$k/server.py --port $p --db /tmp/simapps/$k.$p.db > logs/simapp_$k.$p.log 2>&1 < /dev/null &)
done
sleep 4
for b in 18501 18502 18503 18504 18505; do p=$((b + OFF)); printf "$p "; curl -s --max-time 3 -o /dev/null -w "%{http_code}\n" "127.0.0.1:$p/state"; done
