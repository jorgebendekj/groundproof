/* GroundProof console: pilot-driving views (pre-audit, pipeline, admin, account).
   Loaded after the main script; uses helpers exposed on window.GP. Everything user-supplied goes through esc(). */
(() => {
const GP = window.GP, { api, act, download, toast, esc, loading, empty } = GP;
const $ = s => document.querySelector(s);
const staff = () => ['admin', 'analyst'].includes(GP.me().role);
const isAdmin = () => GP.me().role === 'admin';
const eur = n => '€' + Number(n || 0).toLocaleString('en', { maximumFractionDigits: 0 });
const when = s => s ? s.slice(0, 16).replace('T', ' ') : '–';
const VCHIP = { pass: 'compliant', review: 'at_risk', fail: 'cleared_after_2020' };
const SCHIP = { delivered: 'compliant', ready_for_review: 'at_risk', processing: 'undetermined', received: 'undetermined' };
const vchip = v => `<span class="chip ${VCHIP[v] || 'plain'}">${esc(v)}</span>`;
const sla = pa => {
  if (pa.status === 'delivered' || !pa.due_at) return '';
  const h = (new Date(pa.due_at + 'Z') - Date.now()) / 36e5;
  return h < 0 ? `<span class="chip cleared_after_2020">overdue ${Math.round(-h)}h</span>` : `<span class="chip ${h < 12 ? 'at_risk' : 'plain'}">due in ${Math.round(h)}h</span>`;
};
const copy = async (text, msg) => { try { await navigator.clipboard.writeText(text); toast(msg || 'Copied'); } catch { toast('Copy failed: select the text manually', true); } };

/* ---------------- Pre-audit ---------------- */
async function preaudit(p, openId) {
  if (openId) return preauditDetail(p, openId);
  loading(p);
  let list = [], orgs = [], usage = null;
  try {
    list = await api('/preaudits');
    if (staff()) orgs = await api('/admin/organizations');
    usage = await api('/usage').catch(() => null);
  } catch (e) { p.innerHTML = empty('Not available', esc(e.message)); return; }
  const pending = list.filter(x => x.status !== 'delivered').length;
  p.innerHTML = `<div class="stack"><div class="row between"><h2>Pre-audits</h2><button class="btn primary sm" id="new">+ New pre-audit</button></div>
   <p class="muted small">${staff() ? 'Upload a batch of supplier plots (10 to 20 for the free sample). We check geometry, duplicates and overlaps, DDS metadata and the 31 Dec 2020 cut-off, then list the exceptions.' : 'Upload your supplier plots to find problems before you file the Due Diligence Statement.'}</p>
   ${staff() && pending ? `<div class="card small">${pending} batch${pending > 1 ? 'es' : ''} waiting for review or delivery.</div>` : ''}
   <div id="nf"></div>
   ${list.map(x => `<button class="item" data-id="${x.id}"><div class="row between"><b>${esc(x.name)}</b><span class="chip ${SCHIP[x.status] || 'plain'}">${esc(x.status.replace(/_/g, ' '))}</span></div>
     <div class="small muted">${x.summary.plots != null ? `${x.summary.plots} plots · ${x.summary.pass} pass · ${x.summary.review} review · ${x.summary.fail} fail` : 'processing…'} · ${esc(when(x.created_at))} ${sla(x)} ${x.contact?.email ? '· inbound' : ''}</div></button>`).join('') || empty('No pre-audits yet', 'Use “New pre-audit” to run the first one.')}
   ${usage ? `<div class="card stack"><h3>Usage${staff() ? ' (your own organization)' : ''}</h3><div class="row small"><span>${usage.plots} plots</span><span>${usage.preaudits} pre-audits</span><span>${usage.field_captures} field captures</span><span>${usage.disputed_cases_decided} disputed cases</span></div></div>` : ''}</div>`;
  p.querySelectorAll('[data-id]').forEach(b => b.onclick = () => preaudit(p, +b.dataset.id));
  $('#new').onclick = () => {
    $('#nf').innerHTML = `<form class="card stack" id="pf"><div><label for="pff">Plots file (GeoJSON, zipped shapefile or CSV)</label><input id="pff" type="file" accept=".geojson,.json,.zip,.csv" required></div>
      <div><label for="pfn">Batch name</label><input id="pfn" placeholder="e.g. Sample 20 plots, Mill A"></div>
      ${staff() ? `<div><label for="pfo">Client organization</label><select id="pfo">${orgs.map(o => `<option value="${o.id}">${esc(o.name)}</option>`).join('')}</select></div>` : ''}
      <div class="row"><div class="grow"><label for="pfc">Commodity</label><select id="pfc"><option>soy</option><option>coffee</option><option>cocoa</option><option>beef</option><option>timber</option></select></div>
      <div class="grow"><label for="pfr">Country</label><select id="pfr"><option>BR</option><option>PY</option><option>BO</option><option>CO</option><option>PE</option><option>AR</option><option>EC</option><option>ID</option><option>GH</option><option>CI</option></select></div>
      <div class="grow"><label for="pfl">Report language</label><select id="pfl"><option value="en">English</option><option value="pl">Polski</option><option value="de">Deutsch</option><option value="es">Español</option></select></div></div>
      <label class="row" style="font-weight:500"><input type="checkbox" id="pfa" checked style="width:auto;min-height:0"> Anonymise (hide supplier names and IDs in the report)</label>
      ${staff() ? '<label class="row" style="font-weight:500"><input type="checkbox" id="pfd" style="width:auto;min-height:0"> Deliver to the client immediately (skip my review)</label>' : ''}
      <button class="btn primary lg" id="pfb">Run pre-audit</button></form>`;
    $('#pf').onsubmit = e => { e.preventDefault(); act($('#pfb'), async () => {
      const fd = new FormData(); fd.append('file', $('#pff').files[0]); fd.append('name', $('#pfn').value);
      fd.append('commodity', $('#pfc').value); fd.append('country', $('#pfr').value); fd.append('language', $('#pfl').value);
      fd.append('anonymize', $('#pfa').checked);
      if (staff()) { fd.append('organization_id', $('#pfo').value); fd.append('auto_deliver', $('#pfd').checked); }
      const r = await api('/preaudits', { method: 'POST', body: fd });
      await new Promise(res => setTimeout(res, 800));
      preaudit(p, r.id);
    }, 'Pre-audit started'); };
  };
}

async function preauditDetail(p, id) {
  loading(p);
  let d, lang = null;
  const load = async () => { d = await api(`/preaudits/${id}` + (lang ? `?lang=${lang}` : '')); };
  try { await load(); } catch (e) { p.innerHTML = empty('Could not load', esc(e.message)); return; }
  const draw = () => {
    const s = d.summary || {}, b = d.batch, exc = d.plots.filter(x => x.verdict !== 'pass');
    const proc = b.status === 'processing';
    p.innerHTML = `<div class="stack"><button class="btn sm" id="bk">← All pre-audits</button>
     <div class="row between"><h2>${esc(b.name)}</h2><span class="chip ${SCHIP[b.status] || 'plain'}">${esc(b.status.replace(/_/g, ' '))}</span></div>
     <div class="small muted">${esc(when(b.created_at))} · ${b.anonymized ? 'anonymised' : 'identifiers shown'} ${d.contact?.email ? '· inbound from ' + esc(d.contact.company || '') + ' (' + esc(d.contact.email) + ')' : ''}</div>
     ${proc ? '<div class="card"><span class="spinner"></span> Processing… <button class="btn sm" id="rf">Refresh</button></div>' : `
     <div class="row"><span class="chip compliant">${s.pass} pass</span><span class="chip at_risk">${s.review} review</span><span class="chip cleared_after_2020">${s.fail} fail</span><span class="chip plain">${s.dds_ready_pct}% DDS-ready</span></div>
     <div class="row small"><span><b>${s.escalate_field}</b> need field verification</span><span><b>${s.escalate_sar}</b> need radar re-analysis</span></div>
     <div class="row"><select id="lg" aria-label="Report language" style="width:auto"><option value="">Language: ${esc(d.language)}</option><option value="en">English</option><option value="pl">Polski</option><option value="de">Deutsch</option><option value="es">Español</option></select>
      <button class="btn sm primary" id="pdf">Report (PDF)</button><button class="btn sm" id="geo">DDS GeoJSON</button>
      ${staff() && b.status !== 'delivered' ? '<button class="btn sm primary" id="dl">Deliver to client</button>' : ''}${staff() && d.share_token ? '<button class="btn sm" id="sh">Copy client link</button>' : ''}${staff() ? '<button class="btn sm" id="rp">Re-run</button>' : ''}</div>
     <div><label for="dds">DDS reference number (TRACES NT), once the operator has it</label><div class="row" style="flex-wrap:nowrap"><input id="dds" value="${esc(b.dds_reference || '')}" placeholder="e.g. 26PL..."><button class="btn sm" id="ds">Save</button></div></div>
     ${staff() && s.plots ? '<button class="btn" id="qt">Price a pilot from this result</button><div id="qbox"></div>' : ''}
     <h3>Exceptions (${exc.length})</h3>
     ${exc.map(x => `<div class="card stack"><div class="row between"><b>${esc(x.ref)}</b><span>${vchip(x.verdict)} ${x.escalation !== 'none' ? `<span class="chip plain">${esc(x.escalation)}</span>` : ''}</span></div>
        <ul class="why small">${x.findings.map(f => `<li>${esc(f.text)}</li>`).join('')}</ul></div>`).join('') || '<div class="card small">No exceptions: every plot passed.</div>'}
     <div class="disclaimer">${esc(d.disclaimer)}</div>`}</div>`;
    $('#bk').onclick = () => preaudit(p);
    $('#rf') && ($('#rf').onclick = () => preauditDetail(p, id));
    $('#lg') && ($('#lg').onchange = async e => { lang = e.target.value || null; await load(); draw(); });
    const L = () => lang || d.language;
    $('#pdf') && ($('#pdf').onclick = e => download(`/preaudits/${id}/report.pdf?lang=${L()}`, `preaudit-${id}-${L()}.pdf`, e.currentTarget));
    $('#geo') && ($('#geo').onclick = e => download(`/preaudits/${id}/dds.geojson`, `dds-geolocation-${id}.geojson`, e.currentTarget));
    $('#dl') && ($('#dl').onclick = e => act(e.currentTarget, async () => { await api(`/preaudits/${id}/deliver`, { method: 'POST' }); await load(); draw(); }, 'Delivered. The client can now open the report.'));
    $('#rp') && ($('#rp').onclick = e => act(e.currentTarget, async () => { await api(`/preaudits/${id}/reprocess`, { method: 'POST' }); await load(); draw(); }, 'Re-run complete'));
    $('#sh') && ($('#sh').onclick = async () => copy(location.origin + `/request/status.html?t=${d.share_token}`, 'Client link copied'));
    $('#ds') && ($('#ds').onclick = e => act(e.currentTarget, async () => { await api(`/preaudits/${id}`, { method: 'PATCH', json: { dds_reference: $('#dds').value } }); await load(); }, 'Saved'));
    $('#qt') && ($('#qt').onclick = () => quoteBox($('#qbox'), s.plots < 50 ? 50 : s.plots, Math.round(s.escalate_field * (s.plots < 50 ? 50 / s.plots : 1)), Math.round(s.escalate_sar * (s.plots < 50 ? 50 / s.plots : 1)), d.contact?.company));
  };
  draw();
}

async function quoteBox(host, plots, field, sar, company) {
  const draw = async () => {
    const q = await api('/pricing/quote', { method: 'POST', json: { plots: +$('#qp').value, field_plots: +$('#qf').value, sar_cases: +$('#qs').value } });
    $('#qres').innerHTML = `<table class="small" style="width:100%">${q.lines.map(l => `<tr><td>${esc(l.label)}</td><td style="text-align:right">${eur(l.total_eur)}</td></tr>`).join('')}
      <tr><td><b>Total (excl. VAT)</b></td><td style="text-align:right"><b>${eur(q.total_eur)}</b></td></tr><tr><td>Deposit ${q.deposit_pct}%</td><td style="text-align:right">${eur(q.deposit_eur)}</td></tr></table>
      <div class="small muted">${esc(q.assumptions.join(' '))}</div>`;
  };
  host.innerHTML = `<div class="card stack"><h3>Pilot quote${company ? ' · ' + esc(company) : ''}</h3><div class="row">
    <div class="grow"><label for="qp">Plots</label><input id="qp" type="number" min="1" value="${plots}"></div><div class="grow"><label for="qf">Field plots</label><input id="qf" type="number" min="0" value="${field}"></div>
    <div class="grow"><label for="qs">SAR cases</label><input id="qs" type="number" min="0" value="${sar}"></div></div><div id="qres"></div></div>`;
  ['#qp', '#qf', '#qs'].forEach(s => $(s).oninput = () => draw().catch(e => toast(e.message, true)));
  draw().catch(e => toast(e.message, true));
}

/* ---------------- Pipeline ---------------- */
const STATUSES = ['new', 'contacted', 'replied', 'call_booked', 'preaudit_running', 'preaudit_delivered', 'pilot_proposed', 'pilot_won', 'lost', 'parked'];
const nice = s => s.replace(/_/g, ' ');
let pfilter = { status: '', tier: '', q: '' };
async function pipeline(p, openId) {
  if (openId) return prospectDetail(p, openId);
  loading(p);
  let f, list, pilots;
  try {
    const qs = new URLSearchParams(Object.entries(pfilter).filter(([, v]) => v)).toString();
    [f, list, pilots] = await Promise.all([api('/prospects/funnel'), api('/prospects' + (qs ? '?' + qs : '')), api('/pilots')]);
  } catch (e) { p.innerHTML = empty('Not available', esc(e.message)); return; }
  p.innerHTML = `<div class="stack"><div class="row between"><h2>Pipeline</h2><div class="row"><button class="btn sm" id="tp">Email templates</button>${isAdmin() ? '<button class="btn sm" id="sd2" title="Adds the research-pack companies that are not in your pipeline yet">Load targets</button>' : ''}<button class="btn sm" id="qc">Quote</button><button class="btn sm primary" id="ad">+ Add</button></div></div>
   <div class="row small"><span><b>${f.preaudits.delivered}</b>/${f.preaudits.total} pre-audits delivered</span><span><b>${f.pilots.total}</b> pilots · ${eur(f.pilots.booked_eur)} booked</span>${f.preaudits.overdue_sla.length ? `<span class="chip cleared_after_2020">${f.preaudits.overdue_sla.length} past 48 h SLA</span>` : ''}</div>
   <div class="row">${STATUSES.map(s => `<button class="chip btnlike ${pfilter.status === s ? '' : 'plain'}" data-st="${s}" style="${pfilter.status === s ? 'background:var(--brand);color:var(--on-brand)' : ''}">${nice(s)} ${f.counts[s] || 0}</button>`).join('')}</div>
   <div class="row" style="flex-wrap:nowrap"><input id="sq" placeholder="Search company or segment" value="${esc(pfilter.q)}"><select id="tr" style="width:auto"><option value="">All tiers</option><option value="1" ${pfilter.tier === '1' ? 'selected' : ''}>Tier 1 operators</option><option value="2" ${pfilter.tier === '2' ? 'selected' : ''}>Tier 2 origin</option><option value="3" ${pfilter.tier === '3' ? 'selected' : ''}>Tier 3 channel</option></select></div>
   <div id="addf"></div><div id="qbox"></div>
   ${f.total === 0 && isAdmin() ? '<div class="card stack"><b>Your pipeline is empty</b><span class="small muted">Load the 55 target companies from the market research (company level only, no personal contacts).</span><button class="btn primary" id="sd">Load research targets</button></div>' : ''}
   ${list.map(x => `<button class="item" data-id="${x.id}"><div class="row between"><b>${esc(x.company)}</b><span class="chip plain">${nice(x.status)}</span></div>
      <div class="small muted">T${esc(x.tier)} · ${esc(x.hub || x.country || '')} · ${esc(x.segment || '')}${x.verified ? '' : ' · unverified'}</div>${x.next_step ? `<div class="small">Next: ${esc(x.next_step)}${x.next_step_at ? ' (' + esc(x.next_step_at.slice(0, 10)) + ')' : ''}</div>` : ''}</button>`).join('') || (f.total ? empty('No matches') : '')}
   ${pilots.length ? `<h3>Pilots</h3>${pilots.map(x => `<div class="card stack"><div class="row between"><b>${esc(x.name)}</b><span class="chip plain">${nice(x.status)}</span></div>
      <div class="small muted">${x.plots_committed} plots · ${eur(x.price_eur)} · deposit ${x.deposit_pct}% ${x.deposit_paid_at ? '(paid ' + esc(x.deposit_paid_at.slice(0, 10)) + ')' : '(not paid)'}</div>
      <div class="row"><button class="btn sm" data-pp="${x.id}">Proposal (PDF)</button>${isAdmin() && !x.deposit_paid_at ? `<button class="btn sm ok" data-dp="${x.id}">Mark deposit paid</button>` : ''}${isAdmin() && x.status === 'deposit_paid' ? `<button class="btn sm" data-ps="${x.id}" data-v="running">Start</button>` : ''}${isAdmin() && x.status === 'running' ? `<button class="btn sm" data-ps="${x.id}" data-v="delivered">Mark delivered</button>` : ''}</div></div>`).join('')}` : ''}</div>`;
  p.querySelectorAll('[data-st]').forEach(b => b.onclick = () => { pfilter.status = pfilter.status === b.dataset.st ? '' : b.dataset.st; pipeline(p); });
  { // live search: debounced, keeps focus and caret (a 'change'-on-blur re-render swallowed the next click)
    const sq = $('#sq');
    if (pfilter.refocus) { pfilter.refocus = false; sq.focus(); sq.setSelectionRange(sq.value.length, sq.value.length); }
    let tm; sq.oninput = e => { clearTimeout(tm); tm = setTimeout(() => { pfilter.q = e.target.value; pfilter.refocus = true; pipeline(p); }, 250); };
  }
  $('#tr').onchange = e => { pfilter.tier = e.target.value; pipeline(p); };
  p.querySelectorAll('[data-id]').forEach(b => b.onclick = () => pipeline(p, +b.dataset.id));
  p.querySelectorAll('[data-pp]').forEach(b => b.onclick = () => download(`/pilots/${b.dataset.pp}/proposal.pdf`, `proposal-${b.dataset.pp}.pdf`, b));
  p.querySelectorAll('[data-dp]').forEach(b => b.onclick = () => act(b, async () => { await api(`/pilots/${b.dataset.dp}`, { method: 'PATCH', json: { deposit_paid: true } }); pipeline(p); }, 'Deposit recorded'));
  p.querySelectorAll('[data-ps]').forEach(b => b.onclick = () => act(b, async () => { await api(`/pilots/${b.dataset.ps}`, { method: 'PATCH', json: { status: b.dataset.v } }); pipeline(p); }, 'Updated'));
  for (const id of ['#sd', '#sd2']) $(id) && ($(id).onclick = e => act(e.currentTarget, async () => { const r = await api('/prospects/seed', { method: 'POST' }); toast(r.added ? `${r.added} companies added` : 'All research targets are already loaded'); pipeline(p); }));
  $('#tp').onclick = () => templates(p);
  $('#qc').onclick = () => quoteBox($('#qbox'), 50, 0, 0);
  $('#ad').onclick = () => {
    $('#addf').innerHTML = `<form class="card stack" id="af"><div><label for="ac">Company</label><input id="ac" required minlength="2"></div><div class="row"><div class="grow"><label for="at">Tier</label><select id="at"><option value="1">1 · operator</option><option value="2">2 · origin co-op</option><option value="3">3 · channel</option></select></div><div class="grow"><label for="ak">Country</label><input id="ak" maxlength="2" placeholder="PL"></div></div>
      <div><label for="ap">Target persona</label><input id="ap" placeholder="Head of Sustainability"></div><button class="btn primary" id="abtn">Add to pipeline</button></form>`;
    $('#af').onsubmit = e => { e.preventDefault(); act($('#abtn'), async () => { await api('/prospects', { method: 'POST', json: { company: $('#ac').value, tier: $('#at').value, country: $('#ak').value.toUpperCase() || null, persona: $('#ap').value || null } }); pipeline(p); }, 'Added'); };
  };
  const ex = document.createElement('button'); ex.className = 'btn sm'; ex.textContent = 'Export CSV'; ex.onclick = () => download('/prospects/export.csv', 'prospects.csv', ex);
  $('#qc').parentElement.prepend(ex);
}

async function prospectDetail(p, id) {
  loading(p);
  let x;
  try { x = (await api('/prospects')).find(r => r.id === id); } catch (e) { p.innerHTML = empty('Could not load', esc(e.message)); return; }
  if (!x) { p.innerHTML = empty('Not found'); return; }
  p.innerHTML = `<div class="stack"><button class="btn sm" id="bk">← Pipeline</button><div class="row between"><h2>${esc(x.company)}</h2><span class="chip plain">Tier ${esc(x.tier)}</span></div>
   <div class="small muted">${esc(x.hub || x.country || '')} · ${esc(x.segment || '')} ${x.verified ? '' : '· <b>unverified in source research</b>'}</div>
   ${x.persona ? `<div class="small"><b>Persona:</b> ${esc(x.persona)}</div>` : ''}${x.angle ? `<div class="card small ai"><b>Angle:</b> ${esc(x.angle)}</div>` : ''}
   <div><label for="ps">Status</label><select id="ps">${STATUSES.map(s => `<option value="${s}" ${s === x.status ? 'selected' : ''}>${nice(s)}</option>`).join('')}</select></div>
   <div class="row" style="flex-wrap:nowrap"><div class="grow"><label for="pn">Next step</label><input id="pn" value="${esc(x.next_step || '')}"></div><div><label for="pd">Date</label><input id="pd" type="date" value="${esc((x.next_step_at || '').slice(0, 10))}"></div></div>
   <div><label for="pc">Contacts (name, role, email: typed in by you, never scraped)</label><textarea id="pc" rows="2" style="width:100%;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--text);padding:8px;font:14px var(--font)" placeholder="Name | Role | email">${esc((x.contacts || []).map(c => [c.name, c.role, c.email].filter(Boolean).join(' | ')).join('\n'))}</textarea></div>
   <div class="row"><button class="btn primary" id="sv">Save</button><button class="btn sm" id="tm">Templates</button>
    ${isAdmin() ? '<button class="btn sm" id="ws">Create client workspace</button>' : ''}${x.organization_id ? '<button class="btn sm" id="np">Pre-audit for this client</button><button class="btn sm" id="pl">Create pilot</button>' : ''}</div><div id="pout"></div>
   <div><label for="nt">Add note to the log</label><div class="row" style="flex-wrap:nowrap"><input id="nt" placeholder="e.g. Emailed template A, asked for call"><button class="btn sm" id="na">Log</button></div></div>
   <h3>Activity</h3>${(x.activity || []).slice().reverse().map(a => `<div class="small" style="padding:4px 0;border-bottom:1px solid var(--line)"><span class="muted">${esc(when(a.at))} · ${esc(a.by)}</span><br>${esc(a.text)}</div>`).join('') || '<div class="small muted">Nothing yet.</div>'}</div>`;
  $('#bk').onclick = () => pipeline(p);
  $('#sv').onclick = e => act(e.currentTarget, async () => {
    const contacts = $('#pc').value.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [name, role, email] = l.split('|').map(s => s.trim()); return { name: name || '', role: role || '', email: email || '' }; });
    await api('/prospects/' + id, { method: 'PATCH', json: { status: $('#ps').value, next_step: $('#pn').value, next_step_at: $('#pd').value, contacts } }); prospectDetail(p, id);
  }, 'Saved');
  $('#na').onclick = e => act(e.currentTarget, async () => { if (!$('#nt').value.trim()) return; await api(`/prospects/${id}/activity`, { method: 'POST', json: { text: $('#nt').value } }); prospectDetail(p, id); });
  $('#tm').onclick = () => templates(p, id);
  $('#ws') && ($('#ws').onclick = () => {
    $('#pout').innerHTML = `<div class="card stack"><div><label for="we">First client login (optional email)</label><input id="we" type="email" placeholder="name@client.com"></div><button class="btn primary" id="wb">Create workspace</button><div id="wr"></div></div>`;
    $('#wb').onclick = e => act(e.currentTarget, async () => {
      const r = await api(`/prospects/${id}/workspace`, { method: 'POST', json: { buyer_email: $('#we').value || null } });
      $('#wr').innerHTML = `<div class="card ai small stack"><b>${esc(r.organization)}</b>${r.temp_password ? `<div>Login: ${esc(r.buyer_email)}<br>Temporary password: <code>${esc(r.temp_password)}</code></div><div class="muted">Shown once. Send it to the client by a different channel than the address.</div><button class="btn sm" id="cp">Copy</button>` : 'Workspace ready.'}</div>`;
      $('#cp') && ($('#cp').onclick = () => copy(`${location.origin}/console/\nUser: ${r.buyer_email}\nTemporary password: ${r.temp_password}`));
      setTimeout(() => prospectDetail(p, id), 8000);
    });
  });
  $('#np') && ($('#np').onclick = () => { GP.setTab('preaudit'); });
  $('#pl') && ($('#pl').onclick = () => {
    $('#pout').innerHTML = '<div id="qb2"></div><button class="btn primary" id="cpl">Create pilot with this quote</button>';
    quoteBox($('#qb2'), 50, 0, 0, x.company);
    $('#cpl').onclick = e => act(e.currentTarget, async () => { const r = await api('/pilots', { method: 'POST', json: { prospect_id: id, plots: +$('#qp').value, field_plots: +$('#qf').value, sar_cases: +$('#qs').value } }); toast('Pilot created: ' + eur(r.price_eur)); pipeline(p); });
  });
}

async function templates(p, prospectId) {
  loading(p);
  let t;
  try { t = await api('/outreach/templates'); } catch (e) { p.innerHTML = empty('Not available', esc(e.message)); return; }
  p.innerHTML = `<div class="stack"><button class="btn sm" id="bk">← Back</button><h2>Outreach kit</h2>
   <div class="card small stack"><b>Rules before you send</b><ul class="why">${t.legal_notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div>
   ${t.templates.map((x, i) => `<div class="card stack"><div class="row between"><b>${esc(x.subject)}</b><span class="chip plain">${esc(x.lang)} · ${esc(x.audience.replace(/_/g, ' '))}</span></div><div class="small" style="white-space:pre-wrap">${esc(x.body)}</div><div class="row"><button class="btn sm" data-c="${i}">Copy body</button><button class="btn sm" data-s="${i}">Copy subject</button></div></div>`).join('')}
   <h3>15-minute call script</h3>${t.call_script.map(s => `<div class="card small"><b>${s.minutes} min · ${esc(s.step)}</b><br>${esc(s.do)}</div>`).join('')}
   <h3>Pricing ladder</h3><ul class="why small">${t.pricing_ladder.map(l => `<li>${esc(l)}</li>`).join('')}</ul></div>`;
  $('#bk').onclick = () => pipeline(p, prospectId);
  p.querySelectorAll('[data-c]').forEach(b => b.onclick = () => copy(t.templates[+b.dataset.c].body));
  p.querySelectorAll('[data-s]').forEach(b => b.onclick = () => copy(t.templates[+b.dataset.s].subject));
}

/* ---------------- Admin ---------------- */
async function admin(p) {
  loading(p);
  let users, orgs;
  try { [users, orgs] = await Promise.all([api('/admin/users'), api('/admin/organizations')]); } catch (e) { p.innerHTML = empty('Not available', esc(e.message)); return; }
  const oname = id => (orgs.find(o => o.id === id) || {}).name || '–';
  p.innerHTML = `<div class="stack"><h2>Users and organizations</h2><div id="res"></div>
   <form class="card stack" id="uf2"><h3>Add a user</h3><div><label for="ue">Email</label><input id="ue" type="email" required></div>
    <div class="row"><div class="grow"><label for="ur2">Role</label><select id="ur2"><option value="buyer">buyer (client)</option><option value="analyst">analyst</option><option value="field_partner">field partner</option><option value="admin">admin</option></select></div>
    <div class="grow"><label for="uo">Organization</label><select id="uo"><option value="">none</option>${orgs.map(o => `<option value="${o.id}">${esc(o.name)}</option>`).join('')}</select></div></div>
    <button class="btn primary" id="ub2">Create user</button></form>
   <form class="card row" id="of" style="flex-wrap:nowrap"><input id="on" placeholder="New organization name" minlength="2" required><button class="btn" id="ob">Add</button></form>
   ${users.map(u => `<div class="card stack"><div class="row between"><b>${esc(u.email)}</b><span class="chip ${u.active ? 'compliant' : 'cleared_after_2020'}">${u.active ? esc(u.role.replace('_', ' ')) : 'disabled'}</span></div>
     <div class="small muted">${esc(oname(u.organization_id))}${u.must_change_password ? ' · must change password' : ''}</div>
     <div class="row"><button class="btn sm" data-rp="${u.id}">Reset password</button><button class="btn sm ${u.active ? 'danger' : 'ok'}" data-ac="${u.id}" data-v="${u.active ? 0 : 1}">${u.active ? 'Disable' : 'Enable'}</button></div></div>`).join('')}</div>`;
  const showTemp = (r, what) => { $('#res').innerHTML = `<div class="card ai small stack"><b>${what}</b><div>${esc(r.email)}<br>Temporary password: <code>${esc(r.temp_password)}</code></div>
    <div class="muted">${r.emailed ? 'Also emailed.' : 'Email is not configured: copy this and send it yourself. It is shown only once.'}</div><button class="btn sm" id="cp">Copy login details</button></div>`;
    $('#cp').onclick = () => copy(`${location.origin}/console/\nUser: ${r.email}\nTemporary password: ${r.temp_password}`); };
  $('#uf2').onsubmit = e => { e.preventDefault(); act($('#ub2'), async () => { const r = await api('/admin/users', { method: 'POST', json: { email: $('#ue').value, role: $('#ur2').value, organization_id: $('#uo').value ? +$('#uo').value : null } }); await admin(p); showTemp(r, 'User created'); }); };
  $('#of').onsubmit = e => { e.preventDefault(); act($('#ob'), async () => { await api('/admin/organizations', { method: 'POST', json: { name: $('#on').value } }); admin(p); }, 'Organization added'); };
  p.querySelectorAll('[data-rp]').forEach(b => b.onclick = () => act(b, async () => { const r = await api(`/admin/users/${b.dataset.rp}/reset-password`, { method: 'POST' }); showTemp(r, 'Password reset'); }));
  p.querySelectorAll('[data-ac]').forEach(b => b.onclick = () => act(b, async () => { await api(`/admin/users/${b.dataset.ac}`, { method: 'PATCH', json: { active: b.dataset.v === '1' } }); admin(p); }, 'Updated'));
}

/* ---------------- Account ---------------- */
function account(p) {
  const must = GP.me().must_change_password;
  p.innerHTML = `<form class="stack" id="cf2"><h2>Change password</h2>${must ? '<div class="card ai small">You are using a temporary password. Choose your own to continue.</div>' : ''}
   <div><label for="cp0">Current password</label><input id="cp0" type="password" autocomplete="current-password" required></div>
   <div><label for="cp1">New password (10+ characters)</label><input id="cp1" type="password" autocomplete="new-password" minlength="10" required></div>
   <button class="btn primary lg" id="cpb">Change password</button></form>`;
  $('#cf2').onsubmit = e => { e.preventDefault(); act($('#cpb'), async () => { await api('/auth/change-password', { method: 'POST', json: { current_password: $('#cp0').value, new_password: $('#cp1').value } }); GP.me().must_change_password = false; GP.setTab('plots'); }, 'Password changed'); };
}

GP.views = { preaudit: p => preaudit(p), pipeline: p => pipeline(p), admin, account };
})();
