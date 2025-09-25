from __future__ import annotations

from typing import Dict, Any, List

import pandas as pd
from pyomo import environ as pyo


def _validate_and_prepare(df: pd.DataFrame) -> pd.DataFrame:
    required = ["invoice_id", "money", "response_days", "team_name"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    df = df[required].copy()
    df["invoice_id"] = df["invoice_id"].astype(str)
    df["team_name"] = df["team_name"].astype(str)
    df["money"] = pd.to_numeric(df["money"], errors="coerce")
    df["response_days"] = pd.to_numeric(df["response_days"], errors="coerce")
    if (df["money"] <= 0).any():
        raise ValueError("All money values must be > 0")
    if (df["response_days"] <= 0).any():
        raise ValueError("All response_days must be > 0")
    return df.reset_index(drop=True)


def build_model(df: "pd.DataFrame", params: dict):
    """
    Simplest grouping model with actions: harsh, soft, or none per invoice.
    Constraints:
      - Per-invoice: at most one action (harsh/soft)
      - Per-team: at most one selected invoice (harsh or soft) across the team
    Objective: maximize sum_i adjusted_score_i * (y_harsh[i] + y_soft[i])
      adjusted_score_i = (money/response_days) * (1 + urgency)
      urgency = max(0, forget_time - response_days) / max(1, forget_time)
    """
    df = _validate_and_prepare(df)

    invoices = df["invoice_id"].tolist()
    N = len(invoices)
    teams = sorted(df["team_name"].unique().tolist())
    team_to_idx = {t: gi for gi, t in enumerate(teams)}
    team_of: List[int] = df["team_name"].map(team_to_idx).tolist()

    # Scoring with optional urgency via per-team forget_time mapping (or scalar fallback)
    base = (df["money"] / df["response_days"]).astype(float)
    ft_by_team: Dict[str, float] | None = params.get("forget_time_by_team")
    ft_scalar = params.get("forget_time", 0.0)
    if isinstance(ft_by_team, dict) and len(ft_by_team) > 0:
        team_ft = df["team_name"].map(ft_by_team).fillna(0.0).astype(float)
        denom = team_ft.where(team_ft >= 1.0, other=1.0)
        urg = (team_ft - df["response_days"]).clip(lower=0.0) / denom
        scores = (base * (1.0 + urg)).astype(float).tolist()
    else:
        forget_time = float(ft_scalar or 0.0)
        if forget_time > 0:
            urg = (forget_time - df["response_days"]).clip(lower=0.0) / max(1.0, forget_time)
            scores = (base * (1.0 + urg)).astype(float).tolist()
        else:
            scores = base.astype(float).tolist()

    m = pyo.ConcreteModel()
    m.I = pyo.RangeSet(0, N - 1)
    m.K = pyo.Set(initialize=["harsh", "soft"])  # actions tracked; none is implicit
    m.y = pyo.Var(m.I, m.K, domain=pyo.Binary)

    # One request per team (at most 1)
    # Per-invoice at most one action
    def one_action_rule(mdl, i):
        return sum(mdl.y[i, k] for k in mdl.K) <= 1
    m.OneAction = pyo.Constraint(m.I, rule=one_action_rule)

    # Per-team at most one selected invoice (harsh or soft)
    # Per-team capacities by action
    m.G = pyo.RangeSet(0, len(teams) - 1)
    cap_harsh_map: Dict[str, float] | None = params.get("cap_harsh_by_team")
    cap_soft_map: Dict[str, float] | None = params.get("cap_soft_by_team")
    cap_harsh_vec = [int(max(0, float((cap_harsh_map or {}).get(t, 1)))) for t in teams]
    cap_soft_vec = [int(max(0, float((cap_soft_map or {}).get(t, 1)))) for t in teams]

    def team_cap_harsh_rule(mdl, g):
        idxs = [i for i in range(N) if team_of[i] == g]
        if not idxs:
            return pyo.Constraint.Skip
        return sum(mdl.y[i, "harsh"] for i in idxs) <= cap_harsh_vec[g]

    def team_cap_soft_rule(mdl, g):
        idxs = [i for i in range(N) if team_of[i] == g]
        if not idxs:
            return pyo.Constraint.Skip
        return sum(mdl.y[i, "soft"] for i in idxs) <= cap_soft_vec[g]

    m.TeamCapHarsh = pyo.Constraint(m.G, rule=team_cap_harsh_rule)
    m.TeamCapSoft = pyo.Constraint(m.G, rule=team_cap_soft_rule)

    # Objective components and two-stage optimization support
    m.harsh_sum = pyo.Expression(expr=sum(scores[i] * m.y[i, "harsh"] for i in m.I))
    m.soft_sum = pyo.Expression(expr=sum(scores[i] * m.y[i, "soft"] for i in m.I))
    m.ObjHarsh = pyo.Objective(expr=m.harsh_sum, sense=pyo.maximize)
    m.ObjSoft = pyo.Objective(expr=m.soft_sum, sense=pyo.maximize)
    m.ObjSoft.deactivate()

    # Attach meta for extraction
    m._meta = {
        "invoices": invoices,
        "teams": teams,
        "team_of": team_of,
        "scores": scores,
        "df": df,
        "forget_time_by_team": ft_by_team,
        "cap_harsh_by_team": cap_harsh_map,
        "cap_soft_by_team": cap_soft_map,
    }
    return m, m._meta


def _detect_solver():
    # Only use SCIP
    name = "scip"
    try:
        solver = pyo.SolverFactory(name)
    except Exception:
        solver = None
    if solver is not None:
        try:
            if solver.available(False):
                return name, solver
        except Exception:
            pass
    return None, None


def solve_model(model, time_limit_sec: int | None = None) -> dict:
    name, solver = _detect_solver()
    if solver is None:
        return {"status": "no_solver", "message": "No MILP solver (SCIP) found. Please install SCIP."}

    try:
        if name == "scip" and time_limit_sec:
            solver.options["limits/time"] = float(time_limit_sec)
    except Exception:
        pass

    # Stage 1: maximize harsh_sum
    try:
        # Ensure correct objective activation
        if hasattr(model, "ObjSoft"):
            model.ObjSoft.deactivate()
        if hasattr(model, "ObjHarsh"):
            model.ObjHarsh.activate()
        results1 = solver.solve(model, tee=False)
    except Exception as e:
        return {"status": "solve_error", "message": f"Solver error (stage 1): {e}"}

    status = str(results1.solver.status)
    term = str(results1.solver.termination_condition)

    try:
        best_harsh = float(pyo.value(model.harsh_sum))
    except Exception:
        best_harsh = 0.0

    # Fix harsh_sum to its optimal value (within tolerance) and maximize soft_sum
    tol = 1e-6
    # Remove previous fix constraints if any
    if hasattr(model, "FixHarshLB"):
        model.del_component(model.FixHarshLB)
    if hasattr(model, "FixHarshUB"):
        model.del_component(model.FixHarshUB)
    model.FixHarshLB = pyo.Constraint(expr=model.harsh_sum >= best_harsh - tol)
    model.FixHarshUB = pyo.Constraint(expr=model.harsh_sum <= best_harsh + tol)

    try:
        if hasattr(model, "ObjHarsh"):
            model.ObjHarsh.deactivate()
        if hasattr(model, "ObjSoft"):
            model.ObjSoft.activate()
        results2 = solver.solve(model, tee=False)
    except Exception as e:
        return {"status": "solve_error", "message": f"Solver error (stage 2): {e}"}

    # Compose final status from stage 2
    status = str(results2.solver.status)
    term = str(results2.solver.termination_condition)

    try:
        obj_value = float(pyo.value(model.harsh_sum + model.soft_sum))
    except Exception:
        obj_value = None

    meta = model._meta
    I = range(len(meta["invoices"]))
    rows = []
    selected_count = 0
    selected_harsh = 0
    selected_soft = 0
    for i in I:
        vh = pyo.value(model.y[i, "harsh"]) or 0.0
        vs = pyo.value(model.y[i, "soft"]) or 0.0
        act = "none"
        if vh >= 0.5 and vs < 0.5:
            act = "harsh"
            selected_harsh += 1
        elif vs >= 0.5 and vh < 0.5:
            act = "soft"
            selected_soft += 1
        elif vh >= 0.5 and vs >= 0.5:
            # Shouldn't happen due to constraints; break ties preferring harsh
            act = "harsh"
            selected_harsh += 1
        sel = act != "none"
        if sel:
            selected_count += 1
        rows.append({
            "invoice_id": meta["invoices"][i],
            "team_name": meta["df"].loc[i, "team_name"],
            "money": float(meta["df"].loc[i, "money"]),
            "response_days": float(meta["df"].loc[i, "response_days"]),
            "score": float(meta["scores"][i]),
            "action": act,
            "selected": bool(sel),
        })

    out_df = pd.DataFrame(rows)
    out_df = out_df.sort_values(["selected", "action", "score"], ascending=[False, True, False]).reset_index(drop=True)

    return {
        "status": status,
        "termination": term,
        "obj_value": obj_value,
        "selected_df": out_df,
        "selected_count": selected_count,
        "selected_harsh": selected_harsh,
        "selected_soft": selected_soft,
        "teams": meta["teams"],
    }
