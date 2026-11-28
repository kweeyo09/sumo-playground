@echo off
REM Windows version of run_all.sh: all scenarios x 3 seeds, then export results + viewer data.
cd /d "%~dp0"
for %%s in (B0_today S1_fixed S2_smart S3_table S4_smart_table S5_smart_dyn S6_stagger S7_stagger_table) do (
  python run_scenario.py %%s 1 --record
  python run_scenario.py %%s 2
  python run_scenario.py %%s 3
)
python export_results.py
