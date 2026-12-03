const state = { userId: 'user-northstar-001', view: 'chat', busy: false };
const $ = s => document.querySelector(s);
const conversation = $('#conversation');
const welcomeHtml = conversation.innerHTML;

// Demo prompts that make sense for the account you are acting as.
const SUGGESTIONS = {
  'user-northstar-001': [
    ['Cancellation decision', 'Can Northstar cancel ORD-1001 without a cancellation fee?'],
    ['Ticket urgency', 'Is TKT-501 urgent?'],
    ['Known issue', 'The SwiftShip driver picked up my order 10 minutes ago but it still says BOOKED.'],
    ['Authorization check', 'Show me ORD-2001.'],
  ],
  'user-lumenworks-001': [
    ['Service credit', 'Does LumenWorks qualify for a service credit for ORD-2002?'],
    ['Cancellation fee', 'Can LumenWorks cancel ORD-2001?'],
    ['Bulk upload', 'Is a 4,200 row CSV supported for LumenWorks?'],
    ['Ticket urgency', 'Is TKT-502 urgent?'],
  ],
  'user-beacon-001': [
    ['Cancellation decision', 'Can Beacon cancel ORD-3001?'],
    ['Bulk upload', 'Can I bulk upload a 1,000 row CSV?'],
    ['Ticket urgency', 'Is TKT-503 urgent?'],
    ['My orders', 'Show me my orders'],
  ],
  'user-support-001': [
    ['Security ticket', 'Is TKT-505 urgent?'],
    ['Outage ticket', 'Is TKT-501 urgent?'],
    ['Escalate', 'Escalate TKT-505.'],
    ['All tickets', 'Show me all tickets'],
  ],
};

function renderSuggestions() {
  const box = $('#suggestions');
  if (!box) return;
  box.replaceChildren(...(SUGGESTIONS[state.userId] || []).map(([label, prompt]) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.dataset.suggestion = prompt;
    b.addEventListener('click', () => send(prompt));
    return b;
  }));
}

function resetConversation() {
  // Another account's answers must not stay on screen after switching context.
  conversation.innerHTML = welcomeHtml;
  renderSuggestions();
}

// Every value interpolated into innerHTML goes through esc(): ticket subjects come from customers,
// excerpts come from PDFs, and summaries come from tool output. None of it is trusted markup.
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function postJson(url, body) {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let data = {};
  try { data = await res.json(); } catch { /* non-JSON error body */ }
  return { ok: res.ok, status: res.status, data };
}

function errorText(result) {
  const detail = result.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0];
    if (first?.type === 'string_too_long') return 'Your message is too long. Please keep it under 4,000 characters.';
    if (first?.type === 'string_too_short') return 'Please type a message first.';
    if (first?.msg) return first.msg;
  }
  if (result.status === 401) return 'Your session is not recognised. Pick a user context and try again.';
  if (result.status >= 500) return 'The support service hit an internal error. Please try again.';
  return `Request failed (HTTP ${result.status}).`;
}

async function loadUsers() {
  const users = await fetch('/api/auth/users').then(r => r.json());
  const select = $('#user-select');
  select.replaceChildren(...users.map(u => {
    const o = document.createElement('option');
    o.value = u.user_id;
    o.textContent = u.role === 'support' ? 'Support analyst' : u.display_name;
    return o;
  }));
  select.value = state.userId;
  updateContext(users);
}

function updateContext(users) {
  const u = users.find(x => x.user_id === state.userId);
  if (!u) return;
  $('#context-caption').textContent = u.role === 'support' ? 'Internal access · all accounts' : `${u.account_id} · customer-scoped`;
}

function addMessage(text, role) {
  const row = document.createElement('div');
  row.className = `message-row ${role}`;
  row.innerHTML = `<div><div class="bubble"></div><div class="meta">${role === 'user' ? 'You' : 'ParcelPilot agent'}</div></div>`;
  row.querySelector('.bubble').textContent = text;
  conversation.appendChild(row);
  conversation.scrollTop = conversation.scrollHeight;
  return row;
}

function renderEvidence(row, data) {
  const evidence = document.createElement('div');
  evidence.className = 'evidence';
  const trace = data.tool_trace?.length
    ? `<div class="trace"><h4>Tool trace</h4>${data.tool_trace.map(t => `<div class="trace-item"><span>${esc(t.tool)}</span><span>${esc(t.status)} · ${esc(t.duration_ms)} ms</span></div>`).join('')}</div>`
    : '';
  const sources = data.sources?.length
    ? `<div class="sources"><h4>Sources · authority-ranked</h4>${data.sources.map(s => `<div class="source-card"><strong>${esc(s.filename)}</strong><small>${esc(s.status)} · ${esc(s.applicability)} · authority ${esc(s.authority_level)}<br>${esc((s.excerpt || '').slice(0, 240))}…</small></div>`).join('')}</div>`
    : '';
  const p = data.pending_action;
  const action = p
    ? `<div class="action-card"><strong>Confirmation required · ${esc(p.type)}</strong><p>${esc(p.summary)}<br>No state change has executed.</p><button class="confirm" data-action="${esc(p.id)}">Confirm and execute</button><button class="cancel" data-cancel="${esc(p.id)}">Cancel</button></div>`
    : '';
  evidence.innerHTML = `<span class="confidence">${esc(data.confidence)} confidence</span>${trace}${sources}${action}`;
  row.querySelector('div>div').appendChild(evidence);
}

function setBusy(busy) {
  state.busy = busy;
  const button = $('button.send');
  button.disabled = busy;
  button.setAttribute('aria-busy', String(busy));
  document.querySelectorAll('#suggestions button').forEach(b => { b.disabled = busy; });
}

async function send(message) {
  if (state.busy || !message.trim()) return;
  setBusy(true);
  addMessage(message, 'user');
  $('#message').value = '';
  const row = addMessage('Working through the source pack…', 'assistant');
  const userAtSend = state.userId;
  try {
    const result = await postJson('/api/chat', { message, user_id: state.userId });
    if (!result.ok) {
      row.querySelector('.bubble').textContent = `The support service returned an error: ${errorText(result)}`;
      return;
    }
    if (userAtSend !== state.userId || !row.isConnected) return; // context changed mid-request
    row.querySelector('.bubble').textContent = result.data.answer;
    renderEvidence(row, result.data);
  } catch (e) {
    row.querySelector('.bubble').textContent = 'I could not reach the support service. Check that the backend is running.';
  } finally {
    setBusy(false);
  }
}

$('#chat-form').addEventListener('submit', e => { e.preventDefault(); send($('#message').value); });
$('#message').addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send($('#message').value);
  }
});
$('#user-select').addEventListener('change', e => {
  state.userId = e.target.value;
  setBusy(false);
  renderSuggestions();
loadUsers();
  resetConversation();
  if (state.view === 'dashboard') loadDashboard();
});
document.querySelectorAll('.nav-item').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.nav-item').forEach(x => { x.classList.remove('active'); x.removeAttribute('aria-current'); });
  b.classList.add('active');
  b.setAttribute('aria-current', 'page');
  state.view = b.dataset.view;
  $('#chat-view').classList.toggle('hidden', state.view !== 'chat');
  $('#dashboard-view').classList.toggle('hidden', state.view !== 'dashboard');
  $('#view-eyebrow').textContent = state.view === 'chat' ? 'CUSTOMER SUPPORT' : 'INTERNAL OPERATIONS';
  $('#view-title').textContent = state.view === 'chat' ? 'How can we help?' : 'What needs attention now?';
  if (state.view === 'dashboard') loadDashboard();
}));

conversation.addEventListener('click', async e => {
  const button = e.target;
  if (!button.dataset.action && !button.dataset.cancel) return;
  const card = button.parentElement;
  card.querySelectorAll('button').forEach(b => { b.disabled = true; });
  try {
    if (button.dataset.action) {
      const result = await postJson(`/api/actions/${encodeURIComponent(button.dataset.action)}/confirm`, { user_id: state.userId, confirmation: 'yes' });
      card.innerHTML = result.ok && result.data.status === 'EXECUTED'
        ? `<strong>Escalation executed</strong><p>${esc(result.data.result?.escalation_id)}</p>`
        : `<strong>Escalation not executed</strong><p>${esc(errorText(result))}</p>`;
    } else {
      const result = await postJson(`/api/actions/${encodeURIComponent(button.dataset.cancel)}/cancel`, { user_id: state.userId });
      card.innerHTML = result.ok
        ? '<strong>Action cancelled</strong>'
        : `<strong>Action not cancelled</strong><p>${esc(errorText(result))}</p>`;
    }
  } catch {
    card.innerHTML = '<strong>Action status unknown</strong><p>Could not reach the support service. Nothing was changed from this screen.</p>';
  }
});

async function loadDashboard() {
  const root = $('#dashboard-content');
  root.innerHTML = '<p class="muted">Loading dashboard…</p>';
  let res;
  try {
    res = await fetch(`/api/internal/dashboard?user_id=${encodeURIComponent(state.userId)}`);
  } catch {
    root.innerHTML = '<div class="dash-panel">Could not reach the support service.</div>';
    return;
  }
  if (res.status === 403 || res.status === 401) {
    root.innerHTML = '<div class="dash-panel">Switch to the internal support analyst context to view this dashboard.</div>';
    return;
  }
  if (!res.ok) {
    root.innerHTML = `<div class="dash-panel">The dashboard failed to load (HTTP ${res.status}).</div>`;
    return;
  }
  const d = await res.json();
  root.innerHTML = `<div class="dashboard-grid">
      <div class="metric alert"><span>P1 alerts</span><strong>${esc(d.kpis.p1_count)}</strong></div>
      <div class="metric"><span>SLA risks</span><strong>${esc(d.kpis.sla_risks)}</strong></div>
      <div class="metric"><span>SLA breaches</span><strong>${esc(d.kpis.sla_breaches)}</strong></div>
      <div class="metric"><span>Open tickets</span><strong>${esc(d.kpis.open_tickets)}</strong></div>
    </div>
    <div class="dash-panel"><h3>Issue clusters</h3><div class="cluster-list">${d.issue_clusters.map(c => `<div class="cluster"><strong>${esc(c.count)}</strong>${esc(c.cluster.replaceAll('_', ' '))}</div>`).join('')}</div></div>
    <div class="dash-panel"><h3>Priority queue <span class="muted">Snapshot ${esc(d.snapshot_time)}</span></h3>
      <div class="table-scroll"><table class="ticket-table"><thead><tr><th>Ticket</th><th>Account</th><th>Issue</th><th>Severity</th><th>SLA</th></tr></thead>
      <tbody>${d.tickets.map(t => `<tr class="${t.sla.closed ? 'closed' : ''}"><td><strong>${esc(t.ticket_id)}</strong></td><td>${esc(t.account_name)}</td><td>${esc(t.subject)}</td><td><span class="pill ${esc(String(t.severity).toLowerCase())}">${esc(t.severity)}</span></td><td>${t.sla.closed ? '<span class="muted-cell">Closed</span>' : t.sla.breached ? '<strong class="breach">Breached</strong>' : t.sla.risk ? 'At risk' : 'On track'}</td></tr>`).join('')}</tbody></table></div>
    </div>`;
}

renderSuggestions();
loadUsers();
