from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Any

try:
    from dotenv import load_dotenv  # type: ignore
except Exception:
    load_dotenv = None  # type: ignore


DEFAULTS: Dict[str, Any] = {
    "GAS_WEB_APP_URL": "",
    "ORG_NAME": "Operations",
}


def load_config() -> Dict[str, Any]:
    # Load .env if available
    if load_dotenv is not None:
        try:
            load_dotenv()  # loads variables from a local .env into process env
        except Exception:
            pass

    cfg = dict(DEFAULTS)
    path = Path(__file__).resolve().parent / "config.local.json"
    if path.exists():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, dict):
                cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
        except Exception:
            pass
    # Environment overrides
    cfg["GAS_WEB_APP_URL"] = os.getenv("GAS_WEB_APP_URL", cfg["GAS_WEB_APP_URL"]) or ""
    cfg["ORG_NAME"] = os.getenv("ORG_NAME", cfg["ORG_NAME"]) or "Operations"
    return cfg
