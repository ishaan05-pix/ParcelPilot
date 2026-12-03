# Frontend test report (Dec 2026)

A Playwright script drove the real UI in Google Chrome against the running FastAPI app, using the real workbook and PDFs.
Mistral and Qdrant were replaced with the test-suite stand-ins: a pass-through answer editor and lexical search over the ingested PDF chunks.
Calculations, authorization, actions and every UI path ran unmodified.

## Failures found on the first run and how they were fixed

| # | Where | Failure | Fix |
|---|---|---|---|
| 1 | Chat suggestions | The "Service credit" demo button asked about LumenWorks' ORD-2002 while the default user is Northstar, so it returned an authorization denial | Suggestions are now chosen for the selected user |
| 2 | User switcher | The previous account's answers stayed on screen after switching user | The conversation resets on user switch, and responses that arrive late are dropped |
| 3 | Composer | Enter inserted a newline; only the Send button submitted | Enter sends; Shift+Enter adds a newline |
| 4 | Composer | Messages over 4,000 characters showed a raw "HTTP 422" | `maxlength=4000`, and validation errors are shown in plain language |
| 5 | Composer | Send could be clicked again while a request was running | Send and the suggestion buttons are disabled while a request runs |
| 6 | Chat | "Cancel the escalation for TKT-501" created a new escalation | It now withdraws the user's unconfirmed proposal; executed escalations are reported as not undoable from chat |
| 7 | Chat | A Northstar service-credit question showed "Delay was -0.5 hours" | When the pickup window has not ended, the answer says so |
| 8 | Chat | SLA units rendered as `4 business_hours` | Units are formatted as words (`4 business hours`, `1 hour`) |
| 9 | Dashboard | Closed historical tickets (TKT-450, TKT-451) counted as SLA breaches (4 instead of 2) and as active clusters | Closed tickets are labelled Closed, sorted last, and excluded from KPIs and clusters |
| 10 | Mobile (375px) | The user switcher and the dashboard link were hidden, so the dashboard could not be reached | The sidebar becomes a top bar with the switcher and both views visible |
| 11 | Mobile (375px) | The page scrolled sideways, and the severity column was hidden on the dashboard | Long text wraps; the Account column is dropped instead, so severity and SLA stay visible |
| 12 | Accessibility | The message box had no label, the conversation wasn't announced, and the active view wasn't exposed | Added `aria-label`, `aria-live`, and `aria-current` |

## Final run

50/50 browser scenarios passed. The scenarios covered:

- Every demo prompt for each user, and authorization denials
- Escalation confirm, cancel, double-click, and withdraw
- Input edge cases, including HTML in user messages
- User switching
- The dashboard for customer and support users
- Mobile layout
- Accessibility attributes
- Backend unavailable

No JavaScript console errors were recorded.
