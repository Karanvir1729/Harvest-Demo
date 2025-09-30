/**
 * GAS Web App to send harsh/soft request emails using a simple template (no LLM).
 *
 * POST JSON shape:
 * {
 *   org: string,
 *   entries: [
 *     {
 *       team_name: string,
 *       recipient: string, // e.g. `${team_name}@gmail.com`
 *       items: [ { invoice_id, action: 'harsh'|'soft', money, response_days, body?: string } ]
 *     }
 *   ]
 * }
 */

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return ContentService.createTextOutput(JSON.stringify({ error: 'No data' }))
        .setMimeType(ContentService.MimeType.JSON);
    }
    const payload = JSON.parse(e.postData.contents);
    const org = payload.org || 'Operations Team';
    const entries = Array.isArray(payload.entries) ? payload.entries : [];
    const results = [];

    const sendPerInvoice = true; // set false to batch by team
    for (const entry of entries) {
      const teamName = String(entry.team_name || '').trim();
      if (!teamName) continue;
      const recipient = String(entry.recipient || `${teamName}@gmail.com`);
      const items = Array.isArray(entry.items) ? entry.items : [];

      if (sendPerInvoice) {
        for (const it of items) {
          const tone = String(it.action || 'soft');
          const invoiceId = String(it.invoice_id || '');
          const money = it.money;
          const responseDays = it.response_days;
          const subject = buildSubject(org, teamName, tone, invoiceId);
          const body = providedOrTemplate(it.body, tone, teamName, invoiceId, org, money, responseDays, false);
          const r = safeSendEmail(recipient, subject, body);
          results.push({ team_name: teamName, invoice_id: invoiceId, action: tone, status: r });
        }
      } else {
        // Batch into a single email per team
        const subject = `[${org}] Requests for team ${teamName}`;
        const lines = [`Hello ${teamName} team,`, '', 'Please find the requests below:'];
        for (const it of items) {
          const tone = String(it.action || 'soft');
          const invoiceId = String(it.invoice_id || '');
          const snippet = providedOrTemplate(it.body, tone, teamName, invoiceId, org, it.money, it.response_days, true);
          lines.push('', `- ${tone.toUpperCase()} for invoice ${invoiceId}:`, snippet);
        }
        const body = lines.join('\n');
        const r = safeSendEmail(recipient, subject, body);
        results.push({ team_name: teamName, batched: true, count: items.length, status: r });
      }
    }

    return ContentService
      .createTextOutput(JSON.stringify({ ok: true, results }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

function buildSubject(org, teamName, tone, invoiceId) {
  const T = tone && tone.toLowerCase() === 'harsh' ? 'Harsh' : 'Soft';
  const inv = invoiceId ? ` invoice ${invoiceId}` : ' invoice';
  return `[${org}] ${T} request for ${teamName}:${inv}`;
}

function safeSendEmail(recipient, subject, body) {
  try {
    GmailApp.sendEmail(recipient, subject, body);
    return 'sent';
  } catch (e) {
    return `send_error: ${e}`;
  }
}

function providedOrTemplate(providedBody, tone, teamName, invoiceId, org, money, responseDays, compact) {
  if (providedBody && String(providedBody).trim()) return String(providedBody);
  return templateEmailBody(tone, teamName, invoiceId, org, money, responseDays, compact);
}

function templateEmailBody(tone, teamName, invoiceId, org, money, responseDays, compact) {
  const isHarsh = tone && tone.toLowerCase() === 'harsh';
  const header = compact ? '' : `Hello ${teamName} team,\n\n`;
  const urgency = isHarsh
    ? 'This requires immediate attention. Please prioritize this item.'
    : 'We appreciate your timely assistance on this item.';
  const amountLine = money != null ? `Amount: ${money}. ` : '';
  const respLine = responseDays != null ? `Target response: ${responseDays} day(s). ` : '';
  const footer = compact ? '' : `\n\nThanks,\n${org}`;
  return `${header}Request regarding invoice ${invoiceId}. ${amountLine}${respLine}${urgency}${footer}`;
}
