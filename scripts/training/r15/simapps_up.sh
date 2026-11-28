#!/bin/bash
# Start the simulated-app servers (eval/pool/simapps_cfg.py ports) on this pool host if not running; the emulator reaches
# them at 10.0.2.2:<port>. Usage (on the host): bash scripts/training/r15/simapps_up.sh
cd ~/lfm3; mkdir -p logs /tmp/simapps
~/venv/bin/python -c "import flask" 2>/dev/null || ~/venv/bin/pip -q install flask==3.1.2 > /dev/null 2>&1
for spec in shop:18501 travel:18502 food:18503; do
  k=${spec%%:*}; p=${spec##*:}
  curl -s --max-time 3 "127.0.0.1:$p/state" > /dev/null && continue
  (setsid nohup ~/venv/bin/python simapps/$k/server.py --port $p --db /tmp/simapps/$k.db > logs/simapp_$k.log 2>&1 < /dev/null &)
done
sleep 4
for p in 18501 18502 18503; do printf "$p "; curl -s --max-time 3 -o /dev/null -w "%{http_code}\n" "127.0.0.1:$p/state"; done
