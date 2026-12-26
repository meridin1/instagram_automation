(() => {
  'use strict';

  const state = {
    tab: 'today',
    client: null,
    business: {},
    automation: {},
    access: null,
    summary: { conversations: 0, human: 0, products: 0, active: 0, low: 0 },
    recent: [],
    low_stock: [],
    linkedProducts: new Map(),
    accounts: [],
    metaConfig: {},
    products: [],
    conversations: [],
    knowledgeDocs: [],
    aiAnalytics: null,
    aiEvaluations: [],
    // UI state
    selectedConvoId: null,
    mobileChatOpen: false,
    queueFilter: 'all',
    inboxFilter: 'all',
    inboxQuery: '',
    catQuery: '',
    catFilter: 'all',
    catView: 'grid',
    catPage: 1,
    aiSubTab: 'quality',
    knowFilter: 'all',
    knowQuery: '',
    editingDocId: null,
    igSubTab: 'meta',
    settingsTab: 'business',
    authMode: 'login',
  };

  const historyCache = new Map();
  const session = createMeridinDashboardSession('client', 'meridin_token');
  const api = session.request;
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => Array.from(root.querySelectorAll(s));
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  const inr = (v) => `₹${Number(v || 0).toLocaleString('en-IN')}`;
  const fmtTime = (value) => {
    if (!value) return '';
    const timestamp = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value + 'Z';
    return new Date(timestamp).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  };
  const initials = (s) => (String(s || 'M').replace(/^@/, '').trim().split(/[\s._-]+/).slice(0, 2).map((p) => p[0]).join('') || 'M').toUpperCase();

  const ICON = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>',
    grid: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
    list: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/></svg>',
    send: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m22 2-7 20-4-9-9-4zM22 2 11 13"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5L20 7"/></svg>',
    more: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg>',
    today: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M9.5 20v-5.5h5V20"/></svg>',
    inbox: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    catalogue: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>',
    ai: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3z"/></svg>',
    instagram: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r=".7" fill="currentColor"/></svg>',
    settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  };

  function loaderMarkup(label = 'Loading workspace…', logoSrc = '/dashboard/assets/meridin-logo.png') {
    return `<div class="m-loader-mark" aria-hidden="true">
        <span class="m-loader-ring"></span>
        <span class="m-loader-ring inner"></span>
        <span class="m-loader-logo"><img src="${logoSrc}" alt=""></span>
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

  function confirmModal(title, message, confirmLabel = 'Confirm', danger = true) {
    return new Promise((resolve) => {
      const ov = document.createElement('div');
      ov.className = 'm-overlay center';
      ov.innerHTML = `<div class="m-dialog" role="alertdialog" aria-modal="true">
        <div class="m-dialog-head"><h2>${esc(title)}</h2><button class="m-btn ghost icon xs" data-no aria-label="Close">${ICON.close}</button></div>
        <div class="m-dialog-body"><p style="margin:0;color:var(--ink-2)">${esc(message)}</p></div>
        <div class="m-dialog-foot"><button class="m-btn" data-no>Cancel</button><button class="m-btn ${danger ? 'bad' : 'primary'}" data-yes>${esc(confirmLabel)}</button></div>
      </div>`;
      document.body.appendChild(ov);
      const done = (val) => { ov.remove(); resolve(val); };
      $('[data-yes]', ov).onclick = () => done(true);
      $$('[data-no]', ov).forEach((b) => { b.onclick = () => done(false); });
      ov.onclick = (e) => { if (e.target === ov) done(false); };
    });
  }

  function senderName(c) { return c.sender_username ? `@${c.sender_username}` : (c.sender_id || 'Customer'); }

  function imgThumb(url, name, cls = 'm-thumb') {
    const fbCls = cls === 'm-thumb' ? 'm-thumb-fb' : 'm-prod-img-fb';
    const fb = initials(name);
    if (!url) return `<div class="${fbCls}">${esc(fb)}</div>`;
    return `<img class="${cls === 'm-thumb' ? 'm-thumb' : ''}" src="${esc(url)}" alt="${esc(name)}" data-fb="${esc(fb)}" data-fb-cls="${fbCls}" referrerpolicy="no-referrer" loading="lazy" onerror="const d=document.createElement('div');d.className=this.dataset.fbCls;d.textContent=this.dataset.fb;this.replaceWith(d);">`;
  }

  // ---------------------------------------------------------------------------
  // Auth Screen
  // ---------------------------------------------------------------------------
  function renderAuth(error = '', pending = null) {
    if (pending) {
      $('#app').innerHTML = `<main class="m-auth"><div class="m-auth-shell compact"><div class="m-auth-form-wrap">
        <div class="m-brand"><span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span><span>Meridin</span></div>
        <h1 style="margin:0;font-size:21px;letter-spacing:-.025em">Application submitted</h1>
        <div class="m-notice" style="margin:0"><span>${esc(pending.email)}</span><span class="st amber">Pending approval</span></div>
        <button class="m-btn primary" id="backToLogin" style="width:100%;height:38px">Back to sign in</button>
      </div></div></main>`;
      $('#backToLogin').onclick = () => { state.authMode = 'login'; renderAuth(); };
      return;
    }

    const isReg = state.authMode === 'register';
    $('#app').innerHTML = `<main class="m-auth">
      <div class="m-auth-shell" id="authShell">
        <section class="m-auth-cover" aria-hidden="true">
          <img src="/dashboard/assets/instagram-auth-cover.webp" alt="">
          <div class="m-auth-caption">Your Instagram desk, organized.</div>
        </section>
        <section class="m-auth-form-wrap" id="authPanel">
          <div class="m-brand"><span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span><span>Meridin</span></div>
          <div class="m-auth-tabs" role="tablist">
            <button type="button" data-auth-tab="login" class="${!isReg ? 'active' : ''}" role="tab">Sign in</button>
            <button type="button" data-auth-tab="register" class="${isReg ? 'active' : ''}" role="tab">Create workspace</button>
          </div>
          <form id="authForm" class="m-stack" style="gap:12px">
            ${isReg ? `<div class="m-field"><label for="aBrand">Brand name</label><input class="m-input" id="aBrand" name="brand_name" required placeholder="Atelier Meridin"></div>` : ''}
            <div class="m-field"><label for="aEmail">Email</label><input class="m-input" id="aEmail" name="email" type="email" required autocomplete="username" placeholder="you@brand.com"></div>
            <div class="m-field"><label for="aPass">Password</label><input class="m-input" id="aPass" name="password" type="password" required minlength="${isReg ? 8 : 1}" autocomplete="${isReg ? 'new-password' : 'current-password'}" placeholder="${isReg ? 'Min. 8 characters' : '••••••••'}"></div>
            <div id="authErr" class="m-error" role="alert" ${error ? '' : 'hidden'}>${esc(error)}</div>
            <button class="m-btn primary" type="submit" style="width:100%;height:38px;margin-top:4px">${isReg ? 'Submit workspace request' : 'Sign in'}</button>
          </form>
        </section>
      </div>
    </main>`;

    $$('[data-auth-tab]').forEach((b) => {
      b.onclick = () => { state.authMode = b.dataset.authTab; renderAuth(); };
    });

    $('#authForm').onsubmit = async (e) => {
      e.preventDefault();
      const shell = $('#authShell');
      const panel = $('#authPanel');
      const btn = $('button[type="submit"]', e.target);
      const err = $('#authErr');
      const origLabel = btn.innerHTML;
      err.hidden = true;
      btn.disabled = true;
      btn.innerHTML = `<span class="m-btn-spin" aria-hidden="true"></span><span>${isReg ? 'Submitting…' : 'Signing in…'}</span>`;
      shell?.classList.add('loading');

      const veil = document.createElement('div');
      veil.className = 'm-auth-loading';
      veil.setAttribute('role', 'status');
      veil.innerHTML = loaderMarkup(isReg ? 'Submitting request' : 'Signing you in');
      panel?.appendChild(veil);

      try {
        if (isReg) {
          const fd = Object.fromEntries(new FormData(e.target));
          const res = await api('/api/auth/register', { method: 'POST', body: JSON.stringify(fd) });
          if (res.status !== 'pending' && res.access_token) {
            session.acceptAccess(res.access_token);
            const titleEl = $('.m-loader-title', veil);
            if (titleEl) titleEl.textContent = 'Opening workspace';
            await new Promise((r) => setTimeout(r, 260));
            await boot('Opening workspace');
          } else {
            renderAuth('', { email: fd.email });
          }
        } else {
          await session.login({ username: $('#aEmail').value, password: $('#aPass').value });
          const titleEl = $('.m-loader-title', veil);
          if (titleEl) titleEl.textContent = 'Opening workspace';
          await new Promise((r) => setTimeout(r, 260));
          await boot('Opening workspace');
        }
      } catch (ex) {
        veil.remove();
        shell?.classList.remove('loading');
        err.textContent = ex.message || 'Sign in failed';
        err.hidden = false;
        btn.disabled = false;
        btn.innerHTML = origLabel;
      }
    };
  }

  // ---------------------------------------------------------------------------
  // Data Loading
  // ---------------------------------------------------------------------------
  async function loadCore() {
    Object.assign(state, await api('/api/clients/dashboard'));
  }

  const loadedTabs = new Set();
  const pendingTabs = new Map();

  async function loadTabData(tab, force = false) {
    const page = tab === 'ai' ? state.aiSubTab : tab;
    if (pendingTabs.has(page)) return pendingTabs.get(page);
    if (!force && (page === 'today' || loadedTabs.has(page))) return;
    const request = fetchTabData(page, force)
      .then(() => loadedTabs.add(page))
      .finally(() => pendingTabs.delete(page));
    pendingTabs.set(page, request);
    return request;
  }

  async function fetchTabData(tab, force) {
    if (tab === 'today') {
      await loadCore();
    } else if (tab === 'catalogue') {
      state.products = await api('/api/products?list_view=true');
    } else if (tab === 'inbox') {
      const rows = await api('/api/conversations?resolve_usernames=false');
      state.conversations = rows;
      if (!rows.some((c) => c.id === state.selectedConvoId)) {
        state.selectedConvoId = rows[0]?.id || null;
      }
      if (force) historyCache.delete(state.selectedConvoId);
      if (rows.some((c) => !c.sender_username)) {
        api('/api/conversations').then((resolved) => {
          if (state.conversations !== rows) return;
          const names = new Map(resolved.map((row) => [row.id, row.sender_username]));
          rows.forEach((row) => { if (names.get(row.id)) row.sender_username = names.get(row.id); });
          $$('[data-sender-name]').forEach((label) => {
            const row = rows.find((item) => item.id === label.dataset.senderName);
            if (row) label.textContent = senderName(row);
          });
        }).catch(() => {});
      }
    } else if (tab === 'quality') {
      const [analytics, evals] = await Promise.all([
        api('/api/ai/analytics?days=30'),
        api('/api/ai/evaluations?days=30&limit=40'),
      ]);
      state.aiAnalytics = analytics;
      state.aiEvaluations = evals;
    } else if (tab === 'docs') {
      state.knowledgeDocs = await api('/api/knowledge');
    } else if (tab === 'instagram') {
      const [ov, cfg] = await Promise.all([api('/api/clients/dashboard'), api('/api/clients/meta-config')]);
      Object.assign(state, ov, { metaConfig: cfg });
    } else if (tab === 'settings') {
      const [biz, auto] = await Promise.all([api('/api/clients/business-settings'), api('/api/clients/automation-settings')]);
      state.business = biz;
      state.automation = auto;
    }
  }

  async function boot(label = 'Loading workspace') {
    $('#app').innerHTML = `<div class="m-boot-loader" role="status">${loaderMarkup(label)}</div>`;
    try {
      await loadCore();
      state.tab = 'today';
      renderShell();
      renderView();
      if (!state.accounts.length) await goTab('instagram');
    } catch (e) {
      if (e.status === 401 || e.status === 403) {
        renderAuth(e.status === 403 ? e.message : '');
        return;
      }
      $('#app').innerHTML = `<div class="m-empty" style="padding:80px 16px"><p>${esc(e.message)}</p><button class="m-btn primary" id="retryBoot">Try again</button></div>`;
      $('#retryBoot').onclick = () => boot();
    }
  }

  // ---------------------------------------------------------------------------
  // Shell (Horizontal Topbar + Command Palette)
  // ---------------------------------------------------------------------------
  const compactNav = matchMedia('(max-width: 900px)');
  function closeMobileNav(restoreFocus = true) {
    const nav = $('#workspaceNav');
    const wasOpen = nav?.classList.contains('open');
    nav?.classList.remove('open');
    $('#navBackdrop')?.classList.remove('open');
    $('#mobileNavBtn')?.setAttribute('aria-expanded', 'false');
    if ($('#viewRoot')) $('#viewRoot').inert = false;
    if (wasOpen && restoreFocus && compactNav.matches) $('#mobileNavBtn')?.focus();
  }

  function openMobileNav() {
    if (!compactNav.matches) return;
    $('#workspaceNav')?.classList.add('open');
    $('#navBackdrop')?.classList.add('open');
    $('#mobileNavBtn')?.setAttribute('aria-expanded', 'true');
    if ($('#viewRoot')) $('#viewRoot').inert = true;
    $('#closeNavBtn')?.focus();
  }

  compactNav.addEventListener('change', () => closeMobileNav(false));

  function toggleMobileNav() {
    const isOpen = $('#workspaceNav')?.classList.contains('open');
    if (isOpen) closeMobileNav();
    else openMobileNav();
  }

  function renderShell() {
    const brand = state.client?.name || 'Workspace';
    const ig = state.accounts[0];
    const manualCount = state.summary.human;

    const tabs = [
      ['today', 'Today', ICON.today, ''],
      ['inbox', 'Inbox', ICON.inbox, manualCount ? `<span class="m-nav-count">${manualCount}</span>` : ''],
      ['catalogue', 'Catalogue', ICON.catalogue, ''],
      ['ai', 'AI & Docs', ICON.ai, ''],
      ['instagram', 'Instagram', ICON.instagram, ''],
      ['settings', 'Settings', ICON.settings, ''],
    ];

    $('#app').innerHTML = `<div class="m-shell">
      <div class="m-nav-backdrop" id="navBackdrop"></div>
      <header class="m-topbar">
        <div class="m-topbar-in">
          <button type="button" class="m-menu-btn" id="mobileNavBtn" aria-label="Toggle navigation" aria-controls="workspaceNav" aria-expanded="false">${ICON.more}</button>
          <a class="m-brand" href="#today" id="brandHome">
            <span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span>
            <span>Meridin</span>
          </a>
          <nav class="m-nav" id="workspaceNav" aria-label="Workspace">
            <div class="m-nav-head">
              <div class="m-brand">
                <span class="m-brand-mark"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></span>
                <span>Meridin</span>
              </div>
              <button type="button" class="m-btn ghost icon xs" id="closeNavBtn" aria-label="Close navigation">${ICON.close}</button>
            </div>
            ${tabs.map(([id, label, icon, badge]) => `<button type="button" class="m-nav-item ${state.tab === id ? 'active' : ''}" data-nav="${id}" ${state.tab === id ? 'aria-current="page"' : ''}>${icon}<span>${label}</span>${badge}</button>`).join('')}
          </nav>
          <div class="m-topbar-right">
            <span class="st ${ig ? 'green' : 'amber'} m-hide-sm">${ig ? '@' + esc(ig.username) : 'No IG'}</span>
            <span class="m-avatar sm" title="${esc(brand)}">${esc(initials(brand))}</span>
            <button type="button" class="m-logout-btn" id="signOutBtn" title="Sign out" aria-label="Sign out">${ICON.logout}</button>
          </div>
        </div>
      </header>
      <main class="m-main" id="viewRoot"></main>
    </div>`;

    $('#mobileNavBtn').onclick = toggleMobileNav;
    $('#closeNavBtn').onclick = closeMobileNav;
    $('#navBackdrop').onclick = closeMobileNav;
    $('#brandHome').onclick = (e) => { e.preventDefault(); closeMobileNav(); goTab('today'); };
    $$('[data-nav]').forEach((b) => { b.onclick = () => { closeMobileNav(); goTab(b.dataset.nav); }; });
    $('#signOutBtn').onclick = async () => {
      try { await session.logout(); location.reload(); }
      catch (err) { toast(err.message); }
    };
  }

  let navigation = 0;
  async function goTab(tab, force = false) {
    const current = ++navigation;
    closeMobileNav();
    if (state.tab !== tab) state.mobileChatOpen = tab === 'inbox' && state.mobileChatOpen;
    state.tab = tab;
    $$('[data-nav]').forEach((button) => {
      const active = button.dataset.nav === tab;
      button.classList.toggle('active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    if ((tab !== 'today' && tab !== 'ai' && !loadedTabs.has(tab)) || (force && tab !== 'ai')) {
      $('#viewRoot').innerHTML = '<div class="m-empty" role="status">Loading…</div>';
    }
    if (tab === 'ai') {
      renderView();
      const sub = state.aiSubTab;
      const target = $('#aiPanel');
      if (force || !loadedTabs.has(sub)) target.innerHTML = '<div class="m-empty" role="status">Loading…</div>';
      try {
        await loadTabData('ai', force);
        if (current === navigation) renderView();
      } catch (error) {
        if (current !== navigation) return;
        target.innerHTML = `<div class="m-empty" role="alert">${esc(error.message)}</div>`;
      }
      return;
    }
    try {
      await loadTabData(tab, force || tab === 'today');
      if (current === navigation) renderView();
    } catch (error) {
      if (current !== navigation) return;
      $('#viewRoot').innerHTML = `<div class="m-empty"><p role="alert">${esc(error.message)}</p><button class="m-btn" id="retryPage">Try again</button></div>`;
      $('#retryPage').onclick = () => goTab(tab, true);
    }
  }

  function updateNavCounts() {
    const manualCount = state.summary.human;
    const inboxBtn = $('[data-nav="inbox"]');
    if (inboxBtn) inboxBtn.innerHTML = `${ICON.inbox}<span>Inbox</span>${manualCount ? `<span class="m-nav-count">${manualCount}</span>` : ''}`;
  }

  function renderView() {
    updateNavCounts();
    const root = $('#viewRoot');
    if (!root) return;
    if (state.tab === 'today') root.innerHTML = viewToday();
    else if (state.tab === 'inbox') root.innerHTML = viewInbox();
    else if (state.tab === 'catalogue') root.innerHTML = viewCatalogue();
    else if (state.tab === 'ai') root.innerHTML = viewAiDocs();
    else if (state.tab === 'instagram') root.innerHTML = viewInstagram();
    else if (state.tab === 'settings') root.innerHTML = viewSettings();
    bindView();
  }

  function accessBar() {
    const a = state.access;
    if (!a?.plan) return '';
    const label = a.plan === 'trial' ? '7-day trial' : 'Monthly plan';
    const fmt = (v) => new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(v)) + ' IST';
    const msg = {
      awaiting_instagram: 'Starts when Instagram messaging is enabled',
      scheduled: a.starts_at ? `Starts ${fmt(a.starts_at)}` : '',
      active: a.ends_at ? `Active until ${fmt(a.ends_at)}` : '',
      expired: 'Expired — replies paused',
    }[a.status] || '';
    return `<div class="m-notice"><strong>${label}</strong><span class="${a.status === 'expired' ? 'st red' : 'muted'}">${esc(msg)}</span></div>`;
  }

  // ---------------------------------------------------------------------------
  // 1. TODAY — Daily Action Command Desk
  // ---------------------------------------------------------------------------
  function viewToday() {
    const convos = state.recent;
    const lowProds = state.low_stock;
    const { conversations, human, active, products, low } = state.summary;
    const autoConvos = conversations - human;
    const autoPct = conversations ? Math.round((autoConvos / conversations) * 100) : 0;
    const autoOn = Boolean(state.automation?.automation_enabled);
    const automationLive = autoOn && state.access?.allows_automation !== false && state.accounts.some((account) => account.webhook_subscribed);
    const handle = state.accounts[0]?.username;
    const welcomeName = handle ? `@${handle}` : state.client?.name || 'Meridin';
    const queue = convos.filter((c) => {
      if (state.queueFilter === 'manual') return c.automation_enabled === false;
      if (state.queueFilter === 'auto') return c.automation_enabled !== false;
      return true;
    }).slice(0, 8);

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Welcome back, ${esc(welcomeName)} <span class="st ${automationLive ? 'green' : 'amber'}" style="font-size:12.5px">· ${automationLive ? 'Auto-reply live' : autoOn && !state.accounts.some((account) => account.webhook_subscribed) ? 'Messaging pending' : 'Paused'}</span></h1>
        <div class="m-page-actions">
          <div style="display:flex;align-items:center;gap:8px;padding:0 10px;height:34px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface)">
            <span class="small" style="font-weight:600;color:var(--ink-2)">DM automation</span>
            <button type="button" class="m-switch ${autoOn ? 'on' : ''}" id="quickAutoSwitch" role="switch" aria-label="DM automation" aria-checked="${autoOn}" ${state.access?.allows_automation === false ? 'disabled' : ''}><span></span></button>
          </div>
          <button type="button" class="m-btn" data-act="go-inbox">Inbox</button>
          <button type="button" class="m-btn primary" data-act="new-product">${ICON.plus}<span>Add product</span></button>
        </div>
      </div>
      ${accessBar()}

      <div class="m-metric-strip">
        <button type="button" class="m-metric accent" data-act="go-inbox">
          <span class="m-metric-label">Automation mode</span>
          <span class="m-metric-val">${autoPct}%</span>
          <span class="m-metric-sub">${autoConvos} of ${conversations} chats</span>
        </button>
        <button type="button" class="m-metric" data-act="go-inbox-manual">
          <span class="m-metric-label">Human queue</span>
          <span class="m-metric-val" style="color:${human ? 'var(--amber)' : 'var(--ink)'}">${human}</span>
          <span class="m-metric-sub">Needs reply</span>
        </button>
        <button type="button" class="m-metric" data-act="go-cat">
          <span class="m-metric-label">Active catalogue</span>
          <span class="m-metric-val">${active}</span>
          <span class="m-metric-sub">${products} total SKUs</span>
        </button>
        <button type="button" class="m-metric" data-act="go-cat-low">
          <span class="m-metric-label">Low stock</span>
          <span class="m-metric-val" style="color:${low ? 'var(--red)' : 'var(--ink)'}">${low}</span>
          <span class="m-metric-sub">5 or fewer units</span>
        </button>
      </div>

      <div class="m-split-main">
        <section class="m-panel">
          <div class="m-panel-head">
            <h2>Recent DMs</h2>
            <div class="m-seg">
              <button type="button" data-qfilter="all" class="${state.queueFilter === 'all' ? 'active' : ''}">All</button>
              <button type="button" data-qfilter="manual" class="${state.queueFilter === 'manual' ? 'active' : ''}">Human</button>
              <button type="button" data-qfilter="auto" class="${state.queueFilter === 'auto' ? 'active' : ''}">Auto</button>
            </div>
          </div>
          ${queue.length ? queue.map((c) => {
            const manual = c.automation_enabled === false;
            return `<div class="m-queue-row">
              <span class="m-avatar ${manual ? '' : 'solid'}">${esc(initials(senderName(c)))}</span>
              <div class="m-queue-info" data-open-chat="${esc(c.id)}">
                <div style="display:flex;align-items:center;gap:8px">
                  <strong class="truncate">${esc(senderName(c))}</strong>
                  <span class="st ${manual ? 'amber' : 'green'} tiny">${modeLabel(c)}</span>
                </div>
                <div class="tiny muted truncate">${c.needs_human ? 'Needs your reply' : c.context?.product_id ? 'Product inquiry' : 'Instagram DM'}${c.updated_at ? ' · ' + esc(fmtTime(c.updated_at)) : ''}</div>
              </div>
              <div class="m-queue-actions">
                ${manual
                  ? `<button type="button" class="m-btn good xs" data-qresume="${esc(c.id)}">Resume AI</button>`
                  : `<button type="button" class="m-btn xs" data-qtake="${esc(c.id)}">Take over</button>`}
                <button type="button" class="m-btn soft xs" data-open-chat="${esc(c.id)}">Reply</button>
              </div>
            </div>`;
          }).join('') : '<div class="m-empty">No conversations in this queue.</div>'}
        </section>

        <div class="m-stack">
          <section class="m-panel">
            <div class="m-panel-head">
              <h3>Low stock watchlist</h3>
              <button type="button" class="m-btn ghost xs" data-act="go-cat-low">View all</button>
            </div>
            ${lowProds.length ? lowProds.slice(0, 5).map((p) => `<div class="m-queue-row" style="padding:9px 14px">
              ${imgThumb(p.image_url, p.name)}
              <div class="m-queue-info" data-edit-prod="${esc(p.id)}">
                <div class="small truncate" style="font-weight:600">${esc(p.name)}</div>
                <div class="tiny ${Number(p.quantity || 0) === 0 ? 'st red' : 'st amber'}">${Number(p.quantity || 0)} left · ${inr(p.sale_price || p.price)}</div>
              </div>
              <button type="button" class="m-btn soft xs" data-restock="${esc(p.id)}">${p.has_variants ? 'Edit stock' : '+10'}</button>
            </div>`).join('') : '<div class="m-empty" style="padding:20px">All active items stocked.</div>'}
          </section>

          <section class="m-panel">
            <div class="m-panel-head"><h3>Automation pulse</h3><button type="button" class="m-btn ghost xs" data-act="go-settings">Configure</button></div>
            <div class="m-panel-body m-stack" style="gap:10px">
              <div class="m-chart-row">
                <span class="muted">Automation mode</span>
                <div class="m-bar"><span style="width:${autoPct}%"></span></div>
                <span class="num" style="text-align:right;font-weight:700">${autoPct}%</span>
              </div>
              <dl class="m-kv" style="margin:4px 0 0;padding-top:10px;border-top:1px solid var(--line)">
                <div><dt>LLM fallback</dt><dd>${state.automation?.llm_available === false ? 'Unavailable' : state.automation?.llm_enabled ? 'Enabled' : 'Off'}</dd></div>
                <div><dt>Instagram</dt><dd>${state.accounts[0] ? '@' + esc(state.accounts[0].username) : 'Not connected'}</dd></div>
                <div><dt>Location</dt><dd class="truncate" style="max-width:150px">${esc(state.business?.location || '—')}</dd></div>
              </dl>
            </div>
          </section>
        </div>
      </div>`;
  }

  // ---------------------------------------------------------------------------
  // 2. INBOX — 3-Pane Daily CRM Desk
  // ---------------------------------------------------------------------------
  function modeLabel(row) {
    if (row.handover_mode === 'smart') return 'Smart';
    return row.automation_enabled === false ? 'Human only' : 'AI';
  }

  function viewInbox() {
    const q = state.inboxQuery.trim().toLowerCase();
    const list = state.conversations.filter((c) => {
      if (state.inboxFilter === 'manual' && c.automation_enabled !== false) return false;
      if (state.inboxFilter === 'auto' && c.automation_enabled === false) return false;
      if (q && !senderName(c).toLowerCase().includes(q)) return false;
      return true;
    });
    const sel = list.find((c) => c.id === state.selectedConvoId) || list[0] || null;
    state.selectedConvoId = sel?.id || null;
    const linked = sel?.context?.product_id ? state.linkedProducts.get(sel.context.product_id) : null;
    const isManual = sel && sel.automation_enabled === false;

    return `<div class="m-inbox ${sel && state.mobileChatOpen ? 'show-chat' : ''}">
      <aside class="m-inbox-list">
        <div class="m-inbox-list-head">
          <div style="display:flex;align-items:center;justify-content:space-between">
            <strong style="font-size:13.5px">Inbox (${state.conversations.length})</strong>
            <button type="button" class="m-btn ghost icon xs" id="refreshInbox" title="Refresh" aria-label="Refresh">${ICON.refresh}</button>
          </div>
          <div class="m-search">${ICON.search}<input class="m-input" id="inboxSearch" value="${esc(state.inboxQuery)}" placeholder="Search handle"></div>
          <div class="m-seg" style="width:100%">
            ${[['all', 'All'], ['manual', 'Human'], ['auto', 'Auto']].map(([k, l]) => `<button type="button" style="flex:1" data-ifilter="${k}" class="${state.inboxFilter === k ? 'active' : ''}">${l}</button>`).join('')}
          </div>
        </div>
        <div class="m-inbox-scroll">
          ${list.length ? list.map((c) => {
            const m = c.automation_enabled === false;
            return `<button type="button" class="m-thread-item ${sel?.id === c.id ? 'selected' : ''}" data-pick-convo="${esc(c.id)}">
              <span class="m-avatar ${m ? '' : 'solid'}">${esc(initials(senderName(c)))}</span>
              <div style="flex:1;min-width:0">
                <div style="display:flex;justify-content:space-between;gap:6px">
                  <strong class="small truncate" data-sender-name="${esc(c.id)}">${esc(senderName(c))}</strong>
                  <span class="tiny st ${m ? 'amber' : 'green'}">${modeLabel(c)}</span>
                </div>
                <div class="tiny muted truncate">${c.needs_human ? 'Needs your reply' : c.context?.product_id ? 'Product inquiry' : 'DM'}${c.updated_at ? ' · ' + esc(fmtTime(c.updated_at)) : ''}</div>
              </div>
            </button>`;
          }).join('') : '<div class="m-empty">No matching chats.</div>'}
        </div>
      </aside>

      <section class="m-chat">
        ${sel ? `
          <div class="m-chat-head">
            <div style="display:flex;align-items:center;gap:10px;min-width:0">
              <button type="button" class="m-btn ghost icon xs m-inbox-back" id="chatBack" aria-label="Back">${ICON.back}</button>
              <span class="m-avatar ${isManual ? '' : 'solid'}">${esc(initials(senderName(sel)))}</span>
              <div style="min-width:0">
                <strong class="small truncate" data-sender-name="${esc(sel.id)}" style="display:block">${esc(senderName(sel))}</strong>
                <span class="tiny st ${isManual ? 'amber' : 'green'}">${sel.needs_human ? 'Needs your reply' : modeLabel(sel)}</span>
              </div>
            </div>
            <div class="m-handover">
              <select class="m-select" id="threadMode" aria-label="Conversation mode">
                <option value="ai" ${!isManual ? 'selected' : ''}>AI Active</option>
                <option value="smart" ${sel.handover_mode === 'smart' ? 'selected' : ''}>Smart Handover</option>
                <option value="human" ${isManual && sel.handover_mode !== 'smart' ? 'selected' : ''}>Human Only</option>
              </select>
              ${sel.handover_mode === 'smart' ? `<select class="m-select" id="resumeDelay" aria-label="Resume full automation after">
                ${[5, 15, 30, 0].map((n) => `<option value="${n}" ${n === (sel.handover_minutes ?? 15) ? 'selected' : ''}>${n ? 'Resume in ' + n + ' min' : 'Manual resume'}</option>`).join('')}
              </select>` : ''}
            </div>
          </div>
          <div class="m-chat-msgs" id="chatMsgs"><div class="m-empty">Loading messages…</div></div>
          <form class="m-chat-compose" id="chatForm">
            <textarea id="chatInput" rows="1" placeholder="Write a reply… (Enter to send)" required></textarea>
            <button type="submit" class="m-btn primary">${ICON.send}<span>Send</span></button>
          </form>
        ` : '<div class="m-empty" style="margin:auto">Select a conversation</div>'}
      </section>

      <aside class="m-inspector">
        ${sel ? `
          <div>
            <div style="display:flex;align-items:center;gap:10px;margin-bottom:12px">
              <span class="m-avatar solid" style="width:36px;height:36px;font-size:14px">${esc(initials(senderName(sel)))}</span>
              <div style="min-width:0"><strong class="truncate" data-sender-name="${esc(sel.id)}" style="display:block">${esc(senderName(sel))}</strong><span class="tiny muted">${esc(sel.status || 'open')}</span></div>
            </div>
            <dl class="m-kv">
              <div><dt>Mode</dt><dd>${modeLabel(sel)}</dd></div>
              <div><dt>Updated</dt><dd>${esc(fmtTime(sel.updated_at) || '—')}</dd></div>
            </dl>
          </div>
          <div style="padding-top:12px;border-top:1px solid var(--line)">
            <div class="tiny muted" style="font-weight:700;margin-bottom:8px">Referenced product</div>
            ${linked ? `<div style="border:1px solid var(--line);border-radius:10px;overflow:hidden">
              <div class="m-prod-img" style="aspect-ratio:16/10">${imgThumb(linked.image_url, linked.name, 'card')}</div>
              <div style="padding:10px">
                <strong class="small" style="display:block">${esc(linked.name)}</strong>
                <div class="small num" style="margin-top:3px;font-weight:700">${inr(linked.sale_price || linked.price)} <span class="tiny muted" style="font-weight:500">· ${Number(linked.quantity || 0)} left</span></div>
                <button type="button" class="m-btn soft xs" style="width:100%;margin-top:8px" data-edit-prod="${esc(linked.id)}">Open product</button>
              </div>
            </div>` : sel.context?.product_id ? '<div class="tiny muted">Linked product details unavailable.</div>' : '<div class="tiny muted">No product linked yet.</div>'}
          </div>
        ` : '<div class="tiny muted">No chat selected.</div>'}
      </aside>
    </div>`;
  }

  async function fetchMessages(id, {older = false, force = false, background = false} = {}) {
    const box = $('#chatMsgs');
    if (!box) return;
    try {
      let history = historyCache.get(id);
      if (!history || older || force || history.expires < Date.now()) {
        const params = new URLSearchParams({limit: 30});
        if (older && history?.messages.length) params.set('before', history.messages[0].id);
        const page = await api('/api/conversations/' + encodeURIComponent(id) + '/messages?' + params);
        if (background && historyCache.get(id) !== history) return;
        const firstIndex = background && history ? history.messages.findIndex(row => row.id === page[0]?.id) : -1;
        const messages = older && history ? [...page, ...history.messages]
          : firstIndex > 0 ? [...history.messages.slice(0, firstIndex), ...page] : page;
        const more = firstIndex > 0 ? history.more : page.length === 30;
        if (background && history && JSON.stringify(messages) === JSON.stringify(history.messages)) {
          history.expires = Date.now() + 30000;
          return;
        }
        history = {messages, more, expires: Date.now() + 30000};
      }
      if (!box.isConnected || state.selectedConvoId !== id) return;
      historyCache.delete(id);
      historyCache.set(id, history);
      if (historyCache.size > 15) historyCache.delete(historyCache.keys().next().value);
      const previousHeight = box.scrollHeight;
      const previousTop = box.scrollTop;
      box.innerHTML = (history.more ? '<button class="m-btn history-older" data-load-older>Load older messages</button>' : '') + (history.messages.map(message => {
        const incoming = message.direction === 'inbound';
        const human = message.sender_id === 'human';
        const author = incoming ? 'Customer' : human ? 'You' : 'Meridin';
        const time = message.created_at ? ' · ' + esc(fmtTime(message.created_at)) : '';
        const body = message.text === '[instagram_attachment:image]' ? 'Photo' : message.text;
        let delivery = '';
        if (!incoming && message.delivery_status === 'cancelled') {
          delivery = '<small>Cancelled · ' + esc(message.delivery_error || 'Conversation ownership changed.') + '</small>';
        } else if (!incoming && message.delivery_status === 'failed') {
          delivery = '<small>Delivery failed · ' + esc(message.delivery_error || 'Check Instagram before resending.') + '</small>';
        } else if (!incoming && ['pending', 'sending'].includes(message.delivery_status)) {
          delivery = '<small>Delivery pending</small>';
        }
        const sent = !incoming && message.delivery_status === 'sent' ? ' · Sent' : '';
        return `<div class="m-msg ${incoming ? 'in' : human ? 'human' : 'auto'}">${esc(body)}<small>${author}${time}${sent}</small>${delivery}</div>`;
      }).join('') || '<div class="m-empty">No messages yet.</div>');
      const nearBottom = previousHeight - previousTop - box.clientHeight < 48;
      box.scrollTop = older ? previousTop + box.scrollHeight - previousHeight
        : background && !nearBottom ? previousTop : box.scrollHeight;
      const button = box.querySelector('[data-load-older]');
      if (button) button.onclick = () => {
        button.disabled = true;
        button.textContent = 'Loading…';
        fetchMessages(id, {older: true});
      };
    } catch (error) {
      if (background || !box.isConnected || state.selectedConvoId !== id) return;
      const button = box.querySelector('[data-load-older]');
      if (older && button) {
        button.disabled = false;
        button.textContent = 'Retry older messages';
        toast(error.message);
      } else {
        box.innerHTML = `<div role="alert" class="m-error">Could not load messages. ${esc(error.message)}</div><button class="m-btn" data-history-retry>Try again</button>`;
        box.querySelector('[data-history-retry]').onclick = () => fetchMessages(id, {force: true});
      }
    }
  }

  async function syncReplyMode(id) {
    const row = state.conversations.find((item) => item.id === id);
    const mode = row?.handover_mode === 'human' ? 'human' : 'smart';
    updateConversationMode(id, false, 'human', {handover_mode: mode, needs_human: false});
    historyCache.delete(id);
    if (state.tab === 'inbox' && state.selectedConvoId === id) renderView();
  }

  // ---------------------------------------------------------------------------
  // 3. CATALOGUE — Grid Gallery & High-Density Ledger with Inline Stock Stepper
  // ---------------------------------------------------------------------------
  function getFilteredProducts() {
    const q = state.catQuery.trim().toLowerCase();
    return state.products.filter((p) => {
      if (state.catFilter === 'active' && p.active === false) return false;
      if (state.catFilter === 'paused' && p.active !== false) return false;
      if (state.catFilter === 'low' && (p.active === false || Number(p.quantity || 0) <= 0 || Number(p.quantity || 0) > 5)) return false;
      if (!q) return true;
      return `${p.name} ${p.sku || ''} ${p.category || ''} ${p.subcategory || ''} ${p.department || ''}`.toLowerCase().includes(q);
    });
  }

  function viewCatalogue() {
    const list = getFilteredProducts();
    const pageSize = state.catView === 'grid' ? 16 : 25;
    const pages = Math.max(1, Math.ceil(list.length / pageSize));
    state.catPage = Math.min(Math.max(1, state.catPage), pages);
    const slice = list.slice((state.catPage - 1) * pageSize, state.catPage * pageSize);

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Catalogue <span class="muted small num">${list.length}</span></h1>
        <div class="m-page-actions">
          <button type="button" class="m-btn" id="reindexBtn">Reindex search</button>
          <button type="button" class="m-btn primary" data-act="new-product">${ICON.plus}<span>Add product</span></button>
        </div>
      </div>

      <section class="m-panel">
        <div class="m-panel-head" style="flex-wrap:wrap">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;flex:1;min-width:220px">
            <div class="m-search" style="width:min(300px,100%)">${ICON.search}<input class="m-input" id="catSearch" value="${esc(state.catQuery)}" placeholder="Search title, SKU, category"></div>
            <div class="m-seg">
              ${[['all', 'All'], ['active', 'Active'], ['paused', 'Paused'], ['low', 'Low stock']].map(([k, l]) => `<button type="button" data-cfilter="${k}" class="${state.catFilter === k ? 'active' : ''}">${l}</button>`).join('')}
            </div>
          </div>
          <div class="m-seg" aria-label="View mode">
            <button type="button" data-cview="grid" class="${state.catView === 'grid' ? 'active' : ''}" title="Grid view">${ICON.grid}</button>
            <button type="button" data-cview="list" class="${state.catView === 'list' ? 'active' : ''}" title="Table view">${ICON.list}</button>
          </div>
        </div>

        ${!slice.length ? '<div class="m-empty">No products match your filter.</div>' : state.catView === 'grid' ? `
          <div class="m-prod-grid">
            ${slice.map((p) => {
              const qty = Number(p.quantity || 0);
              const pct = Math.min(100, Math.round((qty / 25) * 100));
              const active = p.active !== false;
              return `<article class="m-prod-card">
                <div class="m-prod-img" style="cursor:pointer" data-edit-prod="${esc(p.id)}">${imgThumb(p.image_url, p.name, 'card')}</div>
                <div class="m-prod-body">
                  <div class="m-prod-title truncate" style="cursor:pointer" data-edit-prod="${esc(p.id)}">${esc(p.name)}</div>
                  <div class="tiny muted truncate">${esc(p.sku || 'No SKU')} · ${esc(p.category || 'Uncategorised')}</div>
                  <div class="m-prod-price">${p.sale_price ? `${inr(p.sale_price)}<s>${inr(p.price)}</s>` : inr(p.price)}</div>
                  <div style="display:flex;align-items:center;gap:8px;margin-top:2px">
                    <div class="m-bar ${qty === 0 ? 'red' : qty <= 5 ? 'amber' : 'green'}"><span style="width:${pct}%"></span></div>
                    <span class="tiny num" style="font-weight:700;color:${qty <= 5 ? 'var(--red)' : 'var(--muted)'}">${qty}</span>
                  </div>
                </div>
                <div class="m-prod-foot">
                  <button type="button" class="m-switch ${active ? 'on' : ''}" data-toggle-prod="${esc(p.id)}" aria-label="Toggle ${esc(p.name)} active" role="switch" aria-checked="${active}"><span></span></button>
                  <div style="display:flex;gap:4px">
                    <button type="button" class="m-btn xs" data-step-qty="-1" data-pid="${esc(p.id)}">−</button>
                    <button type="button" class="m-btn xs" data-step-qty="1" data-pid="${esc(p.id)}">+</button>
                    <button type="button" class="m-btn soft xs" data-edit-prod="${esc(p.id)}">Edit</button>
                  </div>
                </div>
              </article>`;
            }).join('')}
          </div>
        ` : `
          <div class="m-table-wrap">
            <table class="m-table">
              <thead><tr><th>Product</th><th>SKU</th><th class="r">Price</th><th class="r">Stock</th><th>Status</th><th></th></tr></thead>
              <tbody>
                ${slice.map((p) => {
                  const qty = Number(p.quantity || 0);
                  const active = p.active !== false;
                  return `<tr>
                    <td><div style="display:flex;align-items:center;gap:10px;min-width:200px">${imgThumb(p.image_url, p.name)}<div style="min-width:0"><strong class="truncate" style="display:block">${esc(p.name)}</strong><span class="tiny muted">${esc([p.department, p.category].filter(Boolean).join(' / ') || '—')}</span></div></div></td>
                    <td class="mono tiny muted">${esc(p.sku || '—')}</td>
                    <td class="r">${p.sale_price ? `<strong>${inr(p.sale_price)}</strong> <s class="tiny muted">${inr(p.price)}</s>` : `<strong>${inr(p.price)}</strong>`}</td>
                    <td class="r">
                      <div class="m-stepper">
                        <button type="button" data-step-qty="-1" data-pid="${esc(p.id)}" aria-label="Decrease">−</button>
                        <span>${qty}</span>
                        <button type="button" data-step-qty="1" data-pid="${esc(p.id)}" aria-label="Increase">+</button>
                      </div>
                    </td>
                    <td><button type="button" class="m-btn ghost xs" data-toggle-prod="${esc(p.id)}"><span class="st ${active ? 'green' : 'red'}">${active ? 'Active' : 'Paused'}</span></button></td>
                    <td class="r"><button type="button" class="m-btn soft xs" data-edit-prod="${esc(p.id)}">Edit</button></td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>
        `}

        ${pages > 1 ? `<div class="m-panel-head" style="border-top:1px solid var(--line);border-bottom:0;justify-content:flex-end">
          <button type="button" class="m-btn xs" data-cpage="-1" ${state.catPage <= 1 ? 'disabled' : ''}>Prev</button>
          <span class="tiny muted num">Page ${state.catPage} / ${pages}</span>
          <button type="button" class="m-btn xs" data-cpage="1" ${state.catPage >= pages ? 'disabled' : ''}>Next</button>
        </div>` : ''}
      </section>`;
  }

  // ---------------------------------------------------------------------------
  // 4. AI & DOCS — Unified Quality + Knowledge Base Studio
  // ---------------------------------------------------------------------------
  function viewAiDocs() {
    const sub = state.aiSubTab;
    return `
      <div class="m-page-bar">
        <div style="display:flex;align-items:center;gap:14px">
          <h1 class="m-page-title">AI &amp; Docs</h1>
          <div class="m-seg">
            <button type="button" data-aisub="quality" class="${sub === 'quality' ? 'active' : ''}">AI Quality</button>
            <button type="button" data-aisub="docs" class="${sub === 'docs' ? 'active' : ''}">Knowledge (${state.knowledgeDocs.length})</button>
          </div>
        </div>
        <button type="button" class="m-btn" id="refreshAiBtn">${ICON.refresh}<span>Refresh</span></button>
      </div>
      <div id="aiPanel">${sub === 'quality' ? viewAiQuality() : viewKnowledge()}</div>`;
  }

  function viewAiQuality() {
    const a = state.aiAnalytics || {};
    const q = a.reviewed_quality || {};
    const proc = a.summary?.message_processed || {};
    const usage = a.usage?.monthly || {};
    const intents = a.intents || [];
    const maxIntent = Math.max(1, ...intents.map((i) => Number(i.count || 0)));
    const acc = q.intent_accuracy == null ? '—' : `${Math.round(q.intent_accuracy * 100)}%`;

    return `
      <div class="m-metric-strip">
        <div class="m-metric accent"><span class="m-metric-label">Reviewed accuracy</span><span class="m-metric-val">${acc}</span><span class="m-metric-sub">${q.reviewed || 0} reviewed</span></div>
        <div class="m-metric"><span class="m-metric-label">Processed (30d)</span><span class="m-metric-val">${Number(proc.count || 0)}</span><span class="m-metric-sub">Messages</span></div>
        <div class="m-metric"><span class="m-metric-label">Avg latency</span><span class="m-metric-val">${Math.round(proc.avg_response_latency_ms || 0)} ms</span><span class="m-metric-sub">Response speed</span></div>
        <div class="m-metric"><span class="m-metric-label">LLM tokens (mo)</span><span class="m-metric-val">${Number(usage.llm_total_tokens || 0).toLocaleString('en-IN')}</span><span class="m-metric-sub">${usage.llm_requests || 0} requests</span></div>
      </div>

      <div class="m-split-main">
        <section class="m-panel">
          <div class="m-panel-head"><h2>Review queue</h2><span class="tiny muted">${state.aiEvaluations.length} events</span></div>
          ${state.aiEvaluations.length ? state.aiEvaluations.map((ev) => `<div style="padding:12px 16px;border-bottom:1px solid var(--line)">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
              <span class="tiny muted mono">${esc(ev.intent || 'unknown')} · ${Math.round(Number(ev.confidence || 0) * 100)}%</span>
              <span class="tiny muted">${esc(fmtTime(ev.created_at))}</span>
            </div>
            <div class="small"><strong>In:</strong> ${esc(ev.customer_text || '')}</div>
            <div class="small" style="margin-top:3px;color:var(--ink-2)"><strong>Out:</strong> ${esc(ev.reply_text || '')}</div>
            <div style="display:flex;align-items:center;gap:8px;margin-top:8px">
              <span class="tiny st ${ev.intent_correct === true ? 'green' : ev.intent_correct === false ? 'red' : ''}">${ev.intent_correct === true ? 'Correct' : ev.intent_correct === false ? 'Incorrect' : 'Unreviewed'}</span>
              <button type="button" class="m-btn good xs" data-rev="${esc(ev.id)}" data-val="true">${ICON.check}<span>Correct</span></button>
              <button type="button" class="m-btn bad xs" data-rev="${esc(ev.id)}" data-val="false">Incorrect</button>
            </div>
          </div>`).join('') : '<div class="m-empty">No evaluation events yet.</div>'}
        </section>

        <section class="m-panel">
          <div class="m-panel-head"><h3>Intent distribution</h3></div>
          <div class="m-panel-body m-stack" style="gap:10px">
            ${intents.length ? intents.map((i) => `<div class="m-chart-row">
              <span class="truncate" style="font-weight:600">${esc(i.intent || 'unknown')}</span>
              <div class="m-bar"><span style="width:${Math.round((Number(i.count || 0) / maxIntent) * 100)}%"></span></div>
              <span class="num muted" style="text-align:right">${Number(i.count || 0)}</span>
            </div>`).join('') : '<div class="tiny muted">No intent data yet.</div>'}
          </div>
        </section>
      </div>`;
  }

  function viewKnowledge() {
    const editing = state.knowledgeDocs.find((d) => d.id === state.editingDocId) || null;
    const q = state.knowQuery.trim().toLowerCase();
    const docs = state.knowledgeDocs.filter((d) => {
      if (state.knowFilter !== 'all' && d.category !== state.knowFilter) return false;
      if (!q) return true;
      return `${d.title} ${d.content} ${(d.tags || []).join(' ')}`.toLowerCase().includes(q);
    });
    const cats = ['all', 'faq', 'delivery', 'returns', 'exchange', 'payment', 'sizing', 'business'];

    return `<div class="m-split-main m-knowledge-layout">
      <section class="m-panel">
        <div class="m-panel-head" style="flex-wrap:wrap">
          <div class="m-search" style="width:220px">${ICON.search}<input class="m-input" id="knowSearch" value="${esc(state.knowQuery)}" placeholder="Search policies"></div>
          <div class="m-seg" style="overflow-x:auto">
            ${cats.map((c) => `<button type="button" data-kfilter="${c}" class="${state.knowFilter === c ? 'active' : ''}">${c === 'all' ? 'All' : c[0].toUpperCase() + c.slice(1)}</button>`).join('')}
          </div>
        </div>
        ${docs.length ? docs.map((d) => `<div style="padding:12px 16px;border-bottom:1px solid var(--line)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px">
            <strong class="small">${esc(d.title)}</strong>
            <div style="display:flex;gap:6px">
              <button type="button" class="m-btn soft xs" data-edit-doc="${esc(d.id)}">Edit</button>
              <button type="button" class="m-btn bad xs" data-del-doc="${esc(d.id)}">Delete</button>
            </div>
          </div>
          <div class="tiny st purple" style="margin:3px 0 6px">${esc(d.category)}${(d.tags || []).length ? ` · ${esc(d.tags.join(', '))}` : ''}</div>
          <p class="small muted" style="margin:0;white-space:pre-wrap">${esc(d.content)}</p>
        </div>`).join('') : '<div class="m-empty">No matching documents.</div>'}
      </section>

      <section class="m-panel">
        <div class="m-panel-head">
          <h3>${editing ? 'Edit document' : 'New document'}</h3>
          ${editing ? '<button type="button" class="m-btn ghost xs" id="cancelEditDoc">Cancel</button>' : ''}
        </div>
        <form class="m-panel-body m-stack" style="gap:10px" id="docForm">
          <div class="m-field"><label>Title</label><input class="m-input" name="title" required maxlength="200" value="${esc(editing?.title || '')}" placeholder="Return policy"></div>
          <div class="m-field"><label>Category</label><select class="m-select" name="category">
            ${cats.slice(1).map((c) => `<option value="${c}" ${editing?.category === c ? 'selected' : ''}>${c[0].toUpperCase() + c.slice(1)}</option>`).join('')}
          </select></div>
          <div class="m-field"><label>Tags</label><input class="m-input" name="tags_text" value="${esc((editing?.tags || []).join(', '))}" placeholder="return, exchange, 7 days"></div>
          <div class="m-field"><label>Answer / policy</label><textarea class="m-textarea" name="content" required rows="6" maxlength="12000" placeholder="Approved answer">${esc(editing?.content || '')}</textarea></div>
          <button type="submit" class="m-btn primary">${editing ? 'Update document' : 'Save document'}</button>
        </form>
      </section>
    </div>`;
  }

  // ---------------------------------------------------------------------------
  // 5. INSTAGRAM — Clean Channel Hub
  // ---------------------------------------------------------------------------
  function viewInstagram() {
    const acc = state.accounts[0];
    const cfg = state.metaConfig || {};
    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Instagram</h1>
        <div class="m-page-actions">
          ${acc && !acc.webhook_subscribed ? `<button type="button" class="m-btn primary" data-sub="${esc(acc.id)}">Enable messaging</button>` : ''}
          ${cfg.instagram_login_enabled ? `<button type="button" class="m-btn ${acc ? 'soft' : 'primary'}" id="igOAuthBtn">${acc ? 'Reconnect with Instagram' : 'Continue with Instagram'}</button>` : ''}
        </div>
      </div>
      ${accessBar()}

      <div class="m-metric-strip">
        <div class="m-metric ${acc ? 'accent' : ''}">
          <span class="m-metric-label">Connected account</span>
          <span class="m-metric-val" style="font-size:20px">${acc ? '@' + esc(acc.username) : 'Not connected'}</span>
          <span class="m-metric-sub">${acc?.webhook_subscribed ? 'Webhook active' : acc ? 'Setup pending' : 'Connect below'}</span>
        </div>
        <div class="m-metric">
          <span class="m-metric-label">Business login</span>
          <span class="m-metric-val" style="font-size:20px">${cfg.instagram_login_enabled ? 'Ready' : 'Off'}</span>
          <span class="m-metric-sub">OAuth integration</span>
        </div>
        <div class="m-metric">
          <span class="m-metric-label">Incoming DMs</span>
          <span class="m-metric-val" style="font-size:20px">${acc?.webhook_subscribed ? 'Subscribed' : 'Pending'}</span>
          <span class="m-metric-sub">Webhook status</span>
        </div>
      </div>

      <details class="m-panel m-advanced" ${state.advancedInstagram ? 'open' : ''}>
        <summary class="m-panel-head">Advanced setup</summary>
        <div class="m-panel-head">
          <div class="m-seg">
            <button type="button" data-igtab="meta" class="${state.igSubTab === 'meta' ? 'active' : ''}">Meta app config</button>
            <button type="button" data-igtab="creds" class="${state.igSubTab === 'creds' ? 'active' : ''}">API credentials</button>
            <button type="button" data-igtab="mapping" class="${state.igSubTab === 'mapping' ? 'active' : ''}">Product mapping</button>
          </div>
        </div>
        <div class="m-panel-body">
          ${state.igSubTab === 'meta' ? `
            <form id="metaCfgForm" class="m-form-grid">
              <div class="m-field"><label>App ID</label><input class="m-input" name="app_id" required value="${esc(cfg.app_id || '')}"></div>
              <div class="m-field"><label>App secret</label><input class="m-input" name="app_secret" type="password" placeholder="${cfg.app_secret_set ? 'Saved · blank to keep' : 'Paste secret'}" ${cfg.app_secret_set ? '' : 'required'}></div>
              <div class="m-field"><label>Verify token</label><input class="m-input" name="verify_token" type="password" placeholder="${cfg.verify_token_set ? 'Saved · blank to keep' : 'Choose verify token'}" ${cfg.verify_token_set ? '' : 'required'}></div>
              <div class="m-field"><label>Callback URL</label><div style="display:flex;gap:6px"><input class="m-input mono tiny" id="cbUrl" readonly value="${esc(cfg.webhook_url || '')}"><button type="button" class="m-btn" id="copyCbBtn">Copy</button></div></div>
              <div class="m-field full"><button type="submit" class="m-btn primary" style="align-self:flex-start">Save Meta config</button></div>
            </form>
          ` : state.igSubTab === 'mapping' ? `
            <form id="igMappingForm" class="m-form-grid">
              <div class="m-field"><label for="igMappingMedia">Instagram media ID</label><input class="m-input" id="igMappingMedia" name="instagram_media_id" required></div>
              <div class="m-field"><label for="igMappingPost">Instagram post ID (optional)</label><input class="m-input" id="igMappingPost" name="instagram_post_id"></div>
              <div class="m-field full"><label for="igMappingProduct">Product</label><select class="m-select" id="igMappingProduct" name="product_id" required>
                <option value="">Select product</option>
                ${state.products.map((product) => `<option value="${esc(product.id)}">${esc(product.name)}</option>`).join('')}
              </select></div>
              <div class="m-field full"><button type="submit" class="m-btn primary" style="align-self:flex-start">Save mapping</button></div>
            </form>
          ` : `
            <form id="igCredForm" class="m-form-grid">
              <div class="m-field"><label>Instagram User ID</label><input class="m-input" name="instagram_user_id" required value="${esc(acc?.instagram_user_id || '')}"></div>
              <div class="m-field"><label>Username (no @)</label><input class="m-input" name="username" required value="${esc(acc?.username || state.client?.instagram_username || '')}"></div>
              <div class="m-field full"><label>Access token</label><input class="m-input" name="access_token" type="password" placeholder="${acc ? 'Saved · blank to keep' : 'Paste access token'}" ${acc ? '' : 'required'}></div>
              <div class="m-field full"><button type="submit" class="m-btn primary" style="align-self:flex-start">Save credentials</button></div>
            </form>
          `}
        </div>
      </details>`;
  }

  // ---------------------------------------------------------------------------
  // 6. SETTINGS — Sectioned Preferences
  // ---------------------------------------------------------------------------
  function viewSettings() {
    const b = state.business || {};
    const a = state.automation || {};
    const opts = (arr, cur) => [...new Set([...arr, ...(cur ? [cur] : [])])].map((v) => `<option ${v === cur ? 'selected' : ''}>${esc(v)}</option>`).join('');

    return `
      <div class="m-page-bar">
        <h1 class="m-page-title">Settings</h1>
        <button type="button" class="m-btn primary" id="saveAllSettings">Save changes</button>
      </div>
      <div class="m-settings-grid">
        <div class="m-side-menu">
          <button type="button" data-stab="business" class="${state.settingsTab === 'business' ? 'active' : ''}">Business profile</button>
          <button type="button" data-stab="automation" class="${state.settingsTab === 'automation' ? 'active' : ''}">Automation &amp; AI</button>
          <button type="button" data-stab="access" class="${state.settingsTab === 'access' ? 'active' : ''}">Plan &amp; access</button>
        </div>
        <section class="m-panel">
          <div class="m-panel-body">
            <div ${state.settingsTab === 'business' ? '' : 'hidden'} class="m-form-grid">
              <div class="m-field"><label>Location</label><input class="m-input" id="sLoc" value="${esc(b.location || '')}"></div>
              <div class="m-field"><label>Business hours</label><input class="m-input" id="sHours" value="${esc(b.business_hours || '')}"></div>
              <div class="m-field"><label>Contact</label><input class="m-input" id="sContact" value="${esc(b.contact || '')}"></div>
              <div class="m-field"><label>Language</label><select class="m-select" id="sLang">${opts(['English', 'Malayalam', 'Manglish', 'English + Malayalam'], b.language || a.language)}</select></div>
              <div class="m-field full"><label>About business</label><textarea class="m-textarea" id="sInfo" rows="3">${esc(b.business_information || '')}</textarea></div>
              <div class="m-field full"><label>Delivery info</label><textarea class="m-textarea" id="sDeliv" rows="3">${esc(b.delivery_info || '')}</textarea></div>
            </div>
            <div ${state.settingsTab === 'automation' ? '' : 'hidden'} class="m-stack" style="gap:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:12px;border-bottom:1px solid var(--line)">
                <div><strong class="small">DM automation</strong><div class="tiny muted">Reply automatically to incoming DMs</div></div>
                <button type="button" class="m-switch ${a.automation_enabled ? 'on' : ''}" id="sAutoSw" role="switch" aria-label="DM automation" ${state.access?.allows_automation === false ? 'disabled' : ''} aria-checked="${Boolean(a.automation_enabled)}"><span></span></button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:12px;border-bottom:1px solid var(--line)">
                <div><strong class="small">AI model</strong><div class="tiny muted">${a.llm_available === false ? 'Server key not configured' : 'Use AI for fallback or full chat'}</div></div>
                <button type="button" class="m-switch ${a.llm_enabled && a.llm_available !== false ? 'on' : ''}" id="sLlmSw" role="switch" aria-label="AI model" ${a.llm_available === false ? 'disabled' : ''} aria-checked="${Boolean(a.llm_enabled)}"><span></span></button>
              </div>
              <div class="m-form-grid">
                <div class="m-field"><label>History mode</label><select class="m-select" id="sHist"><option value="recent" ${a.llm_history_mode === 'full' ? '' : 'selected'}>Recent · fallback</option><option value="full" ${a.llm_history_mode === 'full' ? 'selected' : ''}>Full chat history</option></select></div>
                <div class="m-field"><label>Tone</label><select class="m-select" id="sTone">${opts(['Friendly', 'Professional', 'Minimal', 'Warm', 'Casual'], a.tone || b.tone)}</select></div>
                <div class="m-field"><label>Confidence threshold</label><input class="m-input" id="sThresh" type="number" min="0" max="1" step="0.01" value="${esc(a.low_confidence_threshold ?? 0.65)}"></div>
              </div>
            </div>
            <div ${state.settingsTab === 'access' ? '' : 'hidden'}>
              ${accessBar() || '<div class="small muted">Active workspace access.</div>'}
              <dl class="m-kv" style="margin-top:8px">
                <div><dt>Plan</dt><dd>${esc(state.access?.plan || 'Standard')}</dd></div>
                <div><dt>Status</dt><dd>${esc(state.access?.status || 'active')}</dd></div>
              </dl>
            </div>
          </div>
        </section>
      </div>`;
  }

  // ---------------------------------------------------------------------------
  // Slide-Over Product Editor Drawer
  // ---------------------------------------------------------------------------
  let catalogueEditorRequest;
  let productEditorOpening = false;
  async function openProductEditor(productId = null, section = '') {
    if (productEditorOpening || $('#productEditor')) return;
    productEditorOpening = true;
    const opener = document.activeElement;
    let config, product;
    try {
      catalogueEditorRequest ??= api('/api/catalogue-config').catch((error) => {
        catalogueEditorRequest = null;
        throw error;
      });
      [config, product] = await Promise.all([
        catalogueEditorRequest,
        productId ? api(`/api/products/${encodeURIComponent(productId)}`) : null,
      ]);
    } finally {
      productEditorOpening = false;
    }

    const p = product || {};
    const taxonomy = config.taxonomy || window.MERIDIN_CLOTHING_TAXONOMY || {};
    const presets = config.variant_presets || window.MERIDIN_VARIANT_PRESETS || {};
    const savedPath = p.category_path?.length ? p.category_path : [p.department, p.category, p.subcategory, p.product_type].filter(Boolean);
    let path = [...savedPath];
    const optionEntries = Object.create(null);
    for (const variant of p.variants || []) {
      for (const [name, value] of Object.entries(variant.options || {})) {
        (optionEntries[name] ??= new Set()).add(value);
      }
    }
    const options = (p.variant_options?.length ? p.variant_options :
      Object.keys(optionEntries).length ? Object.entries(optionEntries).map(([name, values]) => ({name, values: [...values]})) : [
        ...(p.sizes?.length ? [{name: 'Size', values: p.sizes}] : []),
        ...(p.colors?.length ? [{name: 'Color', values: p.colors}] : []),
      ]).map(({name, values}) => ({name, values: [...values]}));
    const variantKey = (values) => JSON.stringify(Object.entries(values).sort(([left], [right]) => left.localeCompare(right)));
    const variants = new Map((p.variants || []).map((v) => [variantKey(v.options || {}), v]));
    const handle = (name) => name.normalize('NFKD').toUpperCase().replace(/[^A-Z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 18) || 'PRODUCT';
    const suffix = Math.random().toString(36).slice(2, 8).toUpperCase();
    let previewUrl;
    let busy = false;
    const workspaceTop = window.scrollY;
    const dialog = document.createElement('dialog');
    dialog.id = 'productEditor';
    dialog.className = 'm-product-editor';
    dialog.setAttribute('aria-labelledby', 'productEditorTitle');
    const control = (label, name, attrs = '') => `<label class="m-field">${esc(label)}<input class="m-input" name="${name}" ${attrs} value="${esc(p[name] ?? '')}"></label>`;
    const genders = [...new Set([...(presets['Target gender'] || []), p.target_gender].filter(Boolean))];
    dialog.innerHTML = `
      <header class="m-product-editor-head">
        <h2 id="productEditorTitle">${product ? 'Edit product' : 'Add product'}</h2>
        <button type="button" class="m-btn ghost icon" data-close-product aria-label="Close">${ICON.close}</button>
      </header>
      <form class="m-product-form" id="productForm">
        <div class="m-product-editor-scroll">
          <div class="m-product-editor-grid">
            <div class="m-stack">
              <section class="m-product-block">
                ${control('Title', 'name', 'required maxlength="200" autofocus')}
                <label class="m-field">Description<textarea class="m-textarea" name="description" rows="5">${esc(p.description || '')}</textarea></label>
                <label class="m-field">Target gender<select class="m-select" name="target_gender">
                  <option value="">Any</option>${genders.map((gender) => `<option ${gender === p.target_gender ? 'selected' : ''}>${esc(gender)}</option>`).join('')}
                </select></label>
              </section>
              <section class="m-product-block"><h3>Category</h3><div id="editorCategory" class="m-form-grid"></div>${control('Brand', 'brand')}</section>
              <section class="m-product-block">
                <h3>Media</h3>
                <label class="m-field">Product image<input class="m-input" type="file" name="image" accept="image/jpeg,image/png,image/webp"></label>
                <small class="muted">JPEG, PNG or WebP · up to 4 MB</small>
                <img class="m-editor-photo" id="editorPhoto" ${p.image_url ? `src="${esc(p.image_url)}"` : 'hidden'} alt="Product image preview">
              </section>
              <section class="m-product-block"><h3>Pricing</h3><div class="m-form-grid">
                ${control('Price (₹)', 'price', 'type="number" min="0" step="0.01" required')}
                ${control('Sale price (₹)', 'sale_price', 'type="number" min="0" step="0.01"')}
              </div></section>
              <section class="m-product-block"><h3>Inventory</h3><div class="m-form-grid">
                ${control('SKU · generated automatically', 'sku', 'readonly')}
                ${control('Available quantity', 'quantity', 'type="number" min="0" step="1"')}
              </div></section>
              <section class="m-product-block" id="editorVariants"><h3>Variants</h3>
                <p class="tiny muted" id="editorColorHint" hidden>Add the Color option so customers can find this item by color.</p>
                <div id="editorOptions" class="m-stack"></div>
                <div id="editorVariantRows" class="m-table-wrap"></div>
              </section>
            </div>
            <aside class="m-stack">
              <section class="m-product-block"><h3>Status</h3><label class="m-field">Catalogue visibility<select class="m-select" name="status">
                <option value="active" ${p.active !== false ? 'selected' : ''}>Active</option>
                <option value="draft" ${p.active === false ? 'selected' : ''}>Draft</option>
              </select></label></section>
              <section class="m-product-block"><h3>Organization</h3>${control('Product type (optional)', 'product_type_extra')}</section>
            </aside>
          </div>
        </div>
        <div class="m-editor-error" id="productEditorError" role="alert" hidden></div>
        <footer class="m-product-editor-foot">
          ${product && p.active !== false ? '<button type="button" class="m-btn bad" id="archiveProduct">Archive</button>' : ''}
          <div class="m-editor-actions">
            <button type="button" class="m-btn" data-close-product>Cancel</button>
            <button type="submit" class="m-btn primary">${product ? 'Save changes' : 'Save product'}</button>
          </div>
        </footer>
      </form>`;
    const form = $('#productForm', dialog);
    const body = $('.m-product-editor-scroll', dialog);
    const errorBox = $('#productEditorError', dialog);
    const nameInput = form.elements.namedItem('name');
    const skuInput = form.elements.namedItem('sku');
    function updateColorHint() {
      const title = nameInput.value.toLowerCase().split(/[^a-z]+/);
      const mentionsColor = (presets.Color || []).some(color => title.includes(color.toLowerCase()));
      $('#editorColorHint', dialog).hidden = !mentionsColor ||
        options.some(option => option.name.toLowerCase() === 'color' && option.values.length);
    }
    function showError(message) {
      errorBox.textContent = message;
      errorBox.hidden = !message;
    }
    function renderCategories(focusLevel) {
      const names = ['Department', 'Category', 'Subcategory', 'Product type'];
      let node = taxonomy, markup = '';
      for (let level = 0; node; level++) {
        const choices = Array.isArray(node) ? [...node] : Object.keys(node);
        if (path[level] && !choices.includes(path[level])) choices.unshift(path[level]);
        if (!choices.length) break;
        const label = names[level] || 'Subcategory';
        markup += `<label class="m-field">${label}<select class="m-select" data-category-level="${level}">
          <option value="">Choose ${label.toLowerCase()}</option>
          ${choices.map((choice) => `<option ${choice === path[level] ? 'selected' : ''}>${esc(choice)}</option>`).join('')}
        </select></label>`;
        if (!path[level]) break;
        node = !Array.isArray(node) && Object.hasOwn(node, path[level]) ? node[path[level]] : path[level + 1] ? [] : null;
      }
      const host = $('#editorCategory', dialog);
      host.innerHTML = markup || '<span class="muted">No categories configured.</span>';
      $$('[data-category-level]', host).forEach((select) => {
        select.onchange = () => {
          const level = Number(select.dataset.categoryLevel);
          path = path.slice(0, level);
          if (select.value) path.push(select.value);
          renderCategories(level);
        };
      });
      if (focusLevel !== undefined) $(`[data-category-level="${focusLevel}"]`, host)?.focus({preventScroll: true});
    }
    const validOptions = () => options.filter(({values}) => values.length);
    function combinations() {
      const selected = validOptions();
      return selected.length ? selected.reduce((rows, {name, values}) => {
        const next = [];
        for (const row of rows) {
          for (const value of values) {
            next.push({...row, [name]: value});
            if (next.length === 100) return next;
          }
        }
        return next;
      }, [{}]) : [];
    }
    function renderVariants() {
      updateColorHint();
      const rows = combinations();
      const host = $('#editorVariantRows', dialog);
      host.innerHTML = rows.length ? `<table class="m-table">
        <thead><tr><th>Variant</th><th>SKU</th><th>Price (₹)</th><th>Quantity</th></tr></thead>
        <tbody>${rows.map((combo) => {
          const key = variantKey(combo);
          const entry = variants.get(key) || {};
          const label = Object.values(combo).join(' / ');
          return `<tr data-variant-key="${esc(key)}"><td>${esc(label)}</td>
            <td><input class="m-input" aria-label="${esc(label)} SKU" data-variant="sku" value="${esc(entry.sku || '')}" placeholder="Auto SKU"></td>
            <td><input class="m-input" aria-label="${esc(label)} price" type="number" min="0" step="0.01" data-variant="price" value="${esc(entry.price ?? '')}"></td>
            <td><input class="m-input" aria-label="${esc(label)} quantity" type="number" min="0" step="1" data-variant="quantity" value="${esc(entry.quantity ?? 0)}"></td>
          </tr>`;
        }).join('')}</tbody>
      </table>` : '';
      host.oninput = ({target}) => {
        if (!target.dataset.variant) return;
        const key = target.closest('tr').dataset.variantKey;
        variants.set(key, {...variants.get(key), [target.dataset.variant]: target.value});
      };
    }
    function renderOptions() {
      const remaining = Object.keys(presets).filter((name) => name.toLowerCase() !== 'target gender' &&
        !options.some((option) => option.name.toLowerCase() === name.toLowerCase()));
      const host = $('#editorOptions', dialog);
      host.innerHTML = options.map(({name, values}, index) => `<fieldset class="m-variant-group">
        <legend>${esc(name)}</legend>
        <div class="m-check-grid">${[...new Set([...(Array.isArray(presets[name]) ? presets[name] : []), ...values])].map((value) =>
          `<label class="m-check-opt"><input type="checkbox" data-editor-value="${index}" value="${esc(value)}" ${values.includes(value) ? 'checked' : ''}>${esc(value)}</label>`).join('')}</div>
        <button type="button" class="m-btn ghost xs" data-remove-editor-option="${index}">Remove ${esc(name)}</button>
      </fieldset>`).join('') + (options.length < 3 && remaining.length ? `<div class="m-editor-option-add">
        <label class="m-field">Variant option<select class="m-select" id="editorOption"><option value="">Choose an option</option>
          ${remaining.map((name) => `<option>${esc(name)}</option>`).join('')}</select></label>
        <button type="button" class="m-btn" id="addEditorOption" disabled>Add option</button>
      </div>` : '');
      $$('[data-remove-editor-option]', host).forEach((button) => {
        button.onclick = () => {
          options.splice(Number(button.dataset.removeEditorOption), 1);
          renderOptions();
          renderVariants();
          $('#editorOption', host)?.focus({preventScroll: true});
        };
      });
      $$('[data-editor-value]', host).forEach((checkbox) => {
        checkbox.onchange = () => {
          const index = Number(checkbox.dataset.editorValue);
          options[index].values = $$(`[data-editor-value="${index}"]:checked`, host).map((input) => input.value);
          renderVariants();
        };
      });
      const add = $('#addEditorOption', host);
      const select = $('#editorOption', host);
      if (add) {
        select.onchange = () => { add.disabled = !select.value; };
        add.onclick = () => {
          if (!select.value) return;
          options.push({name: select.value, values: []});
          renderOptions();
          renderVariants();
          $(`[data-editor-value="${options.length - 1}"]`, host)?.focus({preventScroll: true});
        };
      }
    }
    nameInput.oninput = () => {
      if (!p.sku) skuInput.value = `MER-${handle(nameInput.value)}-${suffix}`;
      updateColorHint();
    };
    nameInput.oninput();
    const imageInput = form.elements.namedItem('image');
    imageInput.onchange = () => {
      const image = imageInput.files[0];
      if (!image) return;
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(image.type) || image.size > 4 * 1024 * 1024) {
        imageInput.value = '';
        showError('Choose a JPEG, PNG or WebP image up to 4 MB.');
        return;
      }
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = URL.createObjectURL(image);
      const photo = $('#editorPhoto', dialog);
      photo.src = previewUrl;
      photo.hidden = false;
      showError('');
    };

    function close() { if (!busy) dialog.close(); }
    dialog.addEventListener('cancel', (event) => { if (busy) event.preventDefault(); });
    dialog.addEventListener('close', () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      document.documentElement.classList.remove('m-product-editor-open');
      dialog.remove();
      if (opener?.isConnected) opener.focus({preventScroll: true});
      if (window.scrollY !== workspaceTop) window.scrollTo({top: workspaceTop, behavior: 'instant'});
    }, {once: true});
    $$('[data-close-product]', dialog).forEach((button) => { button.onclick = close; });
    function setBusy(value) {
      busy = value;
      $$('button', form).forEach((button) => {
        if (!button.matches('#addEditorOption')) button.disabled = value;
      });
    }
    function refreshAfterProductChange(updated) {
      if (state.linkedProducts.has(updated.id)) state.linkedProducts.set(updated.id, updated);
      if (state.tab === 'today') {
        loadCore().then(() => { if (state.tab === 'today') renderView(); }).catch((error) => toast(error.message));
      } else {
        const pageTop = window.scrollY;
        renderView();
        window.scrollTo({top: pageTop, behavior: 'instant'});
      }
    }
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const fields = Object.fromEntries(new FormData(form));
      if (!fields.name.trim()) {
        showError('Enter a product title.');
        nameInput.focus({preventScroll: true});
        return;
      }
      showError('');
      setBusy(true);
      try {
        let imageUrl = p.image_url || '';
        if (fields.image?.size) {
          const upload = new FormData();
          upload.append('file', fields.image);
          imageUrl = (await api('/api/products/upload-image', {method: 'POST', body: upload})).url;
        }
        const variantRows = combinations().map((values, index) => {
          const entry = variants.get(variantKey(values)) || {};
          return {
            options: values,
            sku: entry.sku?.trim() || `${fields.sku}-${String(index + 1).padStart(3, '0')}`,
            price: entry.price === '' || entry.price == null ? null : Number(entry.price),
            quantity: Number(entry.quantity || 0),
          };
        });
        const quantity = variantRows.length ? variantRows.reduce((sum, item) => sum + item.quantity, 0) : Number(fields.quantity || 0);
        const payload = {
          name: fields.name.trim(), description: fields.description, brand: fields.brand,
          target_gender: fields.target_gender, sku: fields.sku, price: Number(fields.price),
          sale_price: fields.sale_price === '' ? null : Number(fields.sale_price),
          quantity, stock: quantity > 0, active: fields.status === 'active',
          product_type_extra: fields.product_type_extra, image_url: imageUrl,
          department: path[0] || '', category: path[1] || '', subcategory: path[2] || '',
          product_type: path.length > 3 ? path.slice(3).join(' / ') : path[2] || '',
          category_path: path,
          sizes: validOptions().filter((option) => option.name.toLowerCase() === 'size').flatMap((option) => option.values),
          colors: validOptions().filter((option) => ['color', 'colour'].includes(option.name.toLowerCase())).flatMap((option) => option.values),
          variant_options: validOptions(), variants: variantRows,
        };
        const updated = await api(productId ? `/api/products/${encodeURIComponent(productId)}` : '/api/products', {
          method: productId ? 'PATCH' : 'POST', body: JSON.stringify(payload),
        });
        if (productId) state.products = state.products.map((item) => item.id === productId ? updated : item);
        else state.products.unshift(updated);
        dialog.close();
        refreshAfterProductChange(updated);
        toast(productId ? 'Product updated' : 'Product added');
      } catch (error) { showError(error.message); }
      finally { setBusy(false); }
    };
    const archive = $('#archiveProduct', dialog);
    if (archive) archive.onclick = async () => {
      if (busy || !window.confirm(`Archive ${p.name}?`)) return;
      setBusy(true);
      try {
        await api(`/api/products/${encodeURIComponent(productId)}`, {method: 'DELETE'});
        const updated = {...p, active: false};
        state.products = state.products.map((item) => item.id === productId ? updated : item);
        dialog.close();
        refreshAfterProductChange(updated);
        toast('Product archived');
      } catch (error) { showError(error.message); }
      finally { setBusy(false); }
    };

    renderCategories();
    renderOptions();
    renderVariants();
    document.body.appendChild(dialog);
    document.documentElement.classList.add('m-product-editor-open');
    dialog.showModal();
    if (section === 'variants') {
      const panel = $('#editorVariants', dialog);
      body.scrollTop = panel.getBoundingClientRect().top - body.getBoundingClientRect().top + body.scrollTop;
      $('input, select, button', panel)?.focus({preventScroll: true});
    }
  }

  // ---------------------------------------------------------------------------
  // Command Palette (Ctrl/Cmd + K)
  // ---------------------------------------------------------------------------
  function openCommandPalette() {
    if ($('.m-cmd-palette')) return;
    const ov = document.createElement('div');
    ov.className = 'm-overlay center';
    const items = [
      { label: 'Go to Today', hint: 'Home', run: () => goTab('today') },
      { label: 'Go to Inbox', hint: 'DMs', run: () => goTab('inbox') },
      { label: 'Go to Catalogue', hint: 'Products', run: () => goTab('catalogue') },
      { label: 'Go to AI & Docs', hint: 'Quality', run: () => goTab('ai') },
      { label: 'Go to Instagram', hint: 'Channel', run: () => goTab('instagram') },
      { label: 'Go to Settings', hint: 'Prefs', run: () => goTab('settings') },
      { label: 'Add new product', hint: 'Action', run: () => openProductEditor(null) },
      { label: state.automation?.automation_enabled ? 'Pause DM automation' : 'Enable DM automation', hint: 'Toggle', run: toggleGlobalAutomation },
      ...state.products.slice(0, 12).map((p) => ({ label: p.name, hint: inr(p.sale_price || p.price), run: () => openProductEditor(p.id) })),
    ];
    let q = '';
    const render = () => {
      const f = items.filter((i) => !q || i.label.toLowerCase().includes(q));
      ov.innerHTML = `<div class="m-cmd-palette">
        <div class="m-cmd-input-wrap">${ICON.search}<input class="m-cmd-input" id="cmdIn" placeholder="Jump to page, action, or product…" value="${esc(q)}" autofocus><button type="button" class="m-btn ghost icon xs" id="cmdClose">${ICON.close}</button></div>
        <div class="m-cmd-list">${f.length ? f.map((i, idx) => `<button type="button" class="m-cmd-item" data-cmd-i="${idx}"><span>${esc(i.label)}</span><span class="muted">${esc(i.hint)}</span></button>`).join('') : '<div class="m-empty" style="padding:16px">No results</div>'}</div>
      </div>`;
      const input = $('#cmdIn', ov);
      input.focus();
      input.setSelectionRange(q.length, q.length);
      input.oninput = () => { q = input.value.toLowerCase(); render(); };
      $('#cmdClose', ov).onclick = () => ov.remove();
      $$('[data-cmd-i]', ov).forEach((b) => {
        b.onclick = () => { const it = f[Number(b.dataset.cmdI)]; ov.remove(); Promise.resolve().then(it.run).catch((error) => toast(error.message)); };
      });
    };
    ov.onclick = (e) => { if (e.target === ov) ov.remove(); };
    document.body.appendChild(ov);
    render();
  }

  document.addEventListener('keydown', (e) => {
    if ($('#productEditor')?.open) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      if (state.client) { e.preventDefault(); openCommandPalette(); }
    } else if (e.key === 'Escape') {
      closeMobileNav();
      const overlay = $('.m-overlay:last-of-type');
      if (overlay?.querySelector('[data-no]')) overlay.querySelector('[data-no]').click();
      else overlay?.remove();
    }
  });

  // ---------------------------------------------------------------------------
  // Actions & Bindings
  // ---------------------------------------------------------------------------
  async function toggleGlobalAutomation() {
    try {
      const next = !state.automation?.automation_enabled;
      await api('/api/clients/automation-settings', { method: 'PATCH', body: JSON.stringify({ automation_enabled: next }) });
      state.automation.automation_enabled = next;
      toast(next ? 'DM automation enabled' : 'DM automation paused');
      renderView();
    } catch (e) { toast(e.message); }
  }

  function updateConversationMode(id, enabled, status, fields) {
    const recent = state.recent.find((row) => row.id === id);
    const inbox = state.conversations.find((row) => row.id === id);
    const previous = recent || inbox;
    if (previous && (previous.automation_enabled === false) !== !enabled) {
      state.summary.human += enabled ? -1 : 1;
    }
    for (const conversation of [recent, inbox]) {
      if (conversation) Object.assign(conversation, fields, { automation_enabled: enabled, status });
    }
  }

  async function setConvoMode(id, action) {
    const res = await api(`/api/conversations/${encodeURIComponent(id)}/${action}`, { method: 'POST' });
    updateConversationMode(id, res.automation_enabled, res.status, res);
    renderView();
    toast(modeLabel(res) + ' mode selected');
  }

  async function adjustStock(pid, delta) {
    const p = state.products.find((x) => x.id === pid) || state.low_stock.find((x) => x.id === pid);
    if (!p) return;
    if (p.has_variants || p.variants?.length) {
      await openProductEditor(pid, 'variants').catch((error) => toast(error.message));
      return;
    }
    const qty = Math.max(0, Number(p.quantity || 0) + delta);
    try {
      const upd = await api(`/api/products/${encodeURIComponent(pid)}`, { method: 'PATCH', body: JSON.stringify({ quantity: qty, stock: qty > 0 }) });
      state.products = state.products.map((x) => x.id === pid ? upd : x);
      if (state.tab === 'today') await loadCore();
      renderView();
      toast(`Stock: ${qty}`);
    } catch (e) { toast(e.message); }
  }

  function bindView() {
    // Shared nav actions
    $$('[data-act="new-product"]').forEach((b) => { b.onclick = () => openProductEditor(null).catch((error) => toast(error.message)); });
    $$('[data-act="go-inbox"]').forEach((b) => { b.onclick = () => { state.inboxFilter = 'all'; goTab('inbox'); }; });
    $$('[data-act="go-inbox-manual"]').forEach((b) => { b.onclick = () => { state.inboxFilter = 'manual'; goTab('inbox'); }; });
    $$('[data-act="go-cat"]').forEach((b) => { b.onclick = () => { state.catFilter = 'all'; goTab('catalogue'); }; });
    $$('[data-act="go-cat-low"]').forEach((b) => { b.onclick = () => { state.catFilter = 'low'; goTab('catalogue'); }; });
    $$('[data-act="go-settings"]').forEach((b) => { b.onclick = () => goTab('settings'); });
    $$('[data-edit-prod]').forEach((el) => { el.onclick = () => openProductEditor(el.dataset.editProd).catch((error) => toast(error.message)); });
    $$('[data-restock]').forEach((b) => { b.onclick = () => adjustStock(b.dataset.restock, 10); });
    $$('[data-step-qty]').forEach((b) => { b.onclick = () => adjustStock(b.dataset.pid, Number(b.dataset.stepQty)); });

    // Today view
    const qsw = $('#quickAutoSwitch');
    if (qsw) qsw.onclick = toggleGlobalAutomation;
    $$('[data-qfilter]').forEach((b) => { b.onclick = () => { state.queueFilter = b.dataset.qfilter; renderView(); }; });
    $$('[data-open-chat]').forEach((el) => { el.onclick = () => { state.inboxQuery = ''; state.inboxFilter = 'all'; state.selectedConvoId = el.dataset.openChat; state.mobileChatOpen = true; goTab('inbox'); }; });
    $$('[data-qtake]').forEach((b) => { b.onclick = () => setConvoMode(b.dataset.qtake, 'takeover').catch((e) => toast(e.message)); });
    $$('[data-qresume]').forEach((b) => { b.onclick = () => setConvoMode(b.dataset.qresume, 'resume').catch((e) => toast(e.message)); });

    // Inbox
    const rInbox = $('#refreshInbox');
    if (rInbox) rInbox.onclick = () => {
      historyCache.delete(state.selectedConvoId);
      goTab('inbox', true);
    };
    const iSearch = $('#inboxSearch');
    if (iSearch) iSearch.oninput = () => {
      state.inboxQuery = iSearch.value;
      const pos = iSearch.selectionStart;
      renderView();
      const el = $('#inboxSearch');
      if (el) { el.focus(); el.setSelectionRange(pos, pos); }
    };
    $$('[data-ifilter]').forEach((b) => { b.onclick = () => { state.inboxFilter = b.dataset.ifilter; renderView(); }; });
    $$('[data-pick-convo]').forEach((b) => {
      b.onclick = () => { state.selectedConvoId = b.dataset.pickConvo; state.mobileChatOpen = true; renderView(); };
    });
    const chatBack = $('#chatBack');
    if (chatBack) chatBack.onclick = () => { state.mobileChatOpen = false; renderView(); };
    const modeSelect = $('#threadMode');
    const delaySelect = $('#resumeDelay');
    if (modeSelect) {
      const saveMode = async () => {
        const row = state.conversations.find((item) => item.id === state.selectedConvoId);
        const minutes = delaySelect?.value ?? row.handover_minutes ?? 15;
        modeSelect.disabled = true;
        if (delaySelect) delaySelect.disabled = true;
        try {
          await setConvoMode(row.id, `mode?mode=${modeSelect.value}&minutes=${minutes}`);
        } catch (error) {
          renderView();
          toast(error.message);
        }
      };
      modeSelect.onchange = saveMode;
      if (delaySelect) delaySelect.onchange = saveMode;
    }
    const chatInput = $('#chatInput');
    if (chatInput) chatInput.onkeydown = (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#chatForm')?.requestSubmit(); }
    };
    const chatForm = $('#chatForm');
    if (chatForm) chatForm.onsubmit = async (e) => {
      e.preventDefault();
      const inp = $('#chatInput');
      const text = inp.value.trim();
      const id = state.selectedConvoId;
      if (!text || !id) return;
      const btn = $('button[type="submit"]', chatForm);
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        const delivered = await api(`/api/conversations/${encodeURIComponent(id)}/reply`, { method: 'POST', body: JSON.stringify({ text }) });
        inp.value = '';
        await syncReplyMode(id);
        toast(delivered.status === 'pending' ? 'Reply queued' : 'Reply sent');
      } catch (err) {
        if (err.status === 502) await syncReplyMode(id);
        toast(err.message);
      }
      finally { btn.disabled = false; }
    };
    if ($('#chatMsgs') && state.selectedConvoId) {
      fetchMessages(state.selectedConvoId);
      const selected = state.conversations.find((row) => row.id === state.selectedConvoId);
      const productId = selected?.context?.product_id;
      if (productId && !state.linkedProducts.has(productId) && matchMedia('(min-width: 1121px)').matches) {
        state.linkedProducts.set(productId, null);
        api(`/api/products/${encodeURIComponent(productId)}`).then((product) => {
          state.linkedProducts.set(productId, product);
          if (state.tab === 'inbox' && state.selectedConvoId === selected.id && !$('#chatInput')?.value) renderView();
        }).catch(() => {});
      }
    }

    // Catalogue
    const cSearch = $('#catSearch');
    if (cSearch) cSearch.oninput = () => {
      state.catQuery = cSearch.value;
      state.catPage = 1;
      const pos = cSearch.selectionStart;
      renderView();
      const el = $('#catSearch');
      if (el) { el.focus(); el.setSelectionRange(pos, pos); }
    };
    $$('[data-cfilter]').forEach((b) => { b.onclick = () => { state.catFilter = b.dataset.cfilter; state.catPage = 1; renderView(); }; });
    $$('[data-cview]').forEach((b) => { b.onclick = () => { state.catView = b.dataset.cview; renderView(); }; });
    $$('[data-cpage]').forEach((b) => { b.onclick = () => { state.catPage += Number(b.dataset.cpage); renderView(); }; });
    $$('[data-toggle-prod]').forEach((b) => {
      b.onclick = async () => {
        const pid = b.dataset.toggleProd;
        const p = state.products.find((x) => x.id === pid);
        if (!p) return;
        try {
          const next = p.active === false;
          const upd = await api(`/api/products/${encodeURIComponent(pid)}`, { method: 'PATCH', body: JSON.stringify({ active: next }) });
          state.products = state.products.map((x) => x.id === pid ? upd : x);
          renderView();
          toast(next ? 'Product activated' : 'Product paused');
        } catch (e) { toast(e.message); }
      };
    });
    const rIdx = $('#reindexBtn');
    if (rIdx) rIdx.onclick = async () => {
      rIdx.disabled = true;
      try { const r = await api('/api/products/visual-reindex', { method: 'POST' }); toast(`Indexed ${r.indexed} product(s)`); }
      catch (e) { toast(e.message); }
      finally { rIdx.disabled = false; }
    };

    // AI & Docs
    $$('[data-aisub]').forEach((b) => { b.onclick = () => { state.aiSubTab = b.dataset.aisub; goTab('ai'); }; });
    const rAi = $('#refreshAiBtn');
    if (rAi) rAi.onclick = () => goTab('ai', true);
    $$('[data-rev]').forEach((b) => {
      b.onclick = async () => {
        try {
          await api(`/api/ai/evaluations/${encodeURIComponent(b.dataset.rev)}/review`, { method: 'POST', body: JSON.stringify({ intent_correct: b.dataset.val === 'true' }) });
          await loadTabData('ai', true);
          renderView();
          toast('Review saved');
        } catch (e) { toast(e.message); }
      };
    });
    const kSearch = $('#knowSearch');
    if (kSearch) kSearch.oninput = () => {
      state.knowQuery = kSearch.value;
      const pos = kSearch.selectionStart;
      renderView();
      const el = $('#knowSearch');
      if (el) { el.focus(); el.setSelectionRange(pos, pos); }
    };
    $$('[data-kfilter]').forEach((b) => { b.onclick = () => { state.knowFilter = b.dataset.kfilter; renderView(); }; });
    $$('[data-edit-doc]').forEach((b) => { b.onclick = () => { state.editingDocId = b.dataset.editDoc; renderView(); }; });
    const cDoc = $('#cancelEditDoc');
    if (cDoc) cDoc.onclick = () => { state.editingDocId = null; renderView(); };
    $$('[data-del-doc]').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal('Delete document?', 'Remove this policy from your knowledge base?', 'Delete'))) return;
        await api(`/api/knowledge/${encodeURIComponent(b.dataset.delDoc)}`, { method: 'DELETE' });
        state.knowledgeDocs = state.knowledgeDocs.filter((d) => d.id !== b.dataset.delDoc);
        if (state.editingDocId === b.dataset.delDoc) state.editingDocId = null;
        renderView();
        toast('Document deleted');
      };
    });
    const dForm = $('#docForm');
    if (dForm) dForm.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(dForm);
      const body = {
        title: fd.get('title'),
        category: fd.get('category'),
        content: fd.get('content'),
        tags: String(fd.get('tags_text') || '').split(',').map((t) => t.trim()).filter(Boolean),
      };
      try {
        if (state.editingDocId) {
          const upd = await api(`/api/knowledge/${encodeURIComponent(state.editingDocId)}`, { method: 'PUT', body: JSON.stringify(body) });
          state.knowledgeDocs = state.knowledgeDocs.map((d) => d.id === state.editingDocId ? upd : d);
          state.editingDocId = null;
          toast('Document updated');
        } else {
          const created = await api('/api/knowledge', { method: 'POST', body: JSON.stringify(body) });
          state.knowledgeDocs.unshift(created);
          toast('Document saved');
        }
        renderView();
      } catch (err) { toast(err.message); }
    };

    // Instagram
    const advanced = $('.m-advanced');
    if (advanced) advanced.ontoggle = () => { state.advancedInstagram = advanced.open; };
    $$('[data-igtab]').forEach((button) => {
      button.onclick = async () => {
        try {
          if (button.dataset.igtab === 'mapping') await loadTabData('catalogue');
          if (state.tab !== 'instagram') return;
          state.igSubTab = button.dataset.igtab;
          state.advancedInstagram = true;
          renderView();
        } catch (error) { toast(error.message); }
      };
    });
    const mappingForm = $('#igMappingForm');
    if (mappingForm) mappingForm.onsubmit = async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(mappingForm));
      const submit = $('button[type="submit"]', mappingForm);
      submit.disabled = true;
      try {
        await api('/api/instagram/mappings', { method: 'POST', body: JSON.stringify(data) });
        mappingForm.reset();
        toast('Product mapping saved');
      } catch (error) { toast(error.message); }
      finally { submit.disabled = false; }
    };
    const copyCb = $('#copyCbBtn');
    if (copyCb) copyCb.onclick = async () => {
      try { await navigator.clipboard.writeText($('#cbUrl').value); toast('Callback URL copied'); }
      catch { toast('Copy failed'); }
    };
    const igOAuthBtn = $('#igOAuthBtn');
    if (igOAuthBtn) igOAuthBtn.onclick = async () => {
      const popup = window.open('about:blank', 'meridin-instagram-oauth', 'popup,width=620,height=780');
      if (!popup) { toast('Allow popups to connect your Instagram account.'); return; }
      oauthPopup = popup;
      igOAuthBtn.disabled = true;
      try {
        const { authorization_url } = await api('/api/instagram/oauth/start', { method: 'POST', body: '{}' });
        popup.location.href = authorization_url;
      } catch (error) {
        popup.close();
        toast(error.message);
      } finally {
        igOAuthBtn.disabled = false;
      }
    };
    $$('[data-sub]').forEach((b) => {
      b.onclick = async () => {
        try { await api(`/api/instagram/accounts/${encodeURIComponent(b.dataset.sub)}/subscribe`, { method: 'POST' }); await goTab('instagram', true); toast('Messaging enabled'); }
        catch (e) { toast(e.message); }
      };
    });
    const metaForm = $('#metaCfgForm');
    if (metaForm) metaForm.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const d = Object.fromEntries(new FormData(metaForm));
        await api('/api/clients/meta-config', { method: 'PUT', body: JSON.stringify(d) });
        await goTab('instagram', true);
        toast('Meta settings saved');
      } catch (err) { toast(err.message); }
    };
    const igCredForm = $('#igCredForm');
    if (igCredForm) igCredForm.onsubmit = async (e) => {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(igCredForm));
      if (!String(d.access_token || '').trim()) delete d.access_token;
      try { await api('/api/instagram/accounts', { method: 'POST', body: JSON.stringify(d) }); await goTab('instagram', true); toast('Credentials saved'); }
      catch (err) { toast(err.message); }
    };

    // Settings
    $$('[data-stab]').forEach((b) => { b.onclick = () => { state.settingsTab = b.dataset.stab; renderView(); }; });
    const sAutoSw = $('#sAutoSw');
    if (sAutoSw) sAutoSw.onclick = toggleGlobalAutomation;
    const sLlmSw = $('#sLlmSw');
    if (sLlmSw && !sLlmSw.disabled) sLlmSw.onclick = async () => {
      try {
        const next = !state.automation?.llm_enabled;
        await api('/api/clients/automation-settings', { method: 'PATCH', body: JSON.stringify({ llm_enabled: next }) });
        state.automation.llm_enabled = next;
        renderView();
        toast(next ? 'AI model enabled' : 'AI model disabled');
      } catch (e) { toast(e.message); }
    };
    const saveSet = $('#saveAllSettings');
    if (saveSet) saveSet.onclick = async () => {
      if (!$('#sThresh').checkValidity()) { $('#sThresh').reportValidity(); return; }
      saveSet.disabled = true;
      try {
        await Promise.all([
          api('/api/clients/business-settings', { method: 'PATCH', body: JSON.stringify({
            location: $('#sLoc').value, business_hours: $('#sHours').value, contact: $('#sContact').value,
            language: $('#sLang').value, business_information: $('#sInfo').value, delivery_info: $('#sDeliv').value, tone: $('#sTone').value,
          }) }),
          api('/api/clients/automation-settings', { method: 'PATCH', body: JSON.stringify({
            language: $('#sLang').value, tone: $('#sTone').value, low_confidence_threshold: Number($('#sThresh').value), llm_history_mode: $('#sHist').value,
          }) }),
        ]);
        await goTab('settings', true);
        toast('Settings saved');
      } catch (e) { toast(e.message); }
      finally { saveSet.disabled = false; }
    };
  }

  let oauthPopup;
  window.addEventListener('message', async (event) => {
    if (!oauthPopup || event.source !== oauthPopup || event.data?.type !== 'meridin-instagram-oauth') return;
    let expectedOrigin;
    try { expectedOrigin = new URL(state.metaConfig.instagram_oauth_callback_url).origin; }
    catch { return; }
    if (event.origin !== expectedOrigin) return;
    oauthPopup = null;
    switch (event.data.status) {
      case 'connected':
      case 'subscription_pending':
        await loadCore().catch(() => {});
        renderShell();
        await goTab('instagram', true);
        toast(event.data.status === 'connected' ? 'Instagram connected and messaging enabled.' : 'Instagram connected. Enable messaging to finish setup.');
        break;
      case 'cancelled':
        toast('Instagram connection was cancelled.');
        break;
      case 'already_connected':
        toast('This account is connected to another Meridin workspace.');
        break;
      default:
        toast('Instagram could not be connected. Reopen the login flow and try again.');
    }
  });
  // Refresh seller alerts without replacing an open editor or a typed reply.
  let checkingAlerts = false;
  setInterval(async () => {
    if (checkingAlerts || !state.client || document.hidden || $('.m-overlay, dialog[open]')) return;
    checkingAlerts = true;
    try {
      const id = state.tab === 'inbox' ? state.selectedConvoId : null;
      const messages = historyCache.get(id)?.messages || [];
      const statusRefresh = messages.some(message => ['pending', 'sending'].includes(message.delivery_status))
        ? fetchMessages(id, {force: true, background: true}) : Promise.resolve();
      const [snapshot] = await Promise.all([api('/api/clients/inbox-activity'), statusRefresh]);
      if (JSON.stringify(snapshot.recent) === JSON.stringify(state.recent)
          && snapshot.summary.human === state.summary.human
          && snapshot.summary.conversations === state.summary.conversations) return;
      const alerts = snapshot.recent.filter((row) => row.needs_human &&
        !state.recent.some((old) => old.id === row.id && old.needs_human && old.updated_at === row.updated_at));
      Object.assign(state.summary, snapshot.summary);
      state.recent = snapshot.recent;
      updateNavCounts();
      if (alerts.length) toast('Needs your reply · ' + alerts.map(senderName).join(', '));
      if (state.tab === 'today') {
        renderView();
      } else if (state.tab === 'inbox' && !$('#chatInput')?.value && !$('#inboxSearch')?.matches(':focus')) {
        const changed = snapshot.recent.some((row) => {
          const old = state.conversations.find((item) => item.id === row.id);
          return !old || old.updated_at !== row.updated_at || old.handover_mode !== row.handover_mode;
        });
        if (changed) {
          await loadTabData('inbox', true);
          if (state.tab === 'inbox' && !$('#chatInput')?.value) renderView();
        }
      } else if (alerts.length) loadedTabs.delete('inbox');
    } catch { /* Refresh is retried on the next visible interval. */ }
    finally { checkingAlerts = false; }
  }, 20000);

  boot();
})();
