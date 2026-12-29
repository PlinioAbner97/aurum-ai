AURUM v0.6.3.2 — BLS bridge fallback
Upload main.py and macro.py to GitHub root; deploy Render first.
Replace bridge/run.py and add bridge/calendar_sync.py locally and in GitHub.
Restart the Windows bridge with the existing environment variables.
Keep PAPER_ENABLED=false. No new environment variables or SQL changes.
Expected console: Calendar BLS synced | events=N, or explicit error.
API macro: bls_source, bls_bridge_age_seconds, bls_status, bls_error.
BLS fallback cache is in RAM, expires after 30 minutes; resync every 15 minutes.
BEA/FOMC automation and persistent calendar storage are not implemented.
Calendar remains Unverified without existing manual coverage. No real orders.
Local fixture tests only; live BLS and Render not tested.
