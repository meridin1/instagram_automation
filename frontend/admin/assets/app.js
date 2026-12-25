(()=>{
const $=s=>document.querySelector(s), esc=v=>String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])), n=v=>Number(v||0).toLocaleString('en-IN'), mb=v=>(Number(v||0)/1048576).toLocaleString('en-IN',{maximumFractionDigits:2})+' MB', date=v=>v?new Date(v).toLocaleDateString('en-IN',{day:'2-digit',month:'short',year:'numeric'}):'—';
const token=()=>localStorage.getItem('meridin_admin_token');
async function api(path, options = {}) {
  const headers = {'Content-Type': 'application/json', ...(options.headers || {})};
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const response = await fetch(path, {...options, headers});
  let data = {};
  try { data = await response.json(); } catch {}
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map(issue => issue.msg).filter(Boolean).join(' ') : data.detail;
    throw new Error(detail || data.message || `Request failed (${response.status})`);
  }
  return data;
}
function toast(m){const x=document.createElement('div');x.className='toast';x.textContent=m;document.body.appendChild(x);setTimeout(()=>x.remove(),2800)}
function login(err=''){$('#app').innerHTML=`<div class="login"><div class="loginbox"><div class="logo"><img src="/admin/assets/meridin-logo.png" alt="Meridin"></div><div class="eyebrow">MERIDIN / CONTROL CENTER</div><h1>Platform administration</h1><p>Manage client workspaces, shared LLM usage and per-client limits.</p><form id="f"><input id="e" type="email" placeholder="Admin email" required><input id="p" type="password" placeholder="Password" required>${err?`<div class="error">${esc(err)}</div>`:''}<button class="btn primary" style="width:100%;padding:12px">Sign in</button></form></div></div>`;$('#f').onsubmit=async e=>{e.preventDefault();try{const d=await api('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({username:$('#e').value,password:$('#p').value})});localStorage.setItem('meridin_admin_token',d.access_token);await boot()}catch(x){login(x.message)}}}
let tab='overview',clients=[],stats={},usage={month:'',clients:[]},applications=[],query='',lastApplicationIds=null,catalogueOptions=[],catalogueConfig=null;
const compactNavigation = window.matchMedia('(max-width: 900px)');
function setNavigationOpen(open, restoreFocus = true) {
  const side = $('#admin-navigation');
  const menu = $('#admin-menu');
  if (!side || !menu) return;

  const wasOpen = side.classList.contains('navigation-open');
  const visible = open && compactNavigation.matches;
  side.classList.toggle('navigation-open', visible);
  menu.setAttribute('aria-expanded', String(visible));
  $('#admin-scrim').hidden = !visible;
  $('.admin-main').inert = visible;
  if (visible) $('#admin-close').focus();
  else if (wasOpen && restoreFocus && compactNavigation.matches) menu.focus();
}

compactNavigation.addEventListener('change', () => setNavigationOpen(false, false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') setNavigationOpen(false);
});

function shell() {
  $('#app').innerHTML = `<div class="admin-shell">
    <div id="admin-scrim" class="admin-scrim" hidden></div>
    <aside class="side" id="admin-navigation">
      <div class="sidebar-head">
        <img src="/dashboard/assets/meridin-logo.png" width="44" height="44" alt="Meridin"><span class="workspace-name" aria-hidden="true">Meridin</span>
        <button class="btn admin-close" id="admin-close" type="button" aria-label="Close navigation"><span class="navigation-glyph navigation-glyph-close" aria-hidden="true"><i></i><i></i></span></button>
      </div>
      <nav aria-label="Administration"><button data-tab="overview" title="Overview"><span class="nav-icon"><svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></svg></span><span class="nav-label">Overview</span></button><button data-tab="clients" title="Clients"><span class="nav-icon"><svg viewBox="0 0 24 24"><rect x="4" y="3.5" width="16" height="17" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg></span><span class="nav-label">Clients</span></button><button data-tab="applications" title="Applications"><span class="nav-icon"><svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/></svg></span><span class="nav-label">Applications</span><span id="applicationBadge" class="nav-badge">0</span></button><button data-tab="catalogue-options" title="Catalogue options"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5z"/><path d="m4.5 7.5 7.5 4.3 7.5-4.3M12 12v9"/></svg></span><span class="nav-label">Catalogue options</span></button><button data-tab="usage" title="Usage & limits"><span class="nav-icon"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/></svg></span><span class="nav-label">Usage & limits</span></button></nav>
      <div class="side-bottom"><button id="logout" title="Sign out" aria-label="Sign out"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M10 17l5-5-5-5M15 12H3M13 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/></svg></span><span class="nav-label">Sign out</span></button></div>
    </aside>
    <div class="admin-main">
      <header class="top">
        <button type="button" class="btn admin-menu" id="admin-menu" aria-label="Open navigation" aria-expanded="false" aria-controls="admin-navigation"><span class="navigation-glyph" aria-hidden="true"><i></i><i></i><i></i></span></button>
        <strong>Meridin</strong><span class="top-product">Instagram</span>
        <span class="top-context">Administration</span>
      </header>
      <main class="main" id="main"></main>
    </div>
  </div>`;
  $('#admin-menu').onclick = () => setNavigationOpen(true);
  $('#admin-close').onclick = $('#admin-scrim').onclick = () => setNavigationOpen(false);
  $('#logout').onclick = () => {
    localStorage.removeItem('meridin_admin_token');
    location.reload();
  };
  document.querySelectorAll('[data-tab]').forEach(button => {
    button.onclick = () => {
      setNavigationOpen(false);
      openPage(button.dataset.tab);
    };
  });
}

function labelTable(table) {
  if (!table.tHead?.rows.length) return;
  const headers = Array.from(table.tHead.rows[0].cells, cell => cell.textContent.trim());
  for (const body of table.tBodies) {
    for (const row of body.rows) {
      for (const cell of row.cells) {
        if (headers[cell.cellIndex] && cell.colSpan === 1) cell.dataset.label = headers[cell.cellIndex];
      }
    }
  }
}

function render() {
  document.querySelectorAll('[data-tab]').forEach(button => {
    const selected = button.dataset.tab === tab;
    button.classList.toggle('active', selected);
    if (selected) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });

  const main = $('#main');
  const page = pageRequests[tab];
  if (page && (page.loading || page.error)) {
    main.innerHTML = page.loading ? '<div class="card" role="status">Loading…</div>' :
      `<div class="card"><p role="alert">${esc(page.error)}</p><button class="btn" data-admin-retry>Try again</button></div>`;
    const retry = main.querySelector('[data-admin-retry]');
    if (retry) retry.onclick = () => openPage(tab, true);
    return;
  }
  main.innerHTML = tab === 'overview' ? overview() : tab === 'clients' ? clientsPage()
    : tab === 'applications' ? applicationsPage() : tab === 'catalogue-options' ? catalogueOptionsPage() : usagePage();
  main.querySelectorAll('.table').forEach(labelTable);
  const badge = $('#applicationBadge');
  const pending = stats.pending_applications || 0;
  badge.textContent = pending;
  badge.style.display = pending ? 'inline-flex' : 'none';
  bind();
}
function overview() {
  const pending = stats.pending_applications || 0;
  const totalClients = Number(stats.clients) || 0;
  const activeClients = Number(stats.active_clients) || 0;
  const activeShare = totalClients ? Math.min(100, Math.max(0, activeClients / totalClients * 100)) : 0;

  return `<header class="overview-heading"><h1>Platform overview</h1><button class="btn primary" data-add>New client</button></header>
    <div class="grid kpis overview-metrics">
      <button type="button" class="card metric-primary metric-link" data-goto="clients"><span class="metric-arrow" aria-hidden="true"></span>
        <span class="klabel">Total clients</span><strong class="kvalue">${n(totalClients)}</strong><span class="sub">${n(activeClients)} active workspaces</span>
        <span class="metric-progress" aria-hidden="true"><span style="inline-size:${activeShare}%"></span></span>
      </button>
      <div class="card"><div class="klabel">Instagram accounts</div><div class="kvalue">${n(stats.instagram_accounts)}</div><div class="sub">Connected accounts</div></div>
      <button type="button" class="card metric-link" data-goto="usage"><span class="metric-arrow" aria-hidden="true"></span><span class="klabel">LLM requests this month</span><strong class="kvalue">${n(stats.llm_requests_this_month)}</strong><span class="sub">${n(stats.llm_tokens_this_month)} tokens recorded</span></button>
      <div class="card"><div class="klabel">Message data this month</div><div class="kvalue">${mb(stats.data_bytes_this_month)}</div><div class="sub">Inbound and outbound text</div></div>
    </div>
    <div class="overview-panels">
      <section class="card overview-panel">
        <header class="overview-panel-head"><h2>Client workspaces</h2><button class="btn" data-goto="clients">Manage clients <span aria-hidden="true">→</span></button></header>
        <p class="sub">Review Instagram connections, renew client access, and manage workspace settings.</p>
        <button class="btn" data-goto="usage">View usage</button>
      </section>
      <section class="card overview-panel overview-controls">
        <header class="overview-panel-head"><h2>Pending applications</h2><span class="overview-count">${n(pending)}</span></header>
        ${(stats.applications || []).map(application => `<div class="overview-application">
          <span class="overview-avatar" aria-hidden="true">${esc((application.brand_name || 'Application').charAt(0).toUpperCase())}</span>
          <span class="overview-row-detail"><strong>${esc(application.brand_name)}</strong><span class="sub">${esc(application.email)}</span></span>
        </div>`).join('') || '<p class="sub">No applications waiting for review.</p>'}
        <button class="btn overview-review" data-goto="applications">Review applications <span aria-hidden="true">→</span></button>
      </section>
    </div>`;
}
const clientPageSize = 25;
let clientPage = 1;
let clientStatus = '';

function clientResults() {
  const term = query.trim().toLowerCase().replace(/^@/, '');
  const filtered = clients.filter(client => {
    if (clientStatus && (client.active === false ? 'disabled' : 'active') !== clientStatus) return false;
    return [client.name, client.instagram_username, ...(client.users || []).map(owner => owner.email)]
      .some(value => String(value ?? '').toLowerCase().includes(term));
  });
  const pages = Math.max(1, Math.ceil(filtered.length / clientPageSize));
  clientPage = Math.min(Math.max(1, clientPage), pages);
  return {
    total: filtered.length,
    pages,
    items: filtered.slice((clientPage - 1) * clientPageSize, clientPage * clientPageSize),
  };
}

function clientPager(pages) {
  return `<button class="btn" data-client-page="-1" ${clientPage === 1 ? 'disabled' : ''}>Previous</button>
    <span role="status">Page ${clientPage} of ${pages}</span>
    <button class="btn" data-client-page="1" ${clientPage === pages ? 'disabled' : ''}>Next</button>`;
}

function clientRows(items) {
  return items.map(client => {
    const access = client.access || {};
    const off = client.active === false;
    const handle = client.connected_instagram_username || client.instagram_username;
    const status = client.instagram_messaging_active ? 'Messaging active' : client.instagram_connected ? 'Setup needed' : 'Not connected';
    const planLabel = access.plan === 'trial' ? '7-day trial' : access.plan === 'paid_month' ? 'One month paid' : 'Unmanaged';
    return `<tr>
      <td><strong>${esc(client.name)}</strong><div class="sub">${esc(client.users?.[0]?.email || '')}</div></td>
      <td>${handle ? '@' + esc(handle) : '—'}<div class="sub">${status}</div>
        ${client.instagram_connected_at ? `<div class="sub">${esc(accessTime(client.instagram_connected_at))}</div>` : ''}</td>
      <td><span class="badge ${off ? 'red' : 'green'}">${off ? 'Disabled' : 'Active'}</span></td>
      <td><strong>${planLabel}</strong><div class="sub">${esc(accessStatuses[access.status] || 'Existing access')}</div>
        ${access.starts_at ? `<div class="sub">Starts ${esc(accessTime(access.starts_at))}</div>` : ''}
        ${access.ends_at ? `<div class="sub">Ends ${esc(accessTime(access.ends_at))}</div>` : ''}</td>
      <td><div class="client-row-actions"><button class="btn" data-edit="${client.id}">Manage</button>
        <button class="btn" data-access="${client.id}" ${access.status === 'expired' && !off ? 'data-resume-access' : ''}>${access.status === 'expired' && !off ? 'Resume automation' : 'Manage access'}</button>
        <button class="btn ${off ? 'success' : 'danger'}" data-state="${client.id}">${off ? 'Enable' : 'Disable'}</button>
        <button class="btn danger" data-delete="${client.id}">Delete</button></div></td>
    </tr>`;
  }).join('') || '<tr><td colspan="5" class="empty">No client accounts found.</td></tr>';
}

function clientsPage() {
  const result = clientResults();
  return `<div class="head"><div><h1 class="title">Client workspaces</h1><div class="sub">Manage Instagram connections and automation access.</div></div><div class="client-row-actions"><button class="btn" data-refresh-clients>Refresh</button><button class="btn primary" data-add>＋ New client</button></div></div><div class="card"><div class="toolbar"><input class="input" id="search" aria-label="Search clients" value="${esc(query)}" placeholder="Search brand, email, Instagram username"><select id="clientStatus" class="input" aria-label="Client status"><option value="">All statuses</option><option value="active" ${clientStatus === 'active' ? 'selected' : ''}>Active</option><option value="disabled" ${clientStatus === 'disabled' ? 'selected' : ''}>Disabled</option></select><span id="clientCount" class="sub" style="margin-left:auto">${result.total} accounts</span></div><div class="table-wrap"><table class="table"><thead><tr><th>Brand / owner</th><th>Instagram</th><th>Status</th><th>Automation access</th><th>Actions</th></tr></thead><tbody id="clientRows">${clientRows(result.items)}</tbody></table></div><nav id="clientPager" class="dashboard-pagination" aria-label="Client pages">${clientPager(result.pages)}</nav></div>`
}

function bindClientSearch() {
  const search = $('#search');
  if (!search) return;
  const pager = $('#clientPager');
  const table = $('#clientRows').closest('table');
  function update() {
    const result = clientResults();
    $('#clientRows').innerHTML = clientRows(result.items);
    $('#clientCount').textContent = result.total + ' accounts';
    pager.innerHTML = clientPager(result.pages);
    labelTable(table);
    bindClientActions();
  }
  search.oninput = event => { query = event.target.value; clientPage = 1; update(); };
  $('#clientStatus').onchange = event => { clientStatus = event.target.value; clientPage = 1; update(); };
  pager.onclick = event => {
    const button = event.target.closest('[data-client-page]');
    if (!button || button.disabled) return;
    clientPage += Number(button.dataset.clientPage);
    update();
    (pager.querySelector(`[data-client-page="${button.dataset.clientPage}"]:not(:disabled)`) || pager.querySelector('button:not(:disabled)'))?.focus();
  };
}
function applicationsPage(){return `<div class="head"><div><div class="eyebrow">Signup review / Access control</div><h1 class="title">Signup applications</h1><div class="sub">Approve an application to create its client workspace and login. Rejecting removes the pending application.</div></div><button class="btn" id="refreshApplications">Refresh</button></div><div class="card"><div class="table-wrap"><table class="table"><thead><tr><th>Brand / email</th><th>Instagram</th><th>Business details</th><th>Submitted</th><th>Actions</th></tr></thead><tbody>${applications.map(a=>`<tr><td><strong>${esc(a.brand_name)}</strong><div class="sub">${esc(a.email)}</div><span class="badge yellow">Pending</span></td><td>${a.instagram_username?'@'+esc(a.instagram_username):'—'}</td><td><div>${esc(a.location||'Location not supplied')}</div><div class="sub">${esc(a.business_information||'No business description')}</div></td><td>${a.created_at?new Date(a.created_at).toLocaleString('en-IN'):'—'}</td><td><button class="btn success" data-approve="${a.id}">Approve</button> <button class="btn danger" data-reject="${a.id}">Reject</button></td></tr>`).join('')||'<tr><td colspan="5" class="empty">No pending applications.</td></tr>'}</tbody></table></div></div>`}
function usagePage(){const rows=usage.clients||[];return `<div class="head"><div><div class="eyebrow">Metering / Quotas</div><h1 class="title">Usage & rate limits</h1><div class="sub">Current month: ${esc(usage.month||'—')}. Monthly counters roll into a new month; lifetime totals remain available.</div></div><button class="btn" id="refreshUsage">Refresh data</button></div><div class="grid kpis"><div class="card"><div class="klabel">Clients tracked</div><div class="kvalue">${n(rows.length)}</div></div><div class="card"><div class="klabel">Monthly LLM calls</div><div class="kvalue">${n(rows.reduce((a,r)=>a+r.monthly_llm_requests,0))}</div></div><div class="card"><div class="klabel">Monthly tokens</div><div class="kvalue">${n(rows.reduce((a,r)=>a+r.monthly_llm_tokens,0))}</div></div><div class="card"><div class="klabel">Monthly text data</div><div class="kvalue">${mb(rows.reduce((a,r)=>a+r.monthly_data_bytes,0))}</div></div></div><div class="card" style="margin-top:16px"><div class="table-wrap"><table class="table"><thead><tr><th>Client</th><th>LLM calls (month / total)</th><th>Tokens (month / total)</th><th>Data (month / total)</th><th>Messages (month / total)</th><th>Limits</th><th></th></tr></thead><tbody>${rows.map(r=>`<tr><td><strong>${esc(r.brand_name)}</strong><div class="sub">${esc(r.email)}</div><span class="badge ${r.active?'green':'red'}">${r.active?'Active':'Disabled'}</span></td><td>${n(r.monthly_llm_requests)} <span class="sub">/ ${n(r.total_llm_requests)}</span></td><td>${n(r.monthly_llm_tokens)} <span class="sub">/ ${n(r.total_llm_tokens)}</span></td><td>${mb(r.monthly_data_bytes)} <span class="sub">/ ${mb(r.total_data_bytes)}</span></td><td>${n(r.monthly_messages)} <span class="sub">/ ${n(r.total_messages)}</span></td><td><div>${n(r.rate_limit_per_minute)}/min</div><div class="sub">${n(r.monthly_llm_limit)} LLM / ${n(r.monthly_llm_token_limit)} tokens</div><div class="sub">${n(r.monthly_data_limit_mb)} MB data</div></td><td><button class="btn" data-edit="${r.client_id}">Edit limits</button></td></tr>`).join('')||'<tr><td colspan="7" class="empty">No clients found.</td></tr>'}</tbody></table></div></div><div class="sub" style="margin-top:12px">Data usage measures UTF-8 text bytes recorded for inbound and outbound messages, not all Meta webhook overhead or media/image transfer. Configure non-zero limits to enforce quotas; a limit of 0 means unlimited for monthly LLM calls/tokens/data.</div>`}

const optionTypes=[['department','Department'],['category','Category'],['subcategory','Subcategory'],['product_type','Product type / dress type'],['target_gender','Target gender'],['color','Colour'],['size','Size']];
function flattenTaxonomy(node,prefix=[],out=[]){if(!node||typeof node!=='object')return out;if(Array.isArray(node)){for(const value of node)out.push({path:[...prefix,value],leaf:true});return out}for(const [name,child] of Object.entries(node)){out.push({path:[...prefix,name],leaf:false});if(child&&typeof child==='object')flattenTaxonomy(child,[...prefix,name],out)}return out}
let taxonomyPage = 1;
let taxonomyQuery = '';

function taxonomyList() {
  const term = taxonomyQuery.trim().toLowerCase();
  const rows = flattenTaxonomy(catalogueConfig?.taxonomy || {})
    .filter(row => row.path.join(' / ').toLowerCase().includes(term));
  const pages = Math.max(1, Math.ceil(rows.length / 30));
  taxonomyPage = Math.min(Math.max(1, taxonomyPage), pages);
  const visible = rows.slice((taxonomyPage - 1) * 30, taxonomyPage * 30);
  const content = visible.map(r=>`<div class="taxonomy-admin-row"><div><strong>${esc(r.path[r.path.length-1])}</strong><div class="sub">${esc(r.path.join('  /  '))}${r.leaf?' · leaf category':''}</div></div><button class="btn danger" data-taxonomy-delete="${esc(JSON.stringify(r.path))}">Remove</button></div>`).join('');
  return {
    content: content || '<div class="empty">No matching categories.</div>',
    pager: `<button class="btn" data-taxonomy-page="-1" ${taxonomyPage === 1 ? 'disabled' : ''}>Previous</button>
      <span role="status">Page ${taxonomyPage} of ${pages} · ${rows.length} categories</span>
      <button class="btn" data-taxonomy-page="1" ${taxonomyPage === pages ? 'disabled' : ''}>Next</button>`,
  };
}

function bindTaxonomyList() {
  const search = $('#taxonomySearch');
  if (!search) return;
  const list = $('#taxonomyRows');
  const pager = $('#taxonomyPager');
  function update() {
    const result = taxonomyList();
    list.innerHTML = result.content;
    pager.innerHTML = result.pager;
  }
  search.oninput = event => { taxonomyQuery = event.target.value; taxonomyPage = 1; update(); };
  pager.onclick = event => {
    const button = event.target.closest('[data-taxonomy-page]');
    if (!button || button.disabled) return;
    taxonomyPage += Number(button.dataset.taxonomyPage);
    update();
    (pager.querySelector(`[data-taxonomy-page="${button.dataset.taxonomyPage}"]:not(:disabled)`) || pager.querySelector('button:not(:disabled)'))?.focus();
  };
  list.onclick = event => {
    const button = event.target.closest('[data-taxonomy-delete]');
    if (!button) return;
    const path = JSON.parse(button.dataset.taxonomyDelete);
    if (!confirm(`Remove ${path.join(' / ')} and all nested categories?`)) return;
    removeTaxonomyPath(catalogueConfig.taxonomy, path);
    update();
  };
}

function catalogueOptionsPage(){
 const listing = taxonomyList();const presets=catalogueConfig?.variant_presets||{};
 const variantRows=Object.entries(presets).map(([name,values])=>{const safeValues=Array.isArray(values)?values:[];return `<section class="variant-admin-row"><div class="variant-admin-head"><div class="variant-admin-title"><span class="variant-admin-icon">≡</span><div><strong>${esc(name)}</strong><div class="sub">${safeValues.length} value${safeValues.length===1?'':'s'}</div></div></div><button type="button" class="btn danger" data-variant-delete="${esc(name)}">Remove option</button></div><div class="variant-value-list">${safeValues.map((value,index)=>`<div class="variant-value-item"><span class="variant-value-index">${index+1}</span><span class="variant-value-text">${esc(value)}</span><button type="button" class="variant-value-remove" data-variant-value-delete="${esc(name)}" data-variant-value-index="${index}" aria-label="Remove ${esc(value)} from ${esc(name)}" title="Remove value">×</button></div>`).join('')||'<div class="variant-values-empty">No values yet. Add the first value below.</div>'}</div><form class="variant-value-add-form" data-variant-value-add="${esc(name)}"><input class="input" name="value" required maxlength="100" placeholder="Add a value, e.g. XXL" aria-label="New value for ${esc(name)}"><button type="submit" class="btn">＋ Add value</button></form></section>`}).join('');
 return `<div class="head"><div><div class="eyebrow">Shared product vocabulary</div><h1 class="title">Catalogue options</h1><div class="sub">Manage the category tree and variant names/values used by every client product editor.</div></div><button class="btn" id="refreshCatalogueOptions">Refresh</button></div>
 <div class="card catalogue-admin-card"><div class="head"><div><h3 style="margin:0">Departments and nested categories</h3><div class="sub">Add any level by entering its parent path. Leave parent path blank to add a department. Remove a node to remove its whole subtree.</div></div></div>
 <form id="taxonomyAddForm" class="taxonomy-add-form"><div class="field"><label>New department / category name</label><input class="input" name="name" required maxlength="100" placeholder="e.g. Denim jackets"></div><div class="field"><label>Parent path (optional)</label><input class="input" name="parent" placeholder="e.g. Clothing Tops / Shirts"></div><button class="btn primary">＋ Add category</button></form><input class="input" id="taxonomySearch" aria-label="Search categories" placeholder="Search categories" value="${esc(taxonomyQuery)}"><div id="taxonomyRows" class="taxonomy-tree-admin">${listing.content}</div><nav id="taxonomyPager" class="dashboard-pagination" aria-label="Category pages">${listing.pager}</nav><button class="btn primary" id="saveTaxonomy" style="margin-top:14px">Save category changes</button></div>
 <div class="card catalogue-admin-card"><div class="head"><div><h3 style="margin:0">Variant options and values</h3><div class="sub">Manage each option in its own box. Add or remove values individually; saved values appear in client product variant checklists.</div></div></div><form id="variantAddForm" class="variant-admin-add"><input class="input" name="name" required maxlength="80" placeholder="New option name, e.g. Sleeve length"><button class="btn primary">＋ Add option</button></form>${variantRows||'<div class="empty">No variant options defined.</div>'}<div class="variant-save-bar"><div class="sub">Changes stay here until you save them.</div><button class="btn primary" id="saveVariantOptions">Save variant changes</button></div></div>`
}
function pathNode(root,path,create=false){let node=root;for(const part of path){if(Array.isArray(node)){if(!node.includes(part))return null;return null}if(!Object.prototype.hasOwnProperty.call(node,part)){if(!create)return null;node[part]=[]}node=node[part];if(node===undefined)return null}return node}
function removeTaxonomyPath(root,path){if(!path.length)return;const parent=pathNode(root,path.slice(0,-1));if(Array.isArray(parent)){const i=parent.indexOf(path[path.length-1]);if(i>=0)parent.splice(i,1)}else if(parent&&typeof parent==='object')delete parent[path[path.length-1]]}
async function saveCatalogueConfig(){await api('/api/admin/catalogue-config',{method:'PUT',body:JSON.stringify(catalogueConfig)});toast('Shared catalogue configuration saved');render()}
async function loadCatalogueConfig(){catalogueConfig=await api('/api/admin/catalogue-config')}
function optionModal(option=null,type=null){const item=option||{type,value:'',parent:'',active:true};const typeLabel=optionTypes.find(x=>x[0]===item.type)?.[1]||item.type;const parents=catalogueOptions.filter(x=>x.active!==false&&((item.type==='subcategory'&&x.type==='category')||(item.type==='product_type'&&['category','subcategory'].includes(x.type)))).map(x=>x.value);const m=document.createElement('div');m.className='modal';m.innerHTML=`<div class="modalbox"><div class="head"><div><div class="eyebrow">Shared catalogue</div><h2 style="margin:5px 0">${option?'Edit':'Add'} ${esc(typeLabel)}</h2></div><button class="btn" data-close>Close</button></div><form id="optionForm"><div class="formgrid"><div class="field full"><label>Option type</label><select name="type" ${option?'disabled':''} required>${optionTypes.map(([v,l])=>`<option value="${v}" ${item.type===v?'selected':''}>${esc(l)}</option>`).join('')}</select></div><div class="field full"><label>Value</label><input name="value" required maxlength="80" value="${esc(item.value||'')}" placeholder="e.g. Kurtis, Black, XL"></div><div class="field full"><label>Parent (optional, useful for subcategories)</label><select name="parent"><option value="">No parent</option>${parents.map(v=>`<option value="${esc(v)}" ${item.parent===v?'selected':''}>${esc(v)}</option>`).join('')}</select></div><div class="field full"><label>Status</label><select name="active"><option value="true" ${item.active!==false?'selected':''}>Active</option><option value="false" ${item.active===false?'selected':''}>Archived</option></select></div></div><div id="optionError"></div><div style="display:flex;justify-content:flex-end;gap:8px;margin-top:18px"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary">Save option</button></div></form></div>`;document.body.appendChild(m);m.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>m.remove());const form=m.querySelector('#optionForm');form.onsubmit=async e=>{e.preventDefault();const f=new FormData(form);const body={type:option?item.type:f.get('type'),value:String(f.get('value')).trim(),parent:f.get('parent')||null,active:f.get('active')==='true'};try{await api('/api/admin/catalogue-options'+(option?'/'+option.id:''),{method:option?'PATCH':'POST',body:JSON.stringify(body)});m.remove();await loadCatalogueOptions();render();toast(option?'Catalogue option updated':'Catalogue option added; available to clients')}catch(err){const x=document.createElement('div');x.className='error';x.textContent=err.message;m.querySelector('#optionError').replaceChildren(x)}}}
async function loadCatalogueOptions(){catalogueOptions=await api('/api/admin/catalogue-options')}

async function load() {
  for (const name of ['overview','clients','applications','usage']) pageRequests[name].loaded = false;
  await openPage(tab, true);
}

const pageRequests = {
  overview: {load: async () => { stats = await api('/api/admin/overview'); }},
  clients: {load: async () => { clients = await api('/api/admin/clients?include_usage=false'); }},
  applications: {load: async () => {
    applications = await api('/api/admin/applications');
    stats.pending_applications = applications.length;
    lastApplicationIds = new Set(applications.map(item => item.id));
  }},
  usage: {load: async () => { usage = await api('/api/admin/usage'); }},
  'catalogue-options': {load: loadCatalogueConfig},
};

async function openPage(next, force = false) {
  tab = next;
  const page = pageRequests[next];
  if (!page || page.loading || (page.loaded && !force)) {
    render();
    return;
  }
  page.loading = true;
  page.error = '';
  render();
  try { await page.load(); page.loaded = true; }
  catch (error) { page.error = 'Could not load this page. ' + error.message; page.loaded = false; }
  finally {
    page.loading = false;
    if (tab === next) render();
  }
}
async function loadUsage() { await openPage('usage', true); }
function modal(c){const m=document.createElement('div');m.className='modal';m.innerHTML=`<div class="modalbox"><div class="head"><div><div class="eyebrow">Tenant configuration</div><h2 style="margin:5px 0">${c?'Manage workspace':'Provision client'}</h2></div><button class="btn" data-close>Close</button></div><form id="cf"><div class="formgrid"><div class="field"><label>Brand name</label><input name="brand_name" required value="${esc(c?.name||'')}"></div><div class="field"><label>Owner email</label><input name="email" type="email" required value="${esc(c?.users?.[0]?.email||'')}"></div><div class="field"><label>${c?'Reset password (optional)':'Initial password'}</label><input name="password" type="password" ${c?'':'required'} minlength="8"></div><div class="field"><label>Instagram username</label><input name="instagram_username" value="${esc(c?.instagram_username||'')}"></div>
${c ? '' : `<div class="field"><label for="newClientPlan">Access plan</label><select id="newClientPlan" name="plan"><option value="trial">7-day trial</option><option value="paid_month">One-month paid access</option></select></div>
<div class="field"><label for="newClientStart">Start date and time (IST, optional)</label><input id="newClientStart" type="datetime-local" name="access_start"><p class="sub">Access starts when Instagram messaging is enabled or at this later time.</p></div>`}<div class="field full"><label>Business information</label><textarea name="business_information" rows="2">${esc(c?.business_information||'')}</textarea></div><div class="field"><label>Location</label><input name="location" value="${esc(c?.location||'')}"></div><div class="field"><label>Business hours</label><input name="business_hours" value="${esc(c?.business_hours||'')}"></div><div class="field full"><label>Delivery information</label><textarea name="delivery_information" rows="2">${esc(c?.delivery_information||'')}</textarea></div><div class="field"><label>Language</label><input name="language" value="${esc(c?.language||'English')}"></div><div class="field"><label>Tone</label><input name="tone" value="${esc(c?.tone||'Friendly')}"></div><div class="field"><label>Rate limit (inbound messages/min)</label><input name="rate_limit_per_minute" type="number" min="1" max="10000" value="${esc(c?.rate_limit_per_minute??60)}" required></div><div class="field"><label>Monthly LLM request limit (0 = unlimited)</label><input name="monthly_llm_limit" type="number" min="0" value="${esc(c?.monthly_llm_limit??1000)}" required></div><div class="field"><label>Monthly LLM token limit (0 = unlimited)</label><input name="monthly_llm_token_limit" type="number" min="0" value="${esc(c?.monthly_llm_token_limit??1000000)}" required></div><div class="field"><label>Monthly text data limit (MB, 0 = unlimited)</label><input name="monthly_data_limit_mb" type="number" min="0" value="${esc(c?.monthly_data_limit_mb??1024)}" required></div><div class="field"><label>Automation</label><select name="automation_enabled"><option value="true" ${c?.automation_enabled!==false?'selected':''}>Enabled</option><option value="false" ${c?.automation_enabled===false?'selected':''}>Disabled</option></select></div><div class="field"><label>LLM fallback</label><select name="llm_enabled"><option value="false" ${!c?.llm_enabled?'selected':''}>Disabled</option><option value="true" ${c?.llm_enabled?'selected':''}>Enabled</option></select></div></div><div class="sub" style="margin-top:12px">Meridin uses the shared LLM provider key configured on the server. Clients never enter an LLM key. Instagram access tokens are encrypted at rest; clients paste their own token in the Client Portal.</div><div style="display:flex;justify-content:flex-end;gap:8px;margin-top:18px"><button class="btn" type="button" data-close>Cancel</button><button class="btn primary">${c?'Save configuration':'Create client'}</button></div></form></div>`;document.body.appendChild(m);m.querySelectorAll('[data-close]').forEach(x=>x.onclick=()=>m.remove());m.querySelector('#cf').onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.target));d.automation_enabled=d.automation_enabled==='true';d.llm_enabled=d.llm_enabled==='true';for(const k of ['rate_limit_per_minute','monthly_llm_limit','monthly_llm_token_limit','monthly_data_limit_mb'])d[k]=Number(d[k]);try{if(c){if(!d.password)delete d.password;await api('/api/admin/clients/'+(c.id||c.client_id),{method:'PATCH',body:JSON.stringify(d)})}else {
  d.access = selectedAccess(new FormData(e.target), 'access_start');
  delete d.plan;
  delete d.access_start;
  await api('/api/admin/clients',{method:'POST',body:JSON.stringify(d)});
}m.remove();await load();toast(c?'Workspace updated':'Client workspace created')}catch(x){toast(x.message)}}}
const accessStatuses = {
  unmanaged:'Existing access', awaiting_instagram:'Waiting for Instagram', scheduled:'Scheduled',
  active:'Active', expired:'Expired · replies paused',
};

function accessTime(value) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Kolkata',
  }).format(new Date(value)) + ' IST';
}

function selectedAccess(formData, dateField = 'start') {
  const start = formData.get(dateField);
  return {plan:formData.get('plan'), starts_at:start ? start + ':00+05:30' : null};
}

function accessDialog({application, client, resume = false}) {
  const editing = Boolean(client);
  const title = editing ? (resume ? 'Resume automation' : 'Manage automation access') : 'Approve client';
  const plan = resume ? 'paid_month' : client?.access?.plan || 'trial';
  const scheduled = !resume && (client?.access?.requested_start || client?.access?.starts_at);
  const initial = scheduled ? new Date(new Date(scheduled).getTime() + 330 * 60000).toISOString().slice(0,16) : '';
  const dialog = document.createElement('dialog');
  dialog.className = 'access-dialog';
  dialog.innerHTML = `<form>
    <header class="head"><h2>${title}</h2><button type="button" class="btn" data-close>Close</button></header>
    <p><strong>${esc(client?.name || application?.brand_name)}</strong></p>
    ${editing ? `<p class="sub">Current access: ${esc(accessStatuses[client.access?.status] || 'Existing access')}. Starts ${esc(accessTime(client.access?.starts_at))}. Ends ${esc(accessTime(client.access?.ends_at))}.</p>` : ''}
    <div class="field"><label for="accessPlan">Access plan</label><select id="accessPlan" name="plan">
      <option value="trial" ${plan === 'trial' ? 'selected' : ''}>7-day trial</option>
      <option value="paid_month" ${plan === 'paid_month' ? 'selected' : ''}>One-month paid access</option>
    </select></div>
    <div class="field"><label for="accessStart">Start date and time (IST, optional)</label>
      <input id="accessStart" name="start" type="datetime-local" value="${esc(initial)}">
      <p class="sub">${editing ? 'Leave blank to start now if Instagram messaging is already enabled.' : 'Leave blank to start when Instagram messaging is enabled.'} A scheduled date never starts access before messaging is enabled.</p>
    </div>
    <p class="error" role="alert" hidden></p>
    <footer><button type="button" class="btn" data-close>Cancel</button><button type="submit" class="btn primary">${editing ? (resume ? 'Save and resume' : 'Save access') : 'Approve client'}</button></footer>
  </form>`;
  document.body.appendChild(dialog);
  dialog.addEventListener('close', () => dialog.remove(), {once:true});
  dialog.querySelectorAll('[data-close]').forEach(button => { button.onclick = () => dialog.close(); });
  dialog.querySelector('form').onsubmit = async event => {
    event.preventDefault();
    const submit = dialog.querySelector('[type="submit"]');
    const alert = dialog.querySelector('[role="alert"]');
    const payload = selectedAccess(new FormData(event.currentTarget));
    submit.disabled = true;
    alert.hidden = true;
    try {
      if (editing) {
        await api('/api/admin/clients/' + client.id + '/access?resume=' + resume, {method:'PUT', body:JSON.stringify(payload)});
      } else {
        await api('/api/admin/applications/' + application.id + '/approve', {method:'POST', body:JSON.stringify(payload)});
      }
      dialog.close();
      await load();
      toast(editing ? 'Automation access saved' : 'Client approved');
    } catch (error) {
      alert.textContent = error.message;
      alert.hidden = false;
    } finally { submit.disabled = false; }
  };
  dialog.showModal();
}

function bindClientActions(){
  document.querySelectorAll('[data-access]').forEach(button => {
    button.onclick = () => accessDialog({client:clients.find(client => client.id === button.dataset.access), resume:button.hasAttribute('data-resume-access')});
  });
  document.querySelectorAll('[data-edit]').forEach(button => {
    button.onclick = async () => {
      button.disabled = true;
      try {
        const client = await api('/api/admin/clients/' + button.dataset.edit);
        if (button.isConnected) modal(client);
      } catch (error) { toast(error.message); }
      finally { button.disabled = false; }
    };
  });document.querySelectorAll('[data-state]').forEach(x=>x.onclick=async()=>{const c=clients.find(c=>c.id===x.dataset.state);try{await api('/api/admin/clients/'+c.id+'/'+(c.active!==false?'disable':'enable'),{method:'POST'});await load();toast('Client status updated')}catch(e){toast(e.message)}});document.querySelectorAll('[data-delete]').forEach(x=>x.onclick=async()=>{const c=clients.find(c=>c.id===x.dataset.delete);if(!c||!confirm(`Permanently delete ${c.name} and its client data? This cannot be undone.`))return;try{await api('/api/admin/clients/'+c.id,{method:'DELETE'});await load();toast('Client deleted')}catch(e){toast(e.message)}});}
function bind(){const refreshClients=$('[data-refresh-clients]');if(refreshClients)refreshClients.onclick=()=>openPage('clients',true);bindClientSearch();bindClientActions();document.querySelectorAll('[data-add]').forEach(x=>x.onclick=()=>modal());document.querySelectorAll('[data-goto]').forEach(x=>x.onclick=()=>{openPage(x.dataset.goto)});if($('#refreshUsage'))$('#refreshUsage').onclick=loadUsage;if($('#refreshApplications'))$('#refreshApplications').onclick=loadApplications;if($('#refreshCatalogueOptions'))$('#refreshCatalogueOptions').onclick=()=>openPage('catalogue-options',true);const taf=$('#taxonomyAddForm');if(taf)taf.onsubmit=async e=>{e.preventDefault();const f=new FormData(taf),name=String(f.get('name')||'').trim(),parent=String(f.get('parent')||'').split('/').map(x=>x.trim()).filter(Boolean);if(!name)return;let node=catalogueConfig.taxonomy;let parentContainer=null,parentKey=null;for(const part of parent){if(Array.isArray(node)){if(!node.includes(part)){toast('Parent path was not found');return}const converted={};for(const value of node)converted[value]=[];if(parentContainer===null){catalogueConfig.taxonomy=converted}else if(Array.isArray(parentContainer[parentKey]))parentContainer[parentKey]=converted;else parentContainer[parentKey]=converted;node=converted;}if(!Object.prototype.hasOwnProperty.call(node,part)){toast('Parent path was not found');return}parentContainer=node;parentKey=part;node=node[part]}if(Array.isArray(node)){if(node.includes(name)){toast('That category already exists');return}node.push(name)}else if(node&&typeof node==='object'){if(Object.prototype.hasOwnProperty.call(node,name)){toast('That category already exists');return}node[name]=[]}else{toast('Parent path is not a category container');return}taf.reset();render()};bindTaxonomyList();const st=$('#saveTaxonomy');if(st)st.onclick=async()=>{try{await saveCatalogueConfig()}catch(e){toast(e.message)}};const vaf=$('#variantAddForm');if(vaf)vaf.onsubmit=e=>{e.preventDefault();const name=String(new FormData(vaf).get('name')||'').trim();if(!name)return;if(Object.keys(catalogueConfig.variant_presets).some(k=>k.toLowerCase()===name.toLowerCase())){toast('That variant option already exists');return}catalogueConfig.variant_presets[name]=[];render()};document.querySelectorAll('[data-variant-delete]').forEach(b=>b.onclick=()=>{if(!confirm(`Remove variant option '${b.dataset.variantDelete}'?`))return;delete catalogueConfig.variant_presets[b.dataset.variantDelete];render()});document.querySelectorAll('[data-variant-value-add]').forEach(form=>form.onsubmit=e=>{e.preventDefault();const name=form.dataset.variantValueAdd,input=form.querySelector('input[name="value"]'),value=String(input?.value||'').trim();if(!value)return;const values=catalogueConfig.variant_presets[name]||(catalogueConfig.variant_presets[name]=[]);if(values.some(v=>String(v).toLowerCase()===value.toLowerCase())){toast('That value already exists for this option');return}values.push(value);render()});document.querySelectorAll('[data-variant-value-delete]').forEach(button=>button.onclick=()=>{const name=button.dataset.variantValueDelete,index=Number(button.dataset.variantValueIndex),values=catalogueConfig.variant_presets[name];if(!Array.isArray(values)||index<0||index>=values.length)return;values.splice(index,1);render()});const sv=$('#saveVariantOptions');if(sv)sv.onclick=async()=>{try{await saveCatalogueConfig()}catch(e){toast(e.message)}};document.querySelectorAll('[data-option-add]').forEach(b=>b.onclick=()=>optionModal(null,b.dataset.optionAdd));document.querySelectorAll('[data-option-edit]').forEach(b=>b.onclick=()=>optionModal(catalogueOptions.find(x=>x.id===b.dataset.optionEdit)));document.querySelectorAll('[data-option-delete]').forEach(b=>b.onclick=async()=>{const o=catalogueOptions.find(x=>x.id===b.dataset.optionDelete);if(!o||!confirm(`Archive '${o.value}'? Existing products will not be changed.`))return;try{await api('/api/admin/catalogue-options/'+o.id,{method:'DELETE'});await loadCatalogueOptions();render();toast('Option archived')}catch(e){toast(e.message)}});document.querySelectorAll('[data-approve]').forEach(button => {
  button.onclick = () => accessDialog({application:applications.find(item => item.id === button.dataset.approve)});
});document.querySelectorAll('[data-reject]').forEach(x=>x.onclick=async()=>{if(!confirm('Reject this application and permanently remove its pending application record?'))return;try{await api('/api/admin/applications/'+x.dataset.reject+'/reject',{method:'POST'});await load();toast('Application rejected and removed')}catch(e){toast(e.message)}});}
async function loadApplications(){await openPage('applications', true);}
async function pollApplications() {
  if (!token() || document.hidden) return;
  try {
    const latest = await api('/api/admin/applications');
    const newlySubmitted = lastApplicationIds ? latest.filter(item => !lastApplicationIds.has(item.id)) : [];
    const changed = latest.length !== stats.pending_applications || newlySubmitted.length > 0;
    stats.pending_applications = latest.length;
    stats.applications = latest.slice(0,3);
    applications = latest;
    lastApplicationIds = new Set(latest.map(item => item.id));
    if (newlySubmitted.length) toast(newlySubmitted.length + ' new signup application(s) received');
    if (changed && (tab === 'overview' || tab === 'applications')) render();
    const badge = $('#applicationBadge');
    if (badge) { badge.textContent = latest.length; badge.style.display = latest.length ? 'inline-flex' : 'none'; }
  } catch (error) {
    // Keep the displayed snapshot if background refresh fails.
    console.warn('Could not refresh signup applications', error);
  }
}

async function boot() {
  if (!token()) return login();
  try {
    shell();
    $('#main').innerHTML = '<div class="card" role="status">Loading dashboard…</div>';
    // The protected overview endpoint also verifies the admin session.
    stats = await api('/api/admin/overview');
    pageRequests.overview.loaded = true;
    render();
    const poll = async () => {
      await pollApplications();
      if (token()) setTimeout(poll, 30000);
    };
    setTimeout(poll, 30000);
  } catch (error) {
    if (/token|authentication|401|unauthorized|admin access required/i.test(error.message)) {
      localStorage.removeItem('meridin_admin_token');
      login(error.message);
    } else if ($('#main')) {
      $('#main').innerHTML = `<div class="card" role="alert">${esc(error.message)} <button class="btn" id="retryAdminBoot">Try again</button></div>`;
      $('#retryAdminBoot').onclick = boot;
    } else login(error.message);
  }
}
boot();
})();
