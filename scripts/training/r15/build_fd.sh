#!/bin/bash
# App-coverage training rows: all app-coverage rollout folders (Main, MAI-UI, hydrogen) + every judge verdict file.
# Usage: bash scripts/training/r15/build_fd.sh <out_dir>
cd /Users/alpha/lfm3-android; R=results/round15/rollouts
D=$(ls -d $R/fd_ec2_main $R/fd_az5_main $R/fdroid_main_mac $R/fd_az1_teacher $R/fd_az4_teacher $R/fd_az3_teacher $R/fd_az2_teacher $R/fdroid_teacher_agy 2>/dev/null)
J=$(ls results/fdroid/judge/*_verdicts*.json)
.venv-data/bin/python data/round15_rows.py --rollouts $D --out $1 --cap 10 --per_instance 2 --match 3.0 --rec_cap 40 --dedup 2 --judged $J
