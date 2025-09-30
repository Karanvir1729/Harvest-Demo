Google Apps Script (GAS) Web App for Emailing Team Requests

Overview
- This GAS web app receives selected invoices, composes harsh/soft request emails using a simple template (no LLM), and sends them via Gmail.
- The Streamlit app posts the optimization result (including prebuilt bodies) to this endpoint for automated delivery.

Setup Steps
1) Create a new Google Apps Script project
   - Go to https://script.new while logged into the Google account that will send emails.
   - Replace the default Code.gs with the contents of `gas/Code.gs` from this repo.

2) No keys required
   - This script does not call any LLM. Messages use a clear built-in template or a prebuilt body sent from the Streamlit app.

3) Deploy as a Web App
   - Click: Deploy → New deployment → Select type: Web app
   - Description: "Harsh/Soft Requests Sender"
   - Execute as: Me
   - Who has access: Anyone with the link (or your preferred access)
   - Click Deploy and copy the Web app URL.

4) Configure the Streamlit app
   - Run the Streamlit app and provide the copied Web App URL in the "Email Automation (GAS)" section.
   - Click "Send Harsh/Soft requests via GAS" to trigger sending.

Request Payload (POST JSON)
- The Streamlit app sends JSON like:
```
{
  "org": "Your Org Name",
  "entries": [
    {
      "team_name": "alpha",
      "recipient": "alpha@gmail.com",
      "items": [
        {"invoice_id": "INV-1", "action": "harsh", "money": 1000, "response_days": 3, "body": "..."},
        {"invoice_id": "INV-2", "action": "soft",  "money": 800,  "response_days": 7, "body": "..."}
      ]
    }
  ]
}
```

Behavior
- For each item, the script uses the provided `body` if present; otherwise it composes one from a simple template (tone depends on `action`) and sends an individual email per invoice to `<team_name>@gmail.com`.
- Returns JSON with per-invoice status.

Notes
- Be mindful of Gmail sending limits on your account.
- If you prefer batching one email per team, adjust `sendPerInvoice` to `false` in the script.
