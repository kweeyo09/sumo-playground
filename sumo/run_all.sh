#!/bin/bash
# Runs all scenarios x 3 seeds (2 in parallel). Seed 1 also records the 10-minute 3D-viewer window.
cd "$(dirname "$0")"
for s in B0_today S1_fixed S2_smart S3_table S4_smart_table; do
  python3 run_scenario.py $s 1 --record > out/log_$s_1.txt 2>&1 &
  python3 run_scenario.py $s 2 > out/log_$s_2.txt 2>&1
  wait
  python3 run_scenario.py $s 3 > out/log_$s_3.txt 2>&1
done
echo DONE
