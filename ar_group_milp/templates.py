from __future__ import annotations

from typing import Optional


def subject_for_request(tone: str, org: str, team_name: str, invoice_id: str) -> str:
    t = 'Harsh' if (tone or '').lower() == 'harsh' else 'Soft'
    inv = f" invoice {invoice_id}" if invoice_id else " invoice"
    return f"[{org}] {t} request for {team_name}:{inv}"


def render_request(
    tone: str,
    team_name: str,
    invoice_id: str,
    org: str,
    money: Optional[float],
    response_days: Optional[float],
) -> str:
    is_harsh = (tone or '').lower() == 'harsh'
    urgency = (
        'This requires immediate attention. Please prioritize this item.'
        if is_harsh
        else 'We appreciate your timely assistance on this item.'
    )
    # Build a clear, concise message that includes invoice details.
    details = []
    details.append(f"Invoice ID: {invoice_id}")
    if money is not None:
        details.append(f"Amount: {money}")
    if response_days is not None:
        details.append(f"Target response: {response_days} day(s)")

    details_block = "\n".join(f"- {line}" for line in details)
    body = (
        f"Hello {team_name} team,\n\n"
        f"Please take action on the following invoice:\n"
        f"{details_block}\n\n"
        f"{urgency}\n\n"
        f"Thanks,\n{org}"
    )
    return body

