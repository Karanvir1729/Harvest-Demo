# Harvest Demo — AR Grouping MILP (Streamlit)

This demo contains a minimal Streamlit app (in `ar_group_milp/`) that formulates a simple grouping-aware selection problem as a MILP using Pyomo.

- Goal: for each invoice, choose one of {harsh, soft, none}.
- Constraints:
  - Per-invoice: at most one action.
  - Per-team capacities: each team has separate capacities for harsh and soft.
- Priority: two-stage optimization prioritizes harsh actions first (highest scores), then fills soft actions up to capacity.
- Scoring: `score = (money / response_days) * (1 + urgency)`, where urgency is based on a per-team `forget_time` you can edit in the UI.

Data schema (CSV):
- `invoice_id` (str)
- `money` (float > 0)
- `response_days` (float > 0)
- `team_name` (str)

Quick start
- Python 3.10+
- Solver: SCIP (required)
  - Recommended install via conda: `conda install -c conda-forge scip pyscipopt`
- Install deps and run the app:
  - `python -m venv .venv`
  - `source .venv/bin/activate`  (Windows: `.venv\Scripts\activate`)
  - `pip install -r ar_group_milp/requirements.txt`
  - `cd ar_group_milp`
  - `bash start.sh`  (or `streamlit run app.py`)

What’s inside
- `ar_group_milp/app.py` — Streamlit UI (file upload, per‑team settings, results + download)
- `ar_group_milp/model.py` — Pyomo MILP and two‑stage solver routine (SCIP only)
- `ar_group_milp/data/sample_invoices.csv` — sample data matching the schema
- `ar_group_milp/README.md` — detailed notes and usage

Notes
- If SCIP isn’t detected, the app will report a helpful error.
- The UI uses a dark theme override for readability.
