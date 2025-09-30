from __future__ import annotations

from typing import Dict, Any

import json
import os

import pandas as pd
from templates import render_request

try:
    import requests  # type: ignore
except Exception:  # requests may not be installed in some environments
    requests = None  # type: ignore


def build_gas_payload(selected_df: pd.DataFrame, org: str | None = None) -> Dict[str, Any]:
    df = selected_df.copy()
    df = df[df.get("selected", False) == True]
    df = df[["invoice_id", "team_name", "action", "money", "response_days"]].reset_index(drop=True)

    entries = []
    for team, grp in df.groupby("team_name"):
        items = []
        for _, r in grp.iterrows():
            tone = str(r["action"])  # 'harsh' or 'soft'
            invoice_id = str(r["invoice_id"])
            money = float(r["money"]) if pd.notnull(r["money"]) else None
            response_days = float(r["response_days"]) if pd.notnull(r["response_days"]) else None
            body = render_request(
                tone=tone,
                team_name=str(team),
                invoice_id=invoice_id,
                org=org or os.getenv("ORG_NAME", "Operations"),
                money=money,
                response_days=response_days,
            )
            items.append({
                "invoice_id": invoice_id,
                "action": tone,
                "money": money,
                "response_days": response_days,
                "body": body,
            })
        entries.append({
            "team_name": str(team),
            "recipient": f"{team}@gmail.com",
            "items": items,
        })
    payload: Dict[str, Any] = {"org": org or os.getenv("ORG_NAME", "Operations"), "entries": entries}
    return payload


def send_requests_via_gas(selected_df: pd.DataFrame, gas_web_app_url: str, org: str | None = None) -> Dict[str, Any]:
    if requests is None:
        return {"ok": False, "error": "requests not installed; cannot POST to GAS"}
    if not gas_web_app_url:
        return {"ok": False, "error": "Missing GAS Web App URL"}
    payload = build_gas_payload(selected_df, org=org)
    try:
        resp = requests.post(gas_web_app_url, data=json.dumps(payload), headers={"Content-Type": "application/json"}, timeout=20)
        return {"ok": resp.ok, "status_code": resp.status_code, "text": resp.text}
    except Exception as e:
        return {"ok": False, "error": str(e)}
