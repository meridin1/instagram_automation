(() => {
  'use strict';

  const state = {
    tab: 'overview',
    stats: {},
    clients: [],
    applications: [],
    usage: { month: '', clients: [] },
    catalogueConfig: null,
    clientQuery: '',
    clientFilter: 'all',
    clientPage: 1,
    taxQuery: '',
    usageSort: 'llm',
    authed: false,
  };

  const session = createMeridinDashboardSession('admin', 'meridin_admin_token');
  const api = session.request;
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => Array.from(root.querySelectorAll(s));
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  const num = (v) => Number(v || 0).toLocaleString('en-IN');
  const mb = (bytes) => `${(Number(bytes || 0) / 1048576).toLocaleString('en-IN', { maximumFractionDigits: 2 })} MB`;
  const fmtIst = (v) => v ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(v)) + ' IST' : '—';
  const initials = (s) => (String(s || 'M').trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join('') || 'M').toUpperCase();

  const ICON = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5L20 7"/></svg>',
    more: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg>',
    overview: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
    clients: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
    approvals: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
    usage: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M7 16v-4"/><path d="M12 16V8"/><path d="M17 16v-6"/></svg>',
    catalogue: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>',
  };

  function loaderMarkup(label = 'Loading console') {
    return `<div class="m-loader-mark" aria-hidden="true">
        <span class="m-loader-ring"></span>
        <span class="m-loader-ring inner"></span>
        <span class="m-loader-logo"><img src="/dashboard/assets/meridin-logo.png" alt=""></span>
      </div>
      <div class="m-loader-title">${esc(label)}</div>
      <div class="m-loader-dots" aria-hidden="true"><span></span><span></span><span></span></div>`;
  }

  let toastTimer;
  function toast(msg) {
    $('.m-toast')?.remove();
    const el = document.createElement('div');
    el.className = 'm-toast';
    el.setAttribute('role', 'status');
    el.textContent = msg;
    document.body.appendChild(el);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), 2600);
  }

  function confirmModal(title, message, label = 'Confirm', danger = true) {
    return new Promise((resolve) => {
      const ov = document.createElement('div');
      ov.className = 'm-overlay center';
      ov.innerHTML = `<div class="m-dialog" role="alertdialog" aria-modal="true">
        <div class="m-dialog-head"><h2>${esc(title)}</h2><button class="m-btn ghost icon xs" data-no>${ICON.close}</button></div>
        <div class="m-dialog-body"><p style="margin:0;color:var(--ink-2)">${esc(message)}</p></div>
        <div class="m-dialog-foot"><button class="m-btn" data-no>Cancel</button><button class="m-btn ${danger ? 'bad' : 'primary'}" data-yes>${esc(label)}</button></div>
      </div>`;
      document.body.appendChild(ov);
      const done = (v) => { ov.remove(); resolve(v); };
      $('[data-yes]', ov).onclick = () => done(true);
      $$('[data-no]', ov).forEach((b) => { b.onclick = () => done(false); });
      ov.onclick = (e) => { if (e.target === ov) done(false); };
    });
  }

  // ---------------------------------------------------------------------------
  // Admin Login
  // ---------------------------------------------------------------------------
  function renderLogin(err = '', emailVal = '') {
    state.authed = false;
    $('#app').innerHTML = `<main class="m-auth">
      <div class="m-auth-shell compact" id="admAuthShell">
        <div class="m-auth-form-wrap" id="admAuthPanel">
          <div class="m-brand"><span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span><span>Meridin Ops</span></div>
          <h1 style="margin:0;font-size:21px;letter-spacing:-.025em">Admin sign in</h1>
          <form id="adminLoginForm" class="m-stack" style="gap:12px">
            <div class="m-field"><label for="admEmail">Email</label><input class="m-input" id="admEmail" type="email" required value="${esc(emailVal)}" placeholder="admin@meridin.in"></div>
            <div class="m-field"><label for="admPass">Password</label><input class="m-input" id="admPass" type="password" required placeholder="••••••••"></div>
            <div id="admErr" class="m-error" role="alert" ${err ? '' : 'hidden'}>${esc(err)}</div>
            <button class="m-btn primary" type="submit" style="width:100%;height:38px;margin-top:4px">Sign in</button>
          </form>
        </div>
      </div>
    </main>`;

    $('#adminLoginForm').onsubmit = async (e) => {
      e.preventDefault();
      const shell = $('#admAuthShell');
      const panel = $('#admAuthPanel');
      const errEl = $('#admErr');
      const btn = $('button[type="submit"]', e.target);
      const origLabel = btn.innerHTML;
      const typedEmail = $('#admEmail').value;
      errEl.hidden = true;
      btn.disabled = true;
      btn.innerHTML = '<span class="m-btn-spin" aria-hidden="true"></span><span>Signing in…</span>';
      shell?.classList.add('loading');

      const veil = document.createElement('div');
      veil.className = 'm-auth-loading';
      veil.setAttribute('role', 'status');
      veil.innerHTML = loaderMarkup('Signing you in');
      panel?.appendChild(veil);

      try {
        await session.login({ username: typedEmail, password: $('#admPass').value });
        const titleEl = $('.m-loader-title', veil);
        if (titleEl) titleEl.textContent = 'Opening console';
        await new Promise((r) => setTimeout(r, 260));
        await boot('Opening console');
      } catch (ex) {
        veil.remove();
        shell?.classList.remove('loading');
        errEl.textContent = ex.message || 'Invalid credentials';
        errEl.hidden = false;
        btn.disabled = false;
        btn.innerHTML = origLabel;
      }
    };
  }

  // ---------------------------------------------------------------------------
  // Data
  // ---------------------------------------------------------------------------
  const loadedTabs = new Set();
  const pendingTabs = new Map();
  const loadData = {
    overview: async () => { state.stats = await api('/api/admin/overview'); },
    clients: async () => { state.clients = await api('/api/admin/clients?include_usage=false'); },
    approvals: async () => {
      state.applications = await api('/api/admin/applications');
      state.stats.pending_applications = state.applications.length;
    },
    usage: async () => { state.usage = await api('/api/admin/usage'); },
    catalogue: async () => { state.catalogueConfig = await api('/api/admin/catalogue-config'); },
  };

  async function loadTab(tab, force = false) {
    if (pendingTabs.has(tab)) return pendingTabs.get(tab);
    if (loadedTabs.has(tab) && !force) return;
    const request = loadData[tab]()
      .then(() => loadedTabs.add(tab))
      .finally(() => pendingTabs.delete(tab));
    pendingTabs.set(tab, request);
    return request;
  }

  async function refreshAfterChange() {
    const tab = state.tab;
    for (const page of ['overview', 'clients', 'approvals', 'usage']) loadedTabs.delete(page);
    await Promise.all([loadTab(tab, true), ...(tab === 'overview' ? [] : [loadTab('overview', true)])]);
    renderView();
  }

  async function loadClientPreview() {
    await loadTab('clients');
    if (state.tab === 'overview') renderView();
  }

  async function boot(label = 'Loading console') {
    $('#app').innerHTML = `<div class="m-boot-loader" role="status">${loaderMarkup(label)}</div>`;
    try {
      await loadTab('overview', true);
      state.authed = true;
      renderShell();
      renderView();
      loadClientPreview().catch(() => {});
    } catch (e) {
      if (e.status === 401 || e.status === 403) {
        renderLogin(e.status === 403 ? e.message : '');
        return;
      }
      $('#app').innerHTML = `<div class="m-empty"><p role="alert">${esc(e.message)}</p><button id="retryBoot" class="m-btn">Try again</button></div>`;
      $('#retryBoot').onclick = () => boot();
    }
  }

  // ---------------------------------------------------------------------------
  // Responsive Shell (Desktop Topbar / Mobile Left Slide-Out Drawer)
  // ---------------------------------------------------------------------------
  const compactNav = matchMedia('(max-width: 900px)');
  function closeMobileNav(restoreFocus = true) {
    const nav = $('#opsNav');
    const wasOpen = nav?.classList.contains('open');
    nav?.classList.remove('open');
    $('#opsNavBackdrop')?.classList.remove('open');
    $('#opsMobileNavBtn')?.setAttribute('aria-expanded', 'false');
    if ($('#opsRoot')) $('#opsRoot').inert = false;
    if (wasOpen && restoreFocus && compactNav.matches) $('#opsMobileNavBtn')?.focus();
  }

  function openMobileNav() {
    if (!compactNav.matches) return;
    $('#opsNav')?.classList.add('open');
    $('#opsNavBackdrop')?.classList.add('open');
    $('#opsMobileNavBtn')?.setAttribute('aria-expanded', 'true');
    if ($('#opsRoot')) $('#opsRoot').inert = true;
    $('#opsCloseNavBtn')?.focus();
  }

  compactNav.addEventListener('change', () => closeMobileNav(false));

  function toggleMobileNav() {
    const isOpen = $('#opsNav')?.classList.contains('open');
    if (isOpen) closeMobileNav();
    else openMobileNav();
  }

  function renderShell() {
    const pCount = state.applications.length;
    const tabs = [
      ['overview', 'Overview', ICON.overview, ''],
      ['clients', 'Clients', ICON.clients, ''],
      ['approvals', 'Approvals', ICON.approvals, pCount ? `<span class="m-nav-count">${pCount}</span>` : ''],
      ['usage', 'Usage', ICON.usage, ''],
      ['catalogue', 'Catalogue', ICON.catalogue, ''],
    ];

    $('#app').innerHTML = `<div class="m-shell">
      <div class="m-nav-backdrop" id="opsNavBackdrop"></div>
      <header class="m-topbar">
        <div class="m-topbar-in">
          <button type="button" class="m-menu-btn" id="opsMobileNavBtn" aria-label="Toggle navigation" aria-controls="opsNav" aria-expanded="false">${ICON.more}</button>
          <a class="m-brand" href="#overview" id="opsHome">
            <span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span>
            <span>Meridin Ops</span>
          </a>
          <nav class="m-nav" id="opsNav" aria-label="Administration">
            <div class="m-nav-head">
              <div class="m-brand">
                <span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span>
                <span>Meridin Ops</span>
              </div>
              <button type="button" class="m-btn ghost icon xs" id="opsCloseNavBtn" aria-label="Close navigation">${ICON.close}</button>
            </div>
            ${tabs.map(([id, label, icon, badge]) => `<button type="button" class="m-nav-item ${state.tab === id ? 'active' : ''}" data-nav="${id}">${icon}<span>${label}</span>${badge}</button>`).join('')}
          </nav>
          <div class="m-topbar-right">
            <button type="button" class="m-btn primary xs" id="topNewClient">${ICON.plus}<span>New client</span></button>
            <button type="button" class="m-logout-btn" id="opsLogout" title="Sign out" aria-label="Sign out">${ICON.logout}</button>
          </div>
        </div>
      </header>
      <main class="m-main" id="opsRoot"></main>
    </div>`;

    $('#opsMobileNavBtn').onclick = toggleMobileNav;
    $('#opsCloseNavBtn').onclick = closeMobileNav;
    $('#opsNavBackdrop').onclick = closeMobileNav;
    $('#opsHome').onclick = (e) => { e.preventDefault(); closeMobileNav(); goTab('overview'); };
    $$('[data-nav]').forEach((b) => { b.onclick = () => { closeMobileNav(); goTab(b.dataset.nav); }; });
    $('#topNewClient').onclick = () => openClientDrawer(null);
    $('#opsLogout').onclick = async () => {
      try { await session.logout(); location.reload(); }
      catch (err) { toast(err.message); }
    };
  }

  let navigation = 0;
  async function goTab(tab, force = false) {
    const current = ++navigation;
    closeMobileNav();
    state.tab = tab;
    $$('[data-nav]').forEach((button) => {
      const active = button.dataset.nav === tab;
      button.classList.toggle('active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    if (!loadedTabs.has(tab) || force) {
      $('#opsRoot').innerHTML = '<div class="m-empty" role="status">Loading…</div>';
    }
    try {
      await loadTab(tab, force);
      if (current !== navigation) return;
      renderView();
      if (tab === 'overview') loadClientPreview().catch(() => {});
    } catch (error) {
      if (current !== navigation) return;
      $('#opsRoot').innerHTML = `<div class="m-empty"><p role="alert">${esc(error.message)}</p><button id="retryPage" class="m-btn">Try again</button></div>`;
      $('#retryPage').onclick = () => goTab(tab, true);
    }
  }

  function updateAppCount() {
    const button = $('[data-nav="approvals"]');
    const count = state.stats.pending_applications || 0;
    if (button) button.innerHTML = `${ICON.approvals}<span>Approvals</span>${count ? `<span class="m-nav-count">${count}</span>` : ''}`;
  }

  function renderView() {
    updateAppCount();
    const root = $('#opsRoot');
    if (!root) return;
    if (state.tab === 'overview') root.innerHTML = viewOverview();
    else if (state.tab === 'clients') root.innerHTML = viewClients();
    else if (state.tab === 'approvals') root.innerHTML = viewApprovals();
    else if (state.tab === 'usage') root.innerHTML = viewUsage();
    else if (state.tab === 'catalogue') root.innerHTML = viewCatalogue();
    bindView();
  }

  // ---------------------------------------------------------------------------
  // 1. OVERVIEW — Operations Command Deck
  // ---------------------------------------------------------------------------
  function viewOverview() {
    const s = state.stats;
    const total = Number(s.clients || 0);
    const active = Number(s.active_clients || 0);
    const pending = state.stats.pending_applications || 0;
    const previews = state.stats.applications || [];

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Overview</h1>
        <div class="m-page-actions">
          <button type="button" class="m-btn" id="refreshAllBtn">${ICON.refresh}<span>Refresh</span></button>
          <button type="button" class="m-btn primary" data-open-new>${ICON.plus}<span>New client</span></button>
        </div>
      </div>

      <div class="m-metric-strip">
        <button type="button" class="m-metric accent" data-go="clients">
          <span class="m-metric-label">Active clients</span>
          <span class="m-metric-val">${num(active)}</span>
          <span class="m-metric-sub">of ${num(total)} workspaces</span>
        </button>
        <button type="button" class="m-metric" data-go="approvals">
          <span class="m-metric-label">Pending approvals</span>
          <span class="m-metric-val" style="color:${pending ? 'var(--amber)' : 'var(--ink)'}">${num(pending)}</span>
          <span class="m-metric-sub">Waiting review</span>
        </button>
        <div class="m-metric">
          <span class="m-metric-label">Connected IG</span>
          <span class="m-metric-val">${num(s.instagram_accounts)}</span>
          <span class="m-metric-sub">Active channels</span>
        </div>
        <button type="button" class="m-metric" data-go="usage">
          <span class="m-metric-label">LLM calls (mo)</span>
          <span class="m-metric-val">${num(s.llm_requests_this_month)}</span>
          <span class="m-metric-sub">${num(s.llm_tokens_this_month)} tokens</span>
        </button>
        <div class="m-metric">
          <span class="m-metric-label">Text data (mo)</span>
          <span class="m-metric-val">${mb(s.data_bytes_this_month)}</span>
          <span class="m-metric-sub">Inbound + outbound</span>
        </div>
      </div>

      <div class="m-split-main">
        <section class="m-panel">
          <div class="m-panel-head">
            <h2>Client health</h2>
            <button type="button" class="m-btn ghost xs" data-go="clients">All clients →</button>
          </div>
          <div class="m-table-wrap">
            <table class="m-table">
              <thead><tr><th>Brand</th><th>Instagram</th><th>Status</th><th>LLM quota</th><th></th></tr></thead>
              <tbody>
                ${state.clients.slice(0, 8).map((c) => {
                  const limit = Number(c.monthly_llm_limit || 0);
                  const off = c.active === false;
                  const ig = c.connected_instagram_username || c.instagram_username;
                  return `<tr>
                    <td><strong class="small">${esc(c.name)}</strong><div class="tiny muted">${esc(c.users?.[0]?.email || '')}</div></td>
                    <td class="small">${ig ? '@' + esc(ig) : '—'}</td>
                    <td><span class="st ${off ? 'red' : 'green'}">${off ? 'Disabled' : 'Active'}</span></td>
                    <td style="min-width:120px">
                      <div class="tiny muted num">${limit > 0 ? num(limit) : 'Unlimited'}</div>
                    </td>
                    <td class="r"><button type="button" class="m-btn soft xs" data-edit-c="${esc(c.id)}">Manage</button></td>
                  </tr>`;
                }).join('') || `<tr><td colspan="5" class="m-empty">${total ? 'Open Clients to view workspaces.' : 'No clients yet.'}</td></tr>`}
              </tbody>
            </table>
          </div>
        </section>

        <div class="m-stack">
          <section class="m-panel">
            <div class="m-panel-head">
              <h3>Approvals queue</h3>
              <button type="button" class="m-btn ghost xs" data-go="approvals">Open board</button>
            </div>
            ${previews.length ? previews.map((a) => `<div class="m-queue-row" style="padding:10px 14px">
              <span class="m-avatar">${esc(initials(a.brand_name))}</span>
              <div class="m-queue-info">
                <strong class="small truncate" style="display:block">${esc(a.brand_name)}</strong>
                <span class="tiny muted truncate">${esc(a.email)}</span>
              </div>
              <div class="m-queue-actions">
                <button type="button" class="m-btn soft xs" data-go="approvals">Review</button>
              </div>
            </div>`).join('') : '<div class="m-empty" style="padding:20px">All caught up.</div>'}
          </section>


        </div>
      </div>`;
  }

  // ---------------------------------------------------------------------------
  // 2. CLIENTS — Filterable Directory + Slide-over Editor Drawer
  // ---------------------------------------------------------------------------
  function viewClients() {
    const q = state.clientQuery.trim().toLowerCase().replace(/^@/, '');
    const list = state.clients.filter((c) => {
      if (state.clientFilter === 'active' && c.active === false) return false;
      if (state.clientFilter === 'disabled' && c.active !== false) return false;
      if (state.clientFilter === 'expired' && c.access?.status !== 'expired') return false;
      if (!q) return true;
      return [c.name, c.instagram_username, c.connected_instagram_username, ...(c.users || []).map((u) => u.email)]
        .some((v) => String(v || '').toLowerCase().includes(q));
    });
    const pageSize = 20;
    const pages = Math.max(1, Math.ceil(list.length / pageSize));
    state.clientPage = Math.min(Math.max(1, state.clientPage), pages);
    const slice = list.slice((state.clientPage - 1) * pageSize, state.clientPage * pageSize);

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Clients <span class="muted small num">${list.length}</span></h1>
        <div class="m-page-actions">
          <button type="button" class="m-btn" id="refreshAllBtn">${ICON.refresh}<span>Refresh</span></button>
          <button type="button" class="m-btn primary" data-open-new>${ICON.plus}<span>New client</span></button>
        </div>
      </div>

      <section class="m-panel">
        <div class="m-panel-head" style="flex-wrap:wrap">
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <div class="m-search" style="width:min(300px,100%)">${ICON.search}<input class="m-input" id="clientSearch" value="${esc(state.clientQuery)}" placeholder="Search brand, email, @handle"></div>
            <div class="m-seg">
              ${[['all', 'All'], ['active', 'Active'], ['disabled', 'Disabled'], ['expired', 'Expired']].map(([k, l]) => `<button type="button" data-cfilter="${k}" class="${state.clientFilter === k ? 'active' : ''}">${l}</button>`).join('')}
            </div>
          </div>
        </div>
        <div class="m-table-wrap">
          <table class="m-table">
            <thead><tr><th>Brand / owner</th><th>Instagram</th><th>Status</th><th>Access plan</th><th>Actions</th></tr></thead>
            <tbody>
              ${slice.length ? slice.map((c) => {
                const off = c.active === false;
                const ig = c.connected_instagram_username || c.instagram_username;
                const acc = c.access || {};
                const plan = acc.plan === 'trial' ? '7-day trial' : acc.plan === 'paid_month' ? 'Monthly paid' : 'Unmanaged';
                return `<tr>
                  <td><strong class="small">${esc(c.name)}</strong><div class="tiny muted">${esc(c.users?.[0]?.email || '')}</div></td>
                  <td><div class="small">${ig ? '@' + esc(ig) : '—'}</div><div class="tiny ${c.instagram_messaging_active ? 'st green' : 'muted'}">${c.instagram_messaging_active ? 'Live' : c.instagram_connected ? 'Pending' : 'Offline'}</div></td>
                  <td><span class="st ${off ? 'red' : 'green'}">${off ? 'Disabled' : 'Active'}</span></td>
                  <td><strong class="tiny">${plan}</strong><div class="tiny muted">${acc.ends_at ? 'Ends ' + esc(fmtIst(acc.ends_at)) : esc(acc.status || 'Active')}</div></td>
                  <td><div style="display:flex;gap:5px;flex-wrap:wrap">
                    <button type="button" class="m-btn soft xs" data-edit-c="${esc(c.id)}">Manage</button>
                    <button type="button" class="m-btn xs" data-access-c="${esc(c.id)}">${acc.status === 'expired' ? 'Resume' : 'Access'}</button>
                    <button type="button" class="m-btn ${off ? 'good' : 'bad'} xs" data-state-c="${esc(c.id)}">${off ? 'Enable' : 'Disable'}</button>
                    <button type="button" class="m-btn bad xs" data-del-c="${esc(c.id)}">Delete</button>
                  </div></td>
                </tr>`;
              }).join('') : '<tr><td colspan="5" class="m-empty">No clients found.</td></tr>'}
            </tbody>
          </table>
        </div>
        ${pages > 1 ? `<div class="m-panel-head" style="border-top:1px solid var(--line);border-bottom:0;justify-content:flex-end">
          <button type="button" class="m-btn xs" data-cpage="-1" ${state.clientPage <= 1 ? 'disabled' : ''}>Prev</button>
          <span class="tiny muted num">Page ${state.clientPage} / ${pages}</span>
          <button type="button" class="m-btn xs" data-cpage="1" ${state.clientPage >= pages ? 'disabled' : ''}>Next</button>
        </div>` : ''}
      </section>`;
  }

  // ---------------------------------------------------------------------------
  // 3. APPROVALS — Card Review Board
  // ---------------------------------------------------------------------------
  function viewApprovals() {
    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Approvals <span class="muted small num">${state.applications.length}</span></h1>
        <button type="button" class="m-btn" id="refreshAllBtn">${ICON.refresh}<span>Refresh</span></button>
      </div>
      ${state.applications.length ? `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(310px,100%),1fr));gap:14px">
          ${state.applications.map((a) => `<article class="m-panel">
            <div class="m-panel-head">
              <div style="display:flex;align-items:center;gap:10px;min-width:0">
                <span class="m-avatar solid">${esc(initials(a.brand_name))}</span>
                <div style="min-width:0"><strong class="truncate" style="display:block">${esc(a.brand_name)}</strong><span class="tiny muted">${esc(a.email)}</span></div>
              </div>
              <span class="st amber tiny">Pending</span>
            </div>
            <div class="m-panel-body">
              <dl class="m-kv">
                <div><dt>Instagram</dt><dd>${a.instagram_username ? '@' + esc(a.instagram_username) : '—'}</dd></div>
                <div><dt>Location</dt><dd>${esc(a.location || '—')}</dd></div>
                <div><dt>Submitted</dt><dd>${esc(fmtIst(a.created_at))}</dd></div>
              </dl>
              ${a.business_information ? `<p class="small muted" style="margin:10px 0 0;padding-top:10px;border-top:1px solid var(--line)">${esc(a.business_information)}</p>` : ''}
            </div>
            <div style="display:flex;gap:8px;padding:10px 14px;border-top:1px solid var(--line);background:var(--surface-2)">
              <button type="button" class="m-btn good" style="flex:1" data-approve-id="${esc(a.id)}">${ICON.check}<span>Approve</span></button>
              <button type="button" class="m-btn bad" style="flex:1" data-reject-id="${esc(a.id)}">Reject</button>
            </div>
          </article>`).join('')}
        </div>
      ` : '<div class="m-panel"><div class="m-empty">No pending applications.</div></div>'}`;
  }

  // ---------------------------------------------------------------------------
  // 4. USAGE — Metering & Visual Comparison
  // ---------------------------------------------------------------------------
  function viewUsage() {
    const rows = [...(state.usage.clients || [])].sort((a, b) => {
      if (state.usageSort === 'tokens') return Number(b.monthly_llm_tokens || 0) - Number(a.monthly_llm_tokens || 0);
      if (state.usageSort === 'messages') return Number(b.monthly_messages || 0) - Number(a.monthly_messages || 0);
      return Number(b.monthly_llm_requests || 0) - Number(a.monthly_llm_requests || 0);
    });
    const maxVal = Math.max(1, ...rows.map((r) => state.usageSort === 'tokens' ? r.monthly_llm_tokens : state.usageSort === 'messages' ? r.monthly_messages : r.monthly_llm_requests));

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Usage <span class="muted small mono">${esc(state.usage.month || '')}</span></h1>
        <button type="button" class="m-btn" id="refreshAllBtn">${ICON.refresh}<span>Refresh</span></button>
      </div>

      <div class="m-metric-strip">
        <div class="m-metric accent"><span class="m-metric-label">LLM calls</span><span class="m-metric-val">${num(rows.reduce((s, r) => s + r.monthly_llm_requests, 0))}</span><span class="m-metric-sub">This month</span></div>
        <div class="m-metric"><span class="m-metric-label">Tokens</span><span class="m-metric-val">${num(rows.reduce((s, r) => s + r.monthly_llm_tokens, 0))}</span><span class="m-metric-sub">Total billed</span></div>
        <div class="m-metric"><span class="m-metric-label">Messages</span><span class="m-metric-val">${num(rows.reduce((s, r) => s + r.monthly_messages, 0))}</span><span class="m-metric-sub">Inbound + out</span></div>
        <div class="m-metric"><span class="m-metric-label">Text data</span><span class="m-metric-val">${mb(rows.reduce((s, r) => s + r.monthly_data_bytes, 0))}</span><span class="m-metric-sub">${rows.length} clients</span></div>
      </div>

      <section class="m-panel" style="margin-bottom:14px">
        <div class="m-panel-head">
          <h2>Top consumers</h2>
          <div class="m-seg">
            ${[['llm', 'LLM calls'], ['tokens', 'Tokens'], ['messages', 'Messages']].map(([k, l]) => `<button type="button" data-usort="${k}" class="${state.usageSort === k ? 'active' : ''}">${l}</button>`).join('')}
          </div>
        </div>
        <div class="m-panel-body m-stack" style="gap:9px">
          ${rows.slice(0, 8).map((r) => {
            const v = state.usageSort === 'tokens' ? r.monthly_llm_tokens : state.usageSort === 'messages' ? r.monthly_messages : r.monthly_llm_requests;
            return `<div class="m-chart-row">
              <span class="truncate" style="font-weight:600">${esc(r.brand_name)}</span>
              <div class="m-bar"><span style="width:${Math.round((Number(v || 0) / maxVal) * 100)}%"></span></div>
              <span class="num muted" style="text-align:right">${num(v)}</span>
            </div>`;
          }).join('') || '<div class="tiny muted">No usage yet.</div>'}
        </div>
      </section>

      <section class="m-panel">
        <div class="m-table-wrap">
          <table class="m-table">
            <thead><tr><th>Client</th><th class="r">LLM (mo/all)</th><th class="r">Tokens</th><th class="r">Messages</th><th class="r">Data</th><th class="r">Limits</th><th></th></tr></thead>
            <tbody>
              ${rows.map((r) => `<tr>
                <td><strong class="small">${esc(r.brand_name)}</strong><div class="tiny muted">${esc(r.email)}</div></td>
                <td class="r">${num(r.monthly_llm_requests)} <span class="tiny muted">/ ${num(r.total_llm_requests)}</span></td>
                <td class="r">${num(r.monthly_llm_tokens)}</td>
                <td class="r">${num(r.monthly_messages)}</td>
                <td class="r">${mb(r.monthly_data_bytes)}</td>
                <td class="r tiny muted">${num(r.rate_limit_per_minute)}/m · ${num(r.monthly_llm_limit)} LLM</td>
                <td class="r"><button type="button" class="m-btn soft xs" data-edit-c="${esc(r.client_id)}">Limits</button></td>
              </tr>`).join('') || '<tr><td colspan="7" class="m-empty">No usage data.</td></tr>'}
            </tbody>
          </table>
        </div>
      </section>`;
  }

  // ---------------------------------------------------------------------------
  // 5. CATALOGUE TAXONOMY & VARIANTS STUDIO
  // ---------------------------------------------------------------------------
  function flattenTax(node, pref = [], out = []) {
    if (!node || typeof node !== 'object') return out;
    if (Array.isArray(node)) { for (const v of node) out.push({ path: [...pref, v] }); return out; }
    for (const [k, child] of Object.entries(node)) {
      out.push({ path: [...pref, k] });
      if (child && typeof child === 'object') flattenTax(child, [...pref, k], out);
    }
    return out;
  }

  function viewCatalogue() {
    const tax = state.catalogueConfig?.taxonomy || {};
    const presets = state.catalogueConfig?.variant_presets || {};
    const q = state.taxQuery.trim().toLowerCase();
    const nodes = flattenTax(tax).filter((r) => r.path.join(' / ').toLowerCase().includes(q)).slice(0, 120);

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Catalogue options</h1>
        <button type="button" class="m-btn primary" id="saveCatCfgBtn">Save all changes</button>
      </div>
      <div class="m-split-main m-admin-catalogue-layout">
        <section class="m-panel">
          <div class="m-panel-head"><h2>Categories</h2></div>
          <div class="m-panel-body m-stack" style="gap:10px">
            <form id="addCatForm" style="display:flex;gap:6px;flex-wrap:wrap">
              <input class="m-input" name="name" required placeholder="Category name" style="flex:1;min-width:130px">
              <input class="m-input" name="parent" placeholder="Parent path (optional)" style="flex:1;min-width:140px">
              <button type="submit" class="m-btn primary">Add</button>
            </form>
            <div class="m-search">${ICON.search}<input class="m-input" id="taxSearch" value="${esc(state.taxQuery)}" placeholder="Filter categories"></div>
            <div class="m-cat-tree">
              ${nodes.map((r) => `<div class="m-cat-row">
                <div style="min-width:0"><strong class="small">${esc(r.path[r.path.length - 1])}</strong><div class="tiny muted truncate">${esc(r.path.join(' / '))}</div></div>
                <button type="button" class="m-btn bad xs" data-rm-cat="${esc(JSON.stringify(r.path))}">Remove</button>
              </div>`).join('') || '<div class="m-empty">No matching categories.</div>'}
            </div>
          </div>
        </section>

        <section class="m-panel">
          <div class="m-panel-head"><h2>Variant options</h2></div>
          <div class="m-panel-body m-stack" style="gap:12px">
            <form id="addVarForm" style="display:flex;gap:6px">
              <input class="m-input" name="name" required placeholder="New option (e.g. Fabric)">
              <button type="submit" class="m-btn primary">Add option</button>
            </form>
            ${Object.entries(presets).map(([name, vals]) => `<div style="padding:12px;border:1px solid var(--line);border-radius:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <strong class="small">${esc(name)} <span class="tiny muted num">(${(vals || []).length})</span></strong>
                <button type="button" class="m-btn bad xs" data-rm-var="${esc(name)}">Remove</button>
              </div>
              <div class="m-val-grid">
                ${(vals || []).map((v, i) => `<span class="m-val-item"><span>${esc(v)}</span><button type="button" data-rm-val="${esc(name)}" data-vi="${i}" aria-label="Remove">×</button></span>`).join('')}
              </div>
              <form data-add-val="${esc(name)}" style="display:flex;gap:6px;margin-top:8px">
                <input class="m-input" name="value" required placeholder="Add value…" style="height:30px">
                <button type="submit" class="m-btn xs">Add</button>
              </form>
            </div>`).join('') || '<div class="m-empty">No variant options.</div>'}
          </div>
        </section>
      </div>`;
  }

  // ---------------------------------------------------------------------------
  // Slide-Over Client Drawer & Access Dialog
  // ---------------------------------------------------------------------------
  async function openClientDrawer(clientId = null) {
    const client = clientId ? await api(`/api/admin/clients/${encodeURIComponent(clientId)}`) : null;
    const c = client || {};
    let dTab = 'profile';
    const data = {
      brand_name: c.name || '', email: c.users?.[0]?.email || '', password: '', instagram_username: c.instagram_username || '',
      plan: 'trial', access_start: '', location: c.location || '', business_hours: c.business_hours || '',
      business_information: c.business_information || '', delivery_information: c.delivery_information || '',
      language: c.language || 'English', tone: c.tone || 'Friendly',
      rate_limit_per_minute: c.rate_limit_per_minute ?? 60, monthly_llm_limit: c.monthly_llm_limit ?? 1000,
      monthly_llm_token_limit: c.monthly_llm_token_limit ?? 1000000, monthly_data_limit_mb: c.monthly_data_limit_mb ?? 1024,
      automation_enabled: c.automation_enabled === false ? 'false' : 'true', llm_enabled: c.llm_enabled ? 'true' : 'false',
    };

    const ov = document.createElement('div');
    ov.className = 'm-overlay';
    document.body.appendChild(ov);

    const sync = () => { $$('[data-cf]', ov).forEach((el) => { data[el.dataset.cf] = el.value; }); };
    const render = () => {
      ov.innerHTML = `<form class="m-drawer sm" id="cDrawerForm">
        <div class="m-drawer-head"><h2>${client ? esc(client.name) : 'New client'}</h2><button type="button" class="m-btn ghost icon xs" data-close>${ICON.close}</button></div>
        <div class="m-drawer-tabs">
          <button type="button" data-dtab="profile" class="${dTab === 'profile' ? 'active' : ''}">Account</button>
          <button type="button" data-dtab="business" class="${dTab === 'business' ? 'active' : ''}">Business</button>
          <button type="button" data-dtab="limits" class="${dTab === 'limits' ? 'active' : ''}">Limits &amp; AI</button>
        </div>
        <div class="m-drawer-body">
          <div ${dTab === 'profile' ? '' : 'hidden'} class="m-form-grid">
            <div class="m-field full"><label>Brand name</label><input class="m-input" data-cf="brand_name" required value="${esc(data.brand_name)}"></div>
            <div class="m-field full"><label>Owner email</label><input class="m-input" data-cf="email" type="email" required value="${esc(data.email)}"></div>
            <div class="m-field"><label>${client ? 'New password (optional)' : 'Password'}</label><input class="m-input" data-cf="password" type="password" minlength="8" ${client ? '' : 'required'} value="${esc(data.password)}"></div>
            <div class="m-field"><label>Instagram handle</label><input class="m-input" data-cf="instagram_username" value="${esc(data.instagram_username)}" placeholder="no @"></div>
            ${client ? '' : `<div class="m-field"><label>Plan</label><select class="m-select" data-cf="plan"><option value="trial" ${data.plan === 'trial' ? 'selected' : ''}>7-day trial</option><option value="paid_month" ${data.plan === 'paid_month' ? 'selected' : ''}>One-month paid</option></select></div>
            <div class="m-field"><label>Start (IST, optional)</label><input class="m-input" data-cf="access_start" type="datetime-local" value="${esc(data.access_start)}"></div>`}
          </div>
          <div ${dTab === 'business' ? '' : 'hidden'} class="m-form-grid">
            <div class="m-field"><label>Location</label><input class="m-input" data-cf="location" value="${esc(data.location)}"></div>
            <div class="m-field"><label>Hours</label><input class="m-input" data-cf="business_hours" value="${esc(data.business_hours)}"></div>
            <div class="m-field"><label>Language</label><input class="m-input" data-cf="language" value="${esc(data.language)}"></div>
            <div class="m-field"><label>Tone</label><input class="m-input" data-cf="tone" value="${esc(data.tone)}"></div>
            <div class="m-field full"><label>About</label><textarea class="m-textarea" data-cf="business_information" rows="3">${esc(data.business_information)}</textarea></div>
            <div class="m-field full"><label>Delivery info</label><textarea class="m-textarea" data-cf="delivery_information" rows="3">${esc(data.delivery_information)}</textarea></div>
          </div>
          <div ${dTab === 'limits' ? '' : 'hidden'} class="m-form-grid">
            <div class="m-field"><label>Automation</label><select class="m-select" data-cf="automation_enabled"><option value="true" ${data.automation_enabled === 'true' ? 'selected' : ''}>Enabled</option><option value="false" ${data.automation_enabled === 'false' ? 'selected' : ''}>Disabled</option></select></div>
            <div class="m-field"><label>LLM fallback</label><select class="m-select" data-cf="llm_enabled"><option value="true" ${data.llm_enabled === 'true' ? 'selected' : ''}>Enabled</option><option value="false" ${data.llm_enabled === 'false' ? 'selected' : ''}>Disabled</option></select></div>
            <div class="m-field"><label>Rate limit (/min)</label><input class="m-input num" data-cf="rate_limit_per_minute" type="number" min="1" value="${esc(data.rate_limit_per_minute)}"></div>
            <div class="m-field"><label>LLM calls/mo (0=∞)</label><input class="m-input num" data-cf="monthly_llm_limit" type="number" min="0" value="${esc(data.monthly_llm_limit)}"></div>
            <div class="m-field"><label>Tokens/mo (0=∞)</label><input class="m-input num" data-cf="monthly_llm_token_limit" type="number" min="0" value="${esc(data.monthly_llm_token_limit)}"></div>
            <div class="m-field"><label>Data MB/mo (0=∞)</label><input class="m-input num" data-cf="monthly_data_limit_mb" type="number" min="0" value="${esc(data.monthly_data_limit_mb)}"></div>
          </div>
          <div id="cdErr"></div>
        </div>
        <div class="m-drawer-foot">
          <span></span>
          <div style="display:flex;gap:8px"><button type="button" class="m-btn" data-close>Cancel</button><button type="submit" class="m-btn primary">${client ? 'Save changes' : 'Create client'}</button></div>
        </div>
      </form>`;
      $$('[data-close]', ov).forEach((b) => { b.onclick = () => ov.remove(); });
      ov.onclick = (e) => { if (e.target === ov) ov.remove(); };
      $$('[data-dtab]', ov).forEach((b) => { b.onclick = () => { sync(); dTab = b.dataset.dtab; render(); }; });
      $('#cDrawerForm', ov).onsubmit = async (e) => {
        e.preventDefault();
        sync();
        const body = {
          brand_name: data.brand_name, email: data.email, instagram_username: data.instagram_username,
          location: data.location, business_hours: data.business_hours, business_information: data.business_information,
          delivery_information: data.delivery_information, language: data.language, tone: data.tone,
          rate_limit_per_minute: Number(data.rate_limit_per_minute), monthly_llm_limit: Number(data.monthly_llm_limit),
          monthly_llm_token_limit: Number(data.monthly_llm_token_limit), monthly_data_limit_mb: Number(data.monthly_data_limit_mb),
          automation_enabled: data.automation_enabled === 'true', llm_enabled: data.llm_enabled === 'true',
        };
        if (data.password) body.password = data.password;
        if (!client) body.access = { plan: data.plan, starts_at: data.access_start ? data.access_start + ':00+05:30' : null };
        try {
          if (client) await api(`/api/admin/clients/${encodeURIComponent(client.id)}`, { method: 'PATCH', body: JSON.stringify(body) });
          else await api('/api/admin/clients', { method: 'POST', body: JSON.stringify(body) });
          ov.remove();
          await refreshAfterChange();
          toast(client ? 'Client updated' : 'Client created');
        } catch (err) {
          $('#cdErr', ov).innerHTML = `<div class="m-error">${esc(err.message)}</div>`;
        }
      };
    };
    render();
  }

  function openAccessModal({ client = null, application = null }) {
    const resume = client?.access?.status === 'expired';
    const plan = resume ? 'paid_month' : (client?.access?.plan || 'trial');
    const scheduled = !resume && (client?.access?.requested_start || client?.access?.starts_at);
    const initial = scheduled ? new Date(new Date(scheduled).getTime() + 330 * 60_000).toISOString().slice(0, 16) : '';
    const ov = document.createElement('div');
    ov.className = 'm-overlay center';
    ov.innerHTML = `<form class="m-dialog" id="accForm">
      <div class="m-dialog-head"><h2>${client ? (resume ? 'Renew access' : 'Manage access') : 'Approve application'}</h2><button type="button" class="m-btn ghost icon xs" data-close>${ICON.close}</button></div>
      <div class="m-dialog-body m-stack" style="gap:12px">
        <strong class="small">${esc(client?.name || application?.brand_name)}</strong>
        <div class="m-field"><label for="accessPlan">Plan</label><select class="m-select" id="accessPlan" name="plan"><option value="trial" ${plan === 'trial' ? 'selected' : ''}>7-day trial</option><option value="paid_month" ${plan === 'paid_month' ? 'selected' : ''}>One-month paid</option></select></div>
        <div class="m-field"><label for="accessStart">Start (IST, optional)</label><input class="m-input" id="accessStart" name="start" type="datetime-local" value="${esc(initial)}"><small class="muted">Access starts once Instagram messaging is enabled or at the scheduled time, whichever is later.</small></div>
        <div id="accErr" role="alert"></div>
      </div>
      <div class="m-dialog-foot"><button type="button" class="m-btn" data-close>Cancel</button><button type="submit" class="m-btn primary">${client ? (resume ? 'Save and resume' : 'Save access') : 'Approve client'}</button></div>
    </form>`;
    document.body.appendChild(ov);
    $$('[data-close]', ov).forEach((b) => { b.onclick = () => ov.remove(); });
    ov.onclick = (e) => { if (e.target === ov) ov.remove(); };
    $('#accForm', ov).onsubmit = async (e) => {
      e.preventDefault();
      const submit = $('button[type="submit"]', e.currentTarget);
      const fd = new FormData(e.target);
      const start = fd.get('start');
      submit.disabled = true;
      const payload = { plan: fd.get('plan'), starts_at: start ? start + ':00+05:30' : null };
      try {
        if (client) await api(`/api/admin/clients/${encodeURIComponent(client.id)}/access?resume=${resume}`, { method: 'PUT', body: JSON.stringify(payload) });
        else await api(`/api/admin/applications/${encodeURIComponent(application.id)}/approve`, { method: 'POST', body: JSON.stringify(payload) });
        ov.remove();
        await refreshAfterChange();
        toast(client ? 'Access updated' : 'Client approved');
      } catch (err) {
        $('#accErr', ov).innerHTML = `<div class="m-error">${esc(err.message)}</div>`;
      } finally { submit.disabled = false; }
    };
  }

  // Command Palette
  function openCmd() {
    if ($('.m-cmd-palette')) return;
    const ov = document.createElement('div');
    ov.className = 'm-overlay center';
    const items = [
      { label: 'Overview', hint: 'Page', run: () => goTab('overview') },
      { label: 'Clients', hint: 'Page', run: () => goTab('clients') },
      { label: 'Approvals', hint: `${state.applications.length} pending`, run: () => goTab('approvals') },
      { label: 'Usage & quotas', hint: 'Page', run: () => goTab('usage') },
      { label: 'Catalogue options', hint: 'Page', run: () => goTab('catalogue') },
      { label: 'Create new client', hint: 'Action', run: () => openClientDrawer(null) },
      ...state.clients.slice(0, 12).map((c) => ({ label: c.name, hint: c.active === false ? 'Disabled' : 'Active', run: () => openClientDrawer(c.id) })),
    ];
    let q = '';
    const render = () => {
      const f = items.filter((i) => !q || i.label.toLowerCase().includes(q));
      ov.innerHTML = `<div class="m-cmd-palette">
        <div class="m-cmd-input-wrap">${ICON.search}<input class="m-cmd-input" id="cmdIn" placeholder="Jump to client or section…" value="${esc(q)}"><button type="button" class="m-btn ghost icon xs" id="cmdClose">${ICON.close}</button></div>
        <div class="m-cmd-list">${f.map((i, idx) => `<button type="button" class="m-cmd-item" data-ci="${idx}"><span>${esc(i.label)}</span><span class="muted">${esc(i.hint)}</span></button>`).join('') || '<div class="m-empty" style="padding:16px">No results</div>'}</div>
      </div>`;
      const inp = $('#cmdIn', ov);
      inp.focus();
      inp.setSelectionRange(q.length, q.length);
      inp.oninput = () => { q = inp.value.toLowerCase(); render(); };
      $('#cmdClose', ov).onclick = () => ov.remove();
      $$('[data-ci]', ov).forEach((b) => { b.onclick = () => { const it = f[Number(b.dataset.ci)]; ov.remove(); it.run(); }; });
    };
    ov.onclick = (e) => { if (e.target === ov) ov.remove(); };
    document.body.appendChild(ov);
    render();
  }

  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && state.authed) { e.preventDefault(); openCmd(); }
    else if (e.key === 'Escape') { closeMobileNav(); $('.m-overlay')?.remove(); }
  });

  // ---------------------------------------------------------------------------
  // Bindings
  // ---------------------------------------------------------------------------
  function bindView() {
    const ref = $('#refreshAllBtn');
    if (ref) ref.onclick = () => goTab(state.tab, true);
    $$('[data-go]').forEach((b) => { b.onclick = () => goTab(b.dataset.go); });
    $$('[data-open-new]').forEach((b) => { b.onclick = () => openClientDrawer(null).catch((error) => toast(error.message)); });
    $$('[data-edit-c]').forEach((b) => { b.onclick = () => openClientDrawer(b.dataset.editC).catch((error) => toast(error.message)); });
    $$('[data-access-c]').forEach((b) => {
      b.onclick = () => openAccessModal({ client: state.clients.find((c) => c.id === b.dataset.accessC) });
    });
    $$('[data-state-c]').forEach((b) => {
      b.onclick = async () => {
        const c = state.clients.find((x) => x.id === b.dataset.stateC);
        if (!c) return;
        const action = c.active === false ? 'enable' : 'disable';
        try { await api(`/api/admin/clients/${encodeURIComponent(c.id)}/${action}`, { method: 'POST' }); await refreshAfterChange(); toast(`Client ${action}d`); }
        catch (e) { toast(e.message); }
      };
    });
    $$('[data-del-c]').forEach((b) => {
      b.onclick = async () => {
        const c = state.clients.find((x) => x.id === b.dataset.delC);
        if (!c || !(await confirmModal('Delete client?', `Permanently delete ${c.name} and all data?`, 'Delete'))) return;
        try { await api(`/api/admin/clients/${encodeURIComponent(c.id)}`, { method: 'DELETE' }); await refreshAfterChange(); toast('Client deleted'); }
        catch (e) { toast(e.message); }
      };
    });
    $$('[data-approve-id]').forEach((b) => {
      b.onclick = () => openAccessModal({ application: state.applications.find((a) => a.id === b.dataset.approveId) });
    });
    $$('[data-reject-id]').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal('Reject application?', 'Remove this pending signup request?', 'Reject'))) return;
        try { await api(`/api/admin/applications/${encodeURIComponent(b.dataset.rejectId)}/reject`, { method: 'POST' }); await refreshAfterChange(); toast('Application rejected'); }
        catch (e) { toast(e.message); }
      };
    });

    // Clients search & filter
    const cs = $('#clientSearch');
    if (cs) cs.oninput = () => {
      state.clientQuery = cs.value;
      state.clientPage = 1;
      const pos = cs.selectionStart;
      renderView();
      const el = $('#clientSearch');
      if (el) { el.focus(); el.setSelectionRange(pos, pos); }
    };
    $$('[data-cfilter]').forEach((b) => { b.onclick = () => { state.clientFilter = b.dataset.cfilter; state.clientPage = 1; renderView(); }; });
    $$('[data-cpage]').forEach((b) => { b.onclick = () => { state.clientPage += Number(b.dataset.cpage); renderView(); }; });
    $$('[data-usort]').forEach((b) => { b.onclick = () => { state.usageSort = b.dataset.usort; renderView(); }; });

    // Catalogue options
    const ts = $('#taxSearch');
    if (ts) ts.oninput = () => {
      state.taxQuery = ts.value;
      const pos = ts.selectionStart;
      renderView();
      const el = $('#taxSearch');
      if (el) { el.focus(); el.setSelectionRange(pos, pos); }
    };
    const saveCat = $('#saveCatCfgBtn');
    if (saveCat) saveCat.onclick = async () => {
      try { await api('/api/admin/catalogue-config', { method: 'PUT', body: JSON.stringify(state.catalogueConfig) }); toast('Catalogue config saved'); }
      catch (e) { toast(e.message); }
    };
    const addCat = $('#addCatForm');
    if (addCat) addCat.onsubmit = (e) => {
      e.preventDefault();
      const fd = new FormData(addCat);
      const name = String(fd.get('name') || '').trim();
      const parts = String(fd.get('parent') || '').split('/').map((p) => p.trim()).filter(Boolean);
      let node = state.catalogueConfig.taxonomy;
      for (const p of parts) {
        if (!node || typeof node !== 'object' || Array.isArray(node) || !Object.prototype.hasOwnProperty.call(node, p)) {
          toast('Parent path not found'); return;
        }
        node = node[p];
      }
      if (!name || ['__proto__', 'constructor', 'prototype'].includes(name)) return;
      if (Array.isArray(node)) { if (!node.includes(name)) node.push(name); }
      else if (!Object.hasOwn(node, name)) node[name] = [];
      renderView();
    };
    $$('[data-rm-cat]').forEach((b) => {
      b.onclick = () => {
        const p = JSON.parse(b.dataset.rmCat);
        let node = state.catalogueConfig.taxonomy;
        for (const k of p.slice(0, -1)) node = node?.[k];
        const last = p[p.length - 1];
        if (Array.isArray(node)) { const i = node.indexOf(last); if (i >= 0) node.splice(i, 1); }
        else if (node) delete node[last];
        renderView();
      };
    });
    const addVar = $('#addVarForm');
    if (addVar) addVar.onsubmit = (e) => {
      e.preventDefault();
      const name = String(new FormData(addVar).get('name') || '').trim();
      if (!name || ['__proto__', 'constructor', 'prototype'].includes(name) || Object.hasOwn(state.catalogueConfig.variant_presets, name)) return;
      state.catalogueConfig.variant_presets[name] = [];
      renderView();
    };
    $$('[data-rm-var]').forEach((b) => {
      b.onclick = () => { delete state.catalogueConfig.variant_presets[b.dataset.rmVar]; renderView(); };
    });
    $$('[data-add-val]').forEach((f) => {
      f.onsubmit = (e) => {
        e.preventDefault();
        const k = f.dataset.addVal;
        const v = String(new FormData(f).get('value') || '').trim();
        if (!v) return;
        const arr = state.catalogueConfig.variant_presets[k] || (state.catalogueConfig.variant_presets[k] = []);
        if (!arr.includes(v)) arr.push(v);
        renderView();
      };
    });
    $$('[data-rm-val]').forEach((b) => {
      b.onclick = () => {
        const arr = state.catalogueConfig.variant_presets[b.dataset.rmVal];
        if (Array.isArray(arr)) arr.splice(Number(b.dataset.vi), 1);
        renderView();
      };
    });
  }

  setInterval(async () => {
    const tab = state.tab;
    if (!state.authed || document.hidden || !['overview', 'approvals'].includes(tab)) return;
    try {
      const previousCount = Number(state.stats.pending_applications || 0);
      await loadTab(tab, true);
      const newCount = Number(state.stats.pending_applications || 0);
      if (newCount > previousCount) toast(`${newCount - previousCount} new signup application(s)`);
      if (state.tab === tab && newCount !== previousCount) renderView();
    } catch { /* The operator can retry from the refresh button. */ }
  }, 30_000);

  boot();
})();
