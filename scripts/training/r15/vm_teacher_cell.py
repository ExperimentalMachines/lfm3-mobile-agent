"""Blocking Colab cell for a teacher-only session: start vm_teacher.sh (build, convert, serve, tunnel) in its own
session, then print a heartbeat every 60 s so Colab never sees an idle VM. Env: EC2_IP, LPORT, RPORT."""
import os, subprocess, time
subprocess.Popen(["setsid", "bash", "/content/work/vm_teacher.sh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 start_new_session=True, env=dict(os.environ))
lp = os.environ.get("LPORT", "18093")
while True:
    h = subprocess.run(f"curl -s --max-time 3 127.0.0.1:{lp}/health; echo; tail -1 /content/srv/teach.log 2>/dev/null; "
                       "tail -c 120 /content/srv/build.log 2>/dev/null | tr '\\r\\n' '  '; echo; "
                       "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader", shell=True,
                       capture_output=True, text=True, errors="replace").stdout
    print("heartbeat", time.strftime("%H:%M:%S"), h.replace("\n", " | ")[:220], flush=True)
    time.sleep(60)
