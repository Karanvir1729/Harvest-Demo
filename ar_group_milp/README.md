# Simple Team Selection MILP — Streamlit Demo

This minimal repo solves a simple grouping problem with Pyomo: for each invoice, choose harsh, soft, or no action, with the constraint that at most one invoice per team is selected (harsh or soft). The objective maximizes `money / response_days` with an optional per-team urgency boost using `forget_time`. A Streamlit UI lets you upload a CSV, edit per-team `forget_time` in a table, and download the selection.

## Repository

```
ar_group_milp/
  app.py                 # Streamlit UI (demo)
  model.py               # Pyomo model + solver helpers
  data/sample_invoices.csv
  requirements.txt
  README.md
  config.example.json   # Example config (copy to config.local.json)
  .env.example          # Example env file (copy to .env)
  gas/Code.gs           # Apps Script to send emails
  gas/README.md         # Deployment instructions for GAS Web App
```

## Requirements

- Python 3.10+
- Libraries: `pyomo`, `pandas`, `numpy`, `streamlit`, `matplotlib`, `requests`
- Solver: SCIP only. The app uses SCIP and reports a helpful error if it is not found.

Install Python deps:

```
pip install -r requirements.txt
```

## Install solver (SCIP)

You need SCIP available to Pyomo:

- Conda (recommended):
  - `conda install -c conda-forge scip pyscipopt`
- macOS (Homebrew formula for SCIP is not officially provided for Pyomo). Consider using conda above.
- Linux: use conda above, or build SCIP from source and ensure the `scip` binary is in PATH.
- Windows: use conda above, or WSL with Linux/conda.

## Run the demo

```
python -m venv .venv
source .venv/bin/activate  # (.venv\Scripts\activate on Windows)
pip install -r requirements.txt
streamlit run app.py
```

Then upload a CSV or use the provided sample.

### Email automation via GAS

- After running optimization, the UI includes an "Email Automation (GAS)" section.
- Deploy the GAS Web App using `gas/Code.gs` (see `gas/README.md`).
- Paste the Web App URL into the Streamlit input and click "Send Harsh/Soft requests via GAS".
- The GAS app sends harsh/soft emails using a clear built‑in template (no LLM) to `team_name@gmail.com` for each selected invoice.

### Generate all requests as text (no emails)

- After optimization, click "Build all_requests.txt".
- The app generates one text file containing every filled request, separated by `(----------------)` lines.
- Each entry includes invoice details: ID, amount, and target response days.

### Configuration and secrets

- Copy `config.example.json` to `config.local.json` and fill values:
  - `GAS_WEB_APP_URL`: your deployed GAS Web App URL
  - `ORG_NAME`: organization name shown in email signature
- `config.local.json` is git‑ignored. You can also override via env vars:
  - `GAS_WEB_APP_URL`, `ORG_NAME`

Links
- GAS Web App deploy instructions (to get the Web App URL): https://developers.google.com/apps-script/concepts/web-apps
- Gmail sending uses your Google account permissions; first run will prompt authorization in GAS.

### Quick start script

From the `ar_group_milp` folder you can also use:

```
bash start.sh
```

Options:
- `PORT=8502 bash start.sh` — choose a different port
- `bash start.sh --skip-install` — skip dependency installation
- `bash start.sh --reinstall` — force reinstall dependencies

## CSV schema

Columns (no extras required):

- `invoice_id` (str)
- `money` (float > 0)
- `response_days` (float > 0)
- `team_name` (str)

Sample (`data/sample_invoices.csv`):

```
invoice_id,money,response_days,team_name
INV001,1200,3,Alpha
INV002,800,7,Alpha
INV003,5200,5,Beta
...
```

## Model overview (pure MILP)

- Variables: y[i, k] ∈ {0,1} for invoice i and k ∈ {harsh, soft}; none is implied when both are 0.
- Per-invoice constraint: Σ_k y[i, k] ≤ 1 (at most one action).
- Per-team capacity constraints: for each team g,
  - Σ_{i∈g} y[i, harsh] ≤ cap_harsh[g]
  - Σ_{i∈g} y[i, soft] ≤ cap_soft[g]
- Objective: maximize Σ_i adjusted_score_i · (y[i,harsh] + y[i,soft]) where adjusted_score_i = (money_i/response_days_i) · (1 + urgency_i), urgency_i = max(0, forget_time_team(i) − response_days_i)/max(1, forget_time_team(i)).

## App outputs

- KPI row: objective (sum of scores), team count, selected count, harsh count, soft count
- Tables: per-team editor (forget_time, cap_harsh, cap_soft); selected invoices and all invoices with action; rows highlight on hover and are color-coded by action
- Download `selection.csv`

## Notes

- The app reports missing solver or solve errors gracefully.
