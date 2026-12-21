(() => {
  const state = { tab:'dashboard', client:null, business:null, automation:null, metaConfig:{}, products:[], conversations:[], accounts:[], mappings:[], catalogueOptions:{}, knowledgeDocs:[], aiAnalytics:null, aiEvaluations:[], selected:null, mobileThreadOpen:false };
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
  const money = v => `₹${Number(v||0).toLocaleString('en-IN')}`;
  const date = v => v ? new Date(v).toLocaleString([], {day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'}) : '';
  const token = () => localStorage.getItem('meridin_token');
  async function api(path, opts={}) {
    const headers = {'Content-Type':'application/json', ...(opts.headers||{})};
    if(token()) headers.Authorization = `Bearer ${token()}`;
    const r = await fetch(path, {...opts, headers});
    let data={}; try { data=await r.json(); } catch {}
    if (!r.ok) {
      const detail = Array.isArray(data.detail) ? data.detail.map(issue => issue.msg).filter(Boolean).join(' ') : data.detail;
      throw new Error(detail || data.message || `Request failed (${r.status})`);
    }
    return data;
  }
  let toastTimer;
  function toast(message) {
    let notice = $('.toast');
    if (!notice) {
      notice = document.createElement('div');
      notice.className = 'toast';
      notice.setAttribute('role', 'status');
      document.body.appendChild(notice);
    }
    notice.textContent = message;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => notice.remove(), 2800);
  }
  function initials(name){ return (name||'M').split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase(); }
  function logout(){localStorage.removeItem('meridin_token'); location.reload();}

  function renderAuth({ heading, description, content, illustration = true }) {
    $('#app').innerHTML = `<main class="workspace-auth"><div class="workspace-auth-card${illustration ? '' : ' workspace-auth-compact'}">
      ${illustration ? `<div class="workspace-auth-cover">
        <img src="/dashboard/assets/instagram-auth-cover.webp" alt="" fetchpriority="high" width="960" height="1200">
        <div class="workspace-auth-caption">Turn DMs<br>into orders.</div>
      </div>` : ''}
      <section class="workspace-auth-panel" aria-labelledby="workspace-auth-heading">
        <header class="workspace-auth-header">
          <div class="workspace-auth-brand"><img src="/dashboard/assets/meridin-logo.png" alt="" width="32" height="32"><span>Meridin</span></div>
          <p class="workspace-auth-product">Instagram Automation</p>
          <h1 id="workspace-auth-heading" tabindex="-1">${esc(heading)}</h1>
          <p>${esc(description)}</p>
        </header>
        ${content}
      </section>
    </div></main>`;
  }

  function renderLogin(error = '', fromAuthScreen = false) {
    renderAuth({
      heading: 'Welcome back',
      description: 'Sign in to manage your Instagram workspace.',
      content: `<form id="loginForm" class="workspace-auth-form">
        <div class="workspace-auth-field"><label for="email">Email</label><input id="email" name="email" type="email" required autocomplete="username" autocapitalize="none"></div>
        <div class="workspace-auth-field"><label for="password">Password</label><input id="password" name="password" type="password" required autocomplete="current-password"></div>
        <div id="loginError" class="workspace-auth-error" role="alert" ${error ? '' : 'hidden'}>${esc(error)}</div>
        <button class="workspace-auth-submit" type="submit">Sign in</button>
      </form>
      <p class="workspace-auth-switch">New to Meridin? <button id="registerLink" type="button">Create a workspace</button></p>`,
    });
    if (fromAuthScreen) $('#workspace-auth-heading').focus();
    $('#loginForm').onsubmit = async event => {
      event.preventDefault();
      const button = event.currentTarget.querySelector('button[type="submit"]');
      const alert = $('#loginError');
      button.disabled = true;
      button.textContent = 'Signing in…';
      alert.hidden = true;
      try {
        const data = await api('/api/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: new URLSearchParams({ username: $('#email').value, password: $('#password').value }),
        });
        localStorage.setItem('meridin_token', data.access_token);
        await boot();
      } catch (error) {
        alert.textContent = error.message;
        alert.hidden = false;
      } finally {
        button.disabled = false;
        button.textContent = 'Sign in';
      }
    };
    $('#registerLink').onclick = renderRegister;
  }

  function renderRegister() {
    renderAuth({
      heading: 'Create your workspace',
      description: 'Once approved, you can connect your professional Instagram account.',
      content: `<form id="regForm" class="workspace-auth-form">
        <div class="workspace-auth-field"><label for="brand">Brand name</label><input id="brand" name="brand_name" required autocomplete="organization"></div>
        <div class="workspace-auth-field"><label for="email">Email</label><input id="email" name="email" type="email" required autocomplete="username" autocapitalize="none"></div>
        <div class="workspace-auth-field"><label for="password">Password</label><input id="password" name="password" type="password" minlength="8" required autocomplete="new-password" aria-describedby="passwordHint"><small id="passwordHint">Use at least 8 characters.</small></div>
        <div id="registerError" class="workspace-auth-error" role="alert" hidden></div>
        <button class="workspace-auth-submit" type="submit">Create workspace</button>
      </form>
      <p class="workspace-auth-switch">Already have an account? <button id="back" type="button">Sign in</button></p>`,
    });
    $('#workspace-auth-heading').focus();
    $('#back').onclick = () => renderLogin('', true);
    $('#regForm').onsubmit = async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector('button[type="submit"]');
      const alert = $('#registerError');
      const fields = new FormData(form);
      button.disabled = true;
      button.textContent = 'Submitting…';
      alert.hidden = true;
      try {
        const data = await api('/api/auth/register', { method: 'POST', body: JSON.stringify(Object.fromEntries(fields)) });
        if (data.status !== 'pending' && data.access_token) {
          localStorage.setItem('meridin_token', data.access_token);
          await boot();
        } else {
          renderPending(data.message, fields.get('email'));
        }
      } catch (error) {
        alert.textContent = error.message;
        alert.hidden = false;
      } finally {
        button.disabled = false;
        button.textContent = 'Create workspace';
      }
    };
  }

  function renderPending(message, email) {
    renderAuth({
      heading: 'Application pending',
      description: message || 'Your application is waiting for Meridin approval.',
      illustration: false,
      content: `<div class="workspace-auth-status"><span>Application email</span><strong>${esc(email)}</strong><p>You can sign in after your workspace is approved.</p></div>
      <button class="workspace-auth-submit" id="pendingSignIn" type="button">Back to sign in</button>`,
    });
    $('#workspace-auth-heading').focus();
    $('#pendingSignIn').onclick = () => renderLogin('', true);
  }

  async function boot(){
    if(!token()) return renderLogin();
    $('#app').innerHTML = '<div class="container" role="status">Loading workspace…</div>';
    try{
      const [client,business,automation,products,conversations,accounts] = await Promise.all([
        api('/api/clients/me'), api('/api/clients/business-settings'), api('/api/clients/automation-settings'),
        api('/api/products?list_view=true'), api('/api/conversations'), api('/api/instagram/accounts'),
      ]);
      Object.assign(state, {client,business,automation,products,conversations,accounts,
        selected: conversations[0]?.id || null});
      state.tab = routeTab();
      renderShell();
      if (dataPages[state.tab]) await openDataPage(state.tab);
      else render();
    }catch(e){ if(/token|authentication|401|unauthorized/i.test(e.message)) {logout();return;} $('#app').innerHTML = `<div class="container"><p role="alert">Could not load the workspace. ${esc(e.message)}</p><button id="retryClientBoot" class="btn">Try again</button></div>`;$('#retryClientBoot').onclick=boot; }
  }
  const compactNavigation = window.matchMedia('(max-width: 900px)');
  function setNavigationOpen(open, restoreFocus = true) {
    const sidebar = $('#workspace-navigation');
    const menu = $('#workspace-menu');
    if (!sidebar || !menu) return;
    const visible = open && compactNavigation.matches;
    const wasOpen = sidebar.classList.contains('navigation-open');
    sidebar.classList.toggle('navigation-open', visible);
    menu.setAttribute('aria-expanded', String(visible));
    $('#workspace-scrim').hidden = !visible;
    $('.app-main').inert = visible;
    if (visible) $('#workspace-close').focus();
    else if (wasOpen && restoreFocus && compactNavigation.matches) menu.focus();
  }

  compactNavigation.addEventListener('change', () => setNavigationOpen(false, false));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && $('#workspace-menu')?.getAttribute('aria-expanded') === 'true') setNavigationOpen(false);
  });

  function renderShell(){
    const c=state.client||{};
    const account = state.accounts[0];
    const channelLabel = account?.webhook_subscribed ? 'Instagram messaging active' : account ? 'Instagram messaging setup needed' : 'Instagram not connected';
    $('#app').innerHTML=`<div class="shell app-shell pulse-shell"><div id="workspace-scrim" class="workspace-scrim" hidden></div><aside class="app-sidebar" id="workspace-navigation"><div class="sidebar-head"><div class="sidebar-logo"><img src="/dashboard/assets/meridin-logo.png" alt="Meridin"></div><span class="workspace-name" aria-hidden="true">Meridin</span><button type="button" class="btn workspace-close" id="workspace-close" aria-label="Close navigation"><span class="navigation-glyph navigation-glyph-close" aria-hidden="true"><i></i><i></i></span></button></div><nav class="nav" aria-label="Workspace">${[['dashboard','<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></svg>','Overview'],['catalogue','<svg viewBox="0 0 24 24"><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5z"/><path d="m4.5 7.5 7.5 4.3 7.5-4.3M12 12v9"/></svg>','Products'],['conversations','<svg viewBox="0 0 24 24"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-6.2A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 10h8M8 13.5h5"/></svg>','Inbox'],['instagram','<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.8" r=".8" fill="currentColor" stroke="none"/></svg>','Instagram'],['knowledge','<svg viewBox="0 0 24 24"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 5.5v13A2.5 2.5 0 0 1 6.5 16H20M8 7h8M8 10h8"/></svg>','Reply knowledge'],['ai','<svg viewBox="0 0 24 24"><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1"/><circle cx="12" cy="12" r="5"/></svg>','AI performance'],['settings','<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.1 1.8-2 3.4-2.1-.6a8 8 0 0 1-2 .9L14 22h-4l-.5-1.4a8 8 0 0 1-2-.9l-2.1.6-2-3.4L4.5 15a8 8 0 0 1 0-2l-1.1-1.8 2-3.4 2.1.6a8 8 0 0 1 2-.9L10 6h4l.5 1.5a8 8 0 0 1 2 .9l2.1-.6 2 3.4-1.1 1.8a8 8 0 0 1-.1 2Z" transform="translate(0 -2)"/></svg>','Settings']].map(x=>`<button data-tab="${x[0]}" title="${x[2]}" aria-label="${x[2]}"><span class="nav-icon">${x[1]}</span><span class="nav-label">${x[2]}</span></button>`).join('')}</nav><div class="sidebar-bottom"><button class="sidebar-logout" id="logout" title="Sign out" aria-label="Sign out"><span class="nav-icon"><svg viewBox="0 0 24 24"><path d="M10 17l5-5-5-5M15 12H3M13 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/></svg></span><span class="nav-label">Sign out</span></button></div></aside><section class="app-main"><header class="topbar"><button type="button" class="btn workspace-menu" id="workspace-menu" aria-label="Open navigation" aria-expanded="false" aria-controls="workspace-navigation"><span class="navigation-glyph" aria-hidden="true"><i></i><i></i><i></i></span></button><div class="topbar-context"><span class="brand-context">${esc(c.name||c.brand_name||'Workspace')}</span><span class="topbar-caption">Instagram</span></div><span class="channel-status ${account?.webhook_subscribed ? '' : 'pending'}" title="${channelLabel}"><i class="dot" aria-hidden="true"></i>${account ? '@' + esc(account.username) : channelLabel}</span></header><main class="container" id="content" tabindex="-1"></main></section></div>`;
    $('#workspace-menu').onclick = () => setNavigationOpen(true);
    $('#workspace-close').onclick = $('#workspace-scrim').onclick = () => setNavigationOpen(false);
    document.querySelectorAll('[data-tab]').forEach(button => {
      button.onclick = () => {
        setNavigationOpen(false);
        openTab(button.dataset.tab);
        $('#content').focus({preventScroll:true});
      };
    });
    $('#logout').onclick=logout;
  }
  const routes = {dashboard:'overview', catalogue:'products', conversations:'inbox', instagram:'instagram', knowledge:'knowledge', ai:'ai', settings:'settings'};

  function routeTab() {
    return Object.keys(routes).find(tab => '#' + routes[tab] === location.hash) || 'dashboard';
  }

  function openTab(tab, {thread = false, push = true} = {}) {
    if (push && tab !== state.tab) history.pushState(null, '', '#' + routes[tab]);
    state.tab = tab;
    state.mobileThreadOpen = thread;
    if (dataPages[tab]) openDataPage(tab);
    else render();
  }

  window.addEventListener('hashchange', () => {
    if (state.client) openTab(routeTab(), {push:false});
  });

  const dataPages = {
    ai: { title: 'AI quality & usage', load: loadAiAnalytics },
    knowledge: { title: 'Knowledge base', load: loadKnowledge },
    instagram: { title: 'Instagram connection', load: async () => { state.metaConfig = await api('/api/clients/meta-config'); } }
  };
  async function openDataPage(tab, force = false) {
    const page = dataPages[tab];
    if (page.loaded && !force) { render(); return; }
    page.error = '';
    if (page.loading) { render(); return; }
    page.loading = true;
    render();
    try { await page.load(); page.loaded = true; }
    catch (error) { page.error = error.message || 'Please try again.'; }
    finally {
      page.loading = false;
      if (state.tab === tab) render();
    }
  }
  function render(){ activityObserver?.disconnect(); document.querySelectorAll('[data-tab]').forEach(b=>{const active=b.dataset.tab===state.tab;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}); const c=$('#content');
    const page = dataPages[state.tab];
    if (page && (page.loading || page.error)) {
      c.innerHTML = `<header class="page-head"><h1 class="page-title">${page.title}</h1></header>
        <section class="card">${page.loading ? '<span role="status">Loading…</span>' :
          `<p role="alert">Could not load this page. ${esc(page.error)}</p><button class="btn" data-retry>Try again</button>`}</section>`;
      const retry = c.querySelector('[data-retry]');
      if (retry) retry.onclick = () => openDataPage(state.tab, true);
      return;
    }
    if(state.tab==='dashboard')c.innerHTML=dashboard(); if(state.tab==='catalogue')c.innerHTML=catalogue(); if(state.tab==='conversations')c.innerHTML=inbox(); if(state.tab==='instagram')c.innerHTML=instagram(); if(state.tab==='settings')c.innerHTML=settings(); if(state.tab==='knowledge')c.innerHTML=knowledge(); if(state.tab==='ai')c.innerHTML=aiQuality(); bind(); }

  function senderLabel(conversation) {
    return conversation.sender_username ? '@' + conversation.sender_username : conversation.sender_id;
  }

  let activityDays = 7;
  let activityObserver;
  const inboxFilters = {all: 'All messages', manual: 'Team queue'};
  let inboxFilter = 'all';
  let inboxQuery = '';
  let catalogueStockFilter = 'all';

  function stockQuantity(product) {
    return product.stock ? Math.max(0, Number(product.quantity) || 0) : 0;
  }

  function activityBuckets(days, now = new Date()) {
    const buckets = new Map();
    const formatter = new Intl.DateTimeFormat(undefined, {month: 'short', day: 'numeric'});
    const key = value => [value.getFullYear(), value.getMonth(), value.getDate()].join('-');
    for (let offset = days - 1; offset >= 0; offset--) {
      const value = new Date(now.getFullYear(), now.getMonth(), now.getDate() - offset);
      buckets.set(key(value), {label:formatter.format(value), count:0});
    }
    for (const conversation of state.conversations) {
      if (!conversation.updated_at) continue;
      const bucket = buckets.get(key(new Date(conversation.updated_at)));
      if (bucket) bucket.count++;
    }
    return [...buckets.values()];
  }

  function activityGraph() {
    const graph = $('#activityGraph');
    if (!graph) return;
    const values = activityBuckets(activityDays);
    const ctx = graph.getContext('2d');
    if (!ctx) return;
    const draw = () => {
      const width = graph.clientWidth;
      const height = graph.clientHeight;
      if (!width || !height) return;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      graph.width = width * ratio;
      graph.height = height * ratio;
      ctx.scale(ratio, ratio);
      const left = 28, right = width - 16, top = 16, bottom = height - 29;
      const peak = Math.max(1, ...values.map(value => value.count));
      const x = index => left + (right - left) * index / (values.length - 1);
      const y = value => bottom - (bottom - top) * value / peak;
      ctx.font = '11px system-ui, sans-serif';
      ctx.fillStyle = '#656572';
      ctx.textAlign = 'right';
      for (const tick of [...new Set([0, Math.round(peak / 2), peak])]) {
        ctx.beginPath();
        ctx.strokeStyle = '#e5e6ec';
        ctx.moveTo(left, y(tick));
        ctx.lineTo(right, y(tick));
        ctx.stroke();
        ctx.fillText(tick, left - 7, y(tick) + 4);
      }
      const line = () => {
        ctx.moveTo(x(0), y(values[0].count));
        values.slice(1).forEach((value, index) => ctx.lineTo(x(index + 1), y(value.count)));
      };
      const fill = ctx.createLinearGradient(0, top, 0, bottom);
      fill.addColorStop(0, '#a7e4e8');
      fill.addColorStop(1, '#eaf9fa');
      ctx.beginPath();
      line();
      ctx.lineTo(right, bottom);
      ctx.lineTo(left, bottom);
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
      ctx.beginPath();
      line();
      ctx.strokeStyle = '#087b88';
      ctx.lineWidth = 2;
      ctx.lineJoin = 'round';
      ctx.stroke();
      ctx.fillStyle = '#656572';
      const labels = width < 390 ? 3 : 5;
      for (let label = 0; label < labels; label++) {
        const index = Math.round(label * (values.length - 1) / (labels - 1));
        ctx.textAlign = label === 0 ? 'left' : label === labels - 1 ? 'right' : 'center';
        ctx.fillText(values[index].label, x(index), height - 8);
      }
    };
    activityObserver = new ResizeObserver(draw);
    activityObserver.observe(graph);
    draw();
  }

  function dashboard() {
    const active = state.products.filter(product => product.active);
    const low = active.filter(product => stockQuantity(product) > 0 && stockQuantity(product) <= 5)
      .sort((left, right) => stockQuantity(left) - stockQuantity(right));
    const human = state.conversations.filter(conversation => !conversation.automation_enabled).length;
    const audit = activityBuckets(activityDays);
    const shown = audit.reduce((sum, value) => sum + value.count, 0);
    const account = state.accounts[0];
    const handle = account?.username ? '@' + account.username.replace(/^@/, '') : '';
    const spotlight = active.find(product => product.image_url) || active[0];
    const fallback = state.automation?.llm_available === false ? 'Unavailable' : state.automation?.llm_enabled ? 'On' : 'Off';
    const metric = (tone, label, value, note, tab, filter = '') => `<button type="button" class="pulse-metric ${tone}" data-go="${tab}" data-view-filter="${filter}"><span>${label} <span aria-hidden="true">→</span></span><strong>${value}</strong><small>${note}</small></button>`;

    return `<div class="pulse-overview">
      <header class="pulse-heading">
        <div><p>${esc(new Intl.DateTimeFormat(undefined,{weekday:'long',month:'long',day:'numeric'}).format(new Date()))}</p>
          <h1>Welcome back${handle ? `, <span>${esc(handle)}</span>` : ''}</h1>
        </div>
        <button class="btn primary" type="button" data-add-product>+ Add product</button>
      </header>
      <div class="pulse-grid">
        <div class="pulse-main">
          <section class="pulse-metrics" aria-label="Workspace totals">
            ${metric('pulse-lilac', 'Conversations', state.conversations.length, 'Instagram inbox', 'conversations')}
            ${metric('pulse-mint', 'Team queue', human, 'Assigned to your team', 'conversations', 'manual')}
            ${metric('pulse-neutral', 'Active products', active.length, `${low.length} low stock`, 'catalogue', 'active')}
          </section>
          <section class="pulse-card" aria-labelledby="pulse-activity-title">
            <header class="pulse-panel-head">
              <div><h2 id="pulse-activity-title">Inbox activity</h2><p>By each conversation’s latest update</p></div>
              <div class="pulse-segment" aria-label="Activity period">
                ${[7,30].map(days => `<button type="button" data-activity-days="${days}" aria-pressed="${days === activityDays}">${days} days</button>`).join('')}
              </div>
            </header>
            <p class="pulse-chart-total"><strong>${shown}</strong> ${shown === 1 ? 'conversation' : 'conversations'}</p>
            ${shown ? `<canvas id="activityGraph" aria-hidden="true"></canvas><ul class="visually-hidden" aria-label="Daily conversation counts">${audit.map(value => `<li>${esc(value.label)}: ${value.count}</li>`).join('')}</ul>` : '<p class="pulse-empty">No conversation updates in this period.</p>'}
          </section>
          <section class="pulse-card" aria-labelledby="pulse-recent-title">
            <header class="pulse-panel-head"><h2 id="pulse-recent-title">Recent conversations</h2><button class="pulse-link" type="button" data-go="conversations">Open inbox <span aria-hidden="true">→</span></button></header>
            ${state.conversations.slice(0,3).map(conversation => `<button class="pulse-list-row" type="button" data-open-convo="${esc(conversation.id)}">
              <span class="pulse-avatar" aria-hidden="true">${esc((conversation.sender_username || 'Instagram').charAt(0).toUpperCase())}</span>
              <span class="pulse-row-text"><strong>${esc(senderLabel(conversation))}</strong><small>${esc(date(conversation.updated_at))}</small></span>
              <span class="pulse-status">${conversation.automation_enabled ? 'Automated' : 'Team reply'}</span>
            </button>`).join('') || '<p class="pulse-empty">No conversations yet.</p>'}
          </section>
        </div>
        <aside class="pulse-aside" aria-label="Catalogue and channels">
          ${spotlight ? `<button type="button" class="pulse-feature" data-overview-product="${esc(spotlight.id)}" aria-label="Edit ${esc(spotlight.name)}">
            <span class="pulse-feature-picture">${spotlight.image_url ? `<img src="${esc(spotlight.image_url)}" alt="" decoding="async">` : '<span aria-hidden="true">Open catalogue</span>'}</span>
            <span class="pulse-feature-detail"><span><small>From your catalogue</small><strong>${esc(spotlight.name)}</strong></span><span aria-hidden="true">→</span></span>
          </button>` : '<section class="pulse-card"><header class="pulse-panel-head"><h2>Catalogue</h2></header><p class="pulse-empty">Add your first product to the catalogue.</p><button type="button" class="pulse-link" data-add-product>Add product →</button></section>'}
          <section class="pulse-card" aria-labelledby="pulse-stock-title">
            <header class="pulse-panel-head"><h2 id="pulse-stock-title">Stock watch</h2><button type="button" class="pulse-link" data-go="catalogue" data-view-filter="low">View low stock</button></header>
            ${low.slice(0,3).map(product => `<button class="pulse-list-row" type="button" data-overview-product="${esc(product.id)}" aria-label="Edit ${esc(product.name)}">
              <span class="pulse-avatar pulse-thumb">${product.image_url ? `<img src="${esc(product.image_url)}" alt="" loading="lazy">` : esc((product.name || 'P').charAt(0))}</span>
              <span class="pulse-row-text"><strong>${esc(product.name)}</strong></span>
              <span class="pulse-status pulse-low">${stockQuantity(product)} left</span>
            </button>`).join('') || '<p class="pulse-empty">No active products are low in stock.</p>'}
          </section>
          <section class="pulse-card pulse-channel" aria-labelledby="pulse-channel-title">
            <header class="pulse-panel-head"><div><h2 id="pulse-channel-title">Instagram</h2><p>${esc(handle || 'Account setup')}${account ? account.webhook_subscribed ? ' · Messaging active' : ' · Setup needed' : ''}</p></div>
              <button class="pulse-link" type="button" data-go="instagram">${account ? 'Manage' : 'Connect'} <span aria-hidden="true">→</span></button></header>
            <div class="switchline"><strong>Automatic replies</strong><button class="toggle ${state.automation?.automation_enabled ? 'on' : ''}" data-toggle-auto aria-label="DM automation" role="switch" aria-checked="${Boolean(state.automation?.automation_enabled)}"><span></span></button></div>
            <div class="switchline"><strong>AI fallback</strong><span class="sub">${fallback}</span></div>
          </section>
        </aside>
      </div>
    </div>`;
  }

  const cataloguePageSize = 25;
  let cataloguePage = 1;
  let catalogueEditorRequest;

  function filteredCatalogue(){const q=(window.catalogueQuery||'').toLowerCase();return state.products.filter(p=>(catalogueStockFilter === 'all' || (p.active && (catalogueStockFilter !== 'low' || (stockQuantity(p) > 0 && stockQuantity(p) <= 5)))) && (p.name+' '+(p.sku||'')+' '+(p.category||'')+' '+(p.subcategory||'')+' '+(p.product_type||'')+' '+(p.department||'')+' '+(p.target_gender||'')).toLowerCase().includes(q));}
  function catalogueRows(ps){
    return ps.map(p=>`<tr><td class="catalogue-product"><div class="product-cell">${p.image_url ? `<img class="thumb" alt="" width="48" height="48" loading="lazy" decoding="async" src="${esc(p.image_url)}">` : '<span class="thumb catalogue-placeholder" aria-hidden="true"></span>'}<div><strong>${esc(p.name)}</strong><div class="sub">${esc([p.department,p.category,p.subcategory,p.product_type].filter(Boolean).join(' / ')||'Uncategorised')} · ${esc(p.sku||'No SKU')}</div></div></div></td><td data-label="Price">${p.sale_price?`<strong>${money(p.sale_price)}</strong><div class="sub" style="text-decoration:line-through">${money(p.price)}</div>`:money(p.price)}</td><td data-label="Stock">${p.quantity}<div class="sub">${p.stock?'Available':'Out of stock'}</div></td><td data-label="Status"><span class="badge ${p.active?'green':'red'}">${p.active?'Active':'Paused'}</span></td><td data-label="Instagram">${p.instagram_media_id?'<span class="badge green">Mapped</span>':'<span class="badge">Not mapped</span>'}</td><td class="catalogue-actions"><button class="btn" data-edit="${p.id}">Edit</button></td></tr>`).join('')||'<tr><td colspan="6"><div class="empty">No products found.</div></td></tr>';
  }

  function productCountLabel(count) { return count + (count === 1 ? ' product' : ' products'); }

  function catalogueSlice(products) {
    cataloguePage = Math.min(cataloguePage, Math.max(1, Math.ceil(products.length / cataloguePageSize)));
    return products.slice((cataloguePage - 1) * cataloguePageSize, cataloguePage * cataloguePageSize);
  }

  function cataloguePager(products) {
    const pages = Math.max(1, Math.ceil(products.length / cataloguePageSize));
    return `<button class="btn" data-catalogue-page="-1" ${cataloguePage === 1 ? 'disabled' : ''}>Previous</button>
      <span role="status">Page ${cataloguePage} of ${pages}</span>
      <button class="btn" data-catalogue-page="1" ${cataloguePage === pages ? 'disabled' : ''}>Next</button>`;
  }

  function catalogue() {
    const products = filteredCatalogue();
    return `<header class="overview-heading"><h1>Products</h1><button class="btn primary" data-add-product>Add product</button></header>
      <section class="card workspace-panel catalogue-panel" aria-label="Product catalogue">
        <div class="catalogue-toolbar">
          <label class="catalogue-search"><span class="search-glyph" aria-hidden="true"></span><input class="input search" id="productSearch" aria-label="Search products" value="${esc(window.catalogueQuery || '')}" placeholder="Search products or SKU"></label>
          <select class="select pulse-stock-filter" id="catalogueStockFilter" aria-label="Filter stock">${[['all','All products'],['active','Active'],['low','Low stock']].map(([key,label])=>`<option value="${key}" ${catalogueStockFilter === key ? 'selected' : ''}>${label}</option>`).join('')}</select>
          <span class="sub" id="catalogueCount" aria-live="polite">${productCountLabel(products.length)}</span>
          <div class="workspace-actions"><button class="btn" data-refresh>Refresh</button><button class="btn" data-visual-reindex>Reindex image search</button></div>
        </div>
        <div class="table-wrap"><table class="table catalogue-table" aria-label="Products">
          <thead><tr><th>Product</th><th>Price</th><th>Stock</th><th>Status</th><th>Instagram</th><th><span class="visually-hidden">Actions</span></th></tr></thead>
          <tbody id="catalogueRows">${catalogueRows(catalogueSlice(products))}</tbody>
        </table></div>
        <nav class="workspace-pagination" id="cataloguePager" aria-label="Catalogue pages">${cataloguePager(products)}</nav>
      </section>`;
  }

  function inbox() {
    const conversations = state.conversations.filter(item => inboxFilter === 'all' || !item.automation_enabled);
    const selected = conversations.find(item => item.id === state.selected) || conversations[0];
    state.selected = selected?.id || null;
    return `<header class="overview-heading"><h1>Inbox</h1><button class="btn" data-refresh>Refresh</button></header>
      <div class="inbox workspace-inbox ${selected && state.mobileThreadOpen ? 'show-thread' : ''}">
        <section class="conversation-list" aria-labelledby="inbox-list-title">
          <header class="conversation-list-head"><h2 id="inbox-list-title">Conversations</h2><span class="sub" id="pulseInboxCount" aria-live="polite">${conversations.length}</span></header>
          <label class="catalogue-search pulse-inbox-search"><input class="input" id="pulseInboxSearch" type="search" aria-label="Search conversations" placeholder="Find a customer" value="${esc(inboxQuery)}"></label>
          <div class="pulse-segment pulse-inbox-filter" aria-label="Filter conversations">${Object.entries(inboxFilters).map(([key,label])=>`<button type="button" data-inbox-filter="${key}" aria-pressed="${inboxFilter === key}">${label}</button>`).join('')}</div>
          ${conversations.map(item => `<button type="button" class="conversation ${selected?.id === item.id ? 'selected' : ''}" data-select-convo="${esc(item.id)}" data-sender="${esc(senderLabel(item))}" ${selected?.id === item.id ? 'aria-current="true"' : ''}>
            <span class="overview-avatar" aria-hidden="true">${esc((item.sender_username || 'Instagram').charAt(0).toUpperCase())}</span>
            <span class="inbox-row-detail"><span class="conversation-top"><span class="conversation-name">${esc(senderLabel(item))}</span><span class="thread-status ${item.automation_enabled ? 'automatic' : 'manual'}">${item.automation_enabled ? 'Automated' : 'Human'}</span></span>
            <span class="conversation-preview">${item.context?.product_id ? 'Product enquiry' : 'Instagram DM'}${item.updated_at ? ' · ' + esc(date(item.updated_at)) : ''}</span></span>
          </button>`).join('')}<p class="pulse-empty" id="pulseInboxEmpty" hidden>No matching conversations.</p>
        </section>
        <section class="thread" aria-label="Conversation">${selected ? thread(selected) : '<div class="empty">Select a conversation.</div>'}</section>
      </div>`;
  }

  function thread(conversation) {
    return `<header class="thread-head">
      <button type="button" class="btn inbox-back" data-inbox-back><span aria-hidden="true">← </span>Inbox</button>
      <div class="thread-contact"><span class="overview-avatar" aria-hidden="true">${esc((conversation.sender_username || 'Instagram').charAt(0).toUpperCase())}</span><div><strong>${esc(senderLabel(conversation))}</strong><div class="sub">${conversation.automation_enabled ? 'Automation active' : 'Human takeover'}</div></div></div>
      <div class="thread-action">${conversation.automation_enabled ? `<button class="btn" data-take="${esc(conversation.id)}">Take over</button>` : `<button class="btn success" data-resume="${esc(conversation.id)}">Resume automation</button>`}</div>
    </header><div class="messages" id="messages"><div class="empty">Loading messages.</div></div>
    <form class="composer" id="replyForm"><textarea class="textarea" id="replyText" rows="1" aria-label="Reply" placeholder="Write a reply…" required></textarea><button class="btn primary" type="submit">Send</button></form>`;
  }

  function instagram() {
    const account = state.accounts[0];
    const config = state.metaConfig || {};
    const stateLabel = account ? (account.webhook_subscribed ? 'Messaging active' : 'Messaging setup needed') : 'No account connected';
    const secretField = (name, label, saved, placeholder, required = false) => `<div class="field">
      <label for="${name}">${label}</label>
      <input class="input" id="${name}" name="${name}" type="password" autocomplete="new-password" placeholder="${saved ? 'Saved · leave blank to keep' : placeholder}" ${required && !saved ? 'required' : ''}>
    </div>`;

    return `<header class="overview-heading"><h1>Instagram connection</h1></header>
      <section class="card workspace-panel connection-panel" aria-labelledby="instagram-account-title">
        <div class="connection-identity">
          <span class="connection-icon" aria-hidden="true"><span></span></span>
          <div><h2 id="instagram-account-title">${account ? '@' + esc(account.username) : 'Connect your account'}</h2><span class="connection-status ${account?.webhook_subscribed ? 'active' : ''}">${stateLabel}</span></div>
        </div>
        <dl class="connection-facts">
          <div><dt>Instagram Business Login</dt><dd>${config.instagram_login_enabled ? 'Available' : 'Unavailable'}</dd></div>
          <div><dt>Incoming messages</dt><dd>${account?.webhook_subscribed ? 'Subscribed' : account ? 'Subscription needed' : 'Awaiting connection'}</dd></div>
        </dl>
        <div class="connection-body">
          ${!account ? `<p class="sub">${config.instagram_login_enabled ? 'Use an Instagram Business or Creator account and allow messaging access.' : 'Ask your Meridin administrator to enable Instagram Business Login, or use manual setup.'}</p>` : ''}
          <div class="workspace-actions">
            ${account && !account.webhook_subscribed ? `<button class="btn primary" type="button" data-subscribe="${esc(account.id)}">Enable messaging</button>` : ''}
            ${config.instagram_login_enabled ? `<button class="btn ${account ? '' : 'primary'}" type="button" data-instagram-oauth>${account ? 'Reconnect Instagram' : 'Continue with Instagram'}</button>` : ''}
          </div>
        </div>
      </section>
      <details class="card workspace-panel connection-advanced">
        <summary><span>Advanced manual setup</span><span class="disclosure-glyph" aria-hidden="true"></span></summary>
        <section class="connection-form">
          <h2>Meta app settings</h2>
          <form id="clientMetaForm">
            <div class="form-grid">
              <div class="field"><label for="metaAppId">App ID</label><input class="input" id="metaAppId" name="app_id" required value="${esc(config.app_id || '')}" autocomplete="off"></div>
              ${secretField('app_secret','App secret',config.app_secret_set,'Paste Meta App secret',true)}
              ${secretField('verify_token','Verify token',config.verify_token_set,'Choose a private verify token',true)}
              <div class="field"><label for="metaWebhookUrl">Callback URL</label><input class="input" id="metaWebhookUrl" readonly value="${esc(config.webhook_url || '')}"><button class="btn" type="button" data-copy-meta-url="webhook">Copy Callback URL</button></div>
            </div>
            <p class="sub">Use the App ID and secret from Meta App Settings. Add the callback URL and the same verify token in Meta Webhooks.</p>
            <button class="btn primary">Save Meta app settings</button>
          </form>
        </section>
        <section class="connection-form">
          <h2>Instagram API credentials</h2>
          <form id="manualInstagramForm">
            <div class="form-grid">
              <div class="field"><label for="manualAccountId">Instagram User ID</label><input class="input" id="manualAccountId" name="instagram_user_id" required value="${esc(account?.instagram_user_id || '')}" autocomplete="off"></div>
              <div class="field"><label for="manualUsername">Instagram username</label><input class="input" id="manualUsername" name="username" required value="${esc(account?.username || state.client?.instagram_username || '')}" autocomplete="off"></div>
              ${secretField('access_token','Access token',Boolean(account?.access_token_set || account?.token_saved || account?.id),'Paste the Instagram API access token',!account)}
            </div>
            <p class="sub">Use the professional account ID and API access token from Meta. Enter the username without @.</p>
            <div class="workspace-actions"><button class="btn primary">Save Instagram credentials</button>${account?.webhook_subscribed && !config.instagram_login_enabled ? `<button class="btn" type="button" data-subscribe="${esc(account.id)}">Re-enable messaging</button>` : ''}</div>
          </form>
        </section>
        <section class="connection-form">
          <h2>Finish setup in Meta</h2>
          <p class="sub">Subscribe to the messages webhook field, then send a DM from a separate account to check delivery.</p>
        </section>
      </details>`;
  }

  async function loadKnowledge(){state.knowledgeDocs=await api('/api/knowledge')}
  async function loadAiAnalytics(){[state.aiAnalytics,state.aiEvaluations]=await Promise.all([api('/api/ai/analytics?days=30'),api('/api/ai/evaluations?days=30&limit=30')])}
  function knowledge(){return `<div class="page-head"><div><h1 class="page-title">Knowledge base</h1></div><button class="btn" data-refresh-knowledge>Refresh</button></div><div class="grid two"><div class="card"><h3>Add a knowledge document</h3><form id="knowledgeForm"><div class="field"><label>Title</label><input class="input" name="title" required maxlength="200" placeholder="Return and exchange policy"></div><div class="field"><label>Category</label><select class="select" name="category"><option value="faq">FAQ</option><option value="delivery">Delivery</option><option value="returns">Returns</option><option value="exchange">Exchange</option><option value="payment">Payment</option><option value="sizing">Sizing</option><option value="business">Business information</option></select></div><div class="field"><label>Tags (comma-separated)</label><input class="input" name="tags_text" placeholder="return, exchange, 7 days"></div><div class="field"><label>Approved answer / policy</label><textarea class="textarea" name="content" required rows="7" maxlength="12000" placeholder="Write the exact policy the store has approved. Avoid ambiguous promises."></textarea></div><button class="btn primary">Save document</button></form><div class="sub" style="margin-top:12px">RAG uses a lightweight lexical retriever. Product price and stock continue to come from the catalogue, not these documents.</div></div><div class="card"><h3>Saved documents (${state.knowledgeDocs.length})</h3>${state.knowledgeDocs.map(d=>`<div class="knowledge-row"><div style="display:flex;justify-content:space-between;gap:8px"><strong>${esc(d.title)}</strong><button class="btn" data-delete-knowledge="${esc(d.id)}">Delete</button></div><div class="sub">${esc(d.category)} · ${esc((d.tags||[]).join(', '))}</div><p style="white-space:pre-wrap">${esc(d.content)}</p></div>`).join('')||'<div class="empty">No knowledge documents yet. Add your approved delivery, return, payment and FAQ answers.</div>'}</div></div>`}
  const expandedAiSections = new Set();

  function aiQuality() {
    const analytics = state.aiAnalytics || {};
    const quality = analytics.reviewed_quality || {};
    const processed = analytics.summary?.message_processed || {};
    const usage = analytics.usage?.monthly || {};
    const evaluations = state.aiEvaluations || [];
    const accuracy = quality.intent_accuracy == null ? '—' : Math.round(quality.intent_accuracy * 100) + '%';
    const metrics = [
      ['Messages processed', processed.count || 0],
      ['Reviewed intent accuracy', accuracy]
    ];
    const section = (id, title, content) => `
      <details class="ai-detail" name="ai-quality-details" data-ai-section="${id}" ${expandedAiSections.has(id) ? 'open' : ''}>
        <summary><strong>${title}</strong><span class="disclosure-glyph" aria-hidden="true"></span></summary>
        <div class="ai-detail-body" role="region" aria-label="${title}" tabindex="0">${content}</div>
      </details>`;
    const distribution = (items, key, empty) => items?.map(item =>
      `<div class="switchline"><span>${esc(item[key] || 'unknown')}</span><strong>${esc(item.count)}</strong></div>`
    ).join('') || `<p class="sub">${empty}</p>`;

    return `<header class="overview-heading ai-heading">
      <div><h1>AI quality &amp; usage</h1><div class="sub">Last ${esc(analytics.period_days || 30)} days</div></div>
      <button class="btn" data-refresh-ai>Refresh</button>
    </header>
    <div class="card ai-sections">
      <dl class="ai-metrics">
        ${metrics.map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}
      </dl>
      ${section('review', 'Review conversations', `
        <p class="sub">Intent accuracy uses only human-reviewed events (${esc(quality.reviewed || 0)} reviewed).</p>
        ${evaluations.map(e => `
          <div class="knowledge-row"><div class="sub">${date(e.created_at)} · ${esc(e.intent)} · confidence ${Math.round(Number(e.confidence||0)*100)}%</div>
            <div style="margin-top:6px"><strong>Customer:</strong> ${esc(e.customer_text||'')}</div>
            <div style="margin-top:5px"><strong>Meridin:</strong> ${esc(e.reply_text||'')}</div>
            <div style="display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap"><span class="sub">Intent review: ${e.intent_correct===true?'Correct':e.intent_correct===false?'Incorrect':'Not reviewed'}</span>
              <button class="btn" data-review-event="${esc(e.id)}" data-review-value="true">Intent correct</button>
              <button class="btn" data-review-event="${esc(e.id)}" data-review-value="false">Intent incorrect</button>
            </div>
          </div>`).join('')||'<div class="empty">No recent evaluation events yet. Send test messages to start collecting quality data.</div>'}
      `)}
      ${section('breakdown', 'Metrics breakdown', `
        <div class="ai-breakdown">
          <section><h3>Response time</h3><p>${Math.round(processed.avg_response_latency_ms || 0)} ms average</p></section>
          <section><h3>Intents</h3>${distribution(analytics.intents, 'intent', 'No processed messages yet.')}</section>
          <section><h3>Outcomes</h3>${distribution(analytics.outcomes, 'status', 'No outcomes yet.')}</section>
          <section><h3>LLM usage this month</h3><p>${Number(usage.llm_total_tokens || 0).toLocaleString()} tokens · ${esc(usage.llm_requests || 0)} requests</p>
            <p class="sub">${usage.llm_cost_rates_configured ? `Estimated cost $${Number(usage.llm_estimated_cost_usd || 0).toFixed(4)}` : 'Cost rate not configured'}</p>
          </section>
        </div>
      `)}
    </div>`;
  }

  function automationSwitch(id, label, description, enabled, unavailable=false){
    return `<div class="switchline"><div><strong>${label}</strong><div class="sub" id="${id}Help">${description}</div></div>
      <div class="switch-control"><span>${unavailable?'Unavailable':enabled?'On':'Off'}</span>
        <button type="button" class="toggle ${enabled&&!unavailable?'on':''}" id="${id}" role="switch"
          aria-label="${label}" aria-describedby="${id}Help" aria-checked="${enabled&&!unavailable}" ${unavailable?'disabled':''}><span></span></button>
      </div></div>`;
  }

  function bindAutomationSwitch(id, key){
    const button=$(id);
    if(!button||button.disabled)return;
    button.onclick=async()=>{
      const enabled=!state.automation?.[key];
      button.disabled=true;
      try {
        await api('/api/clients/automation-settings',{method:'PATCH',body:JSON.stringify({[key]:enabled})});
        state.automation={...state.automation,[key]:enabled};
        button.classList.toggle('on',enabled);
        button.setAttribute('aria-checked',String(enabled));
        button.previousElementSibling.textContent=enabled?'On':'Off';
        toast('Automation setting saved');
      } catch(error) {
        toast(error.message);
      } finally {
        button.disabled=false;
      }
    };
  }

  function settings() {
    const business = state.business || {};
    const automation = state.automation || {};
    const options = (values, selected) => [...new Set([...values, ...(selected ? [selected] : [])])]
      .map(value => `<option${value === selected ? ' selected' : ''}>${esc(value)}</option>`).join('');
    return `<header class="overview-heading"><h1>Settings</h1><button class="btn primary" data-save-settings>Save changes</button></header>
      <div class="settings-panels">
        <section class="card workspace-panel business-panel" aria-labelledby="business-heading">
          <header class="workspace-panel-head"><h2 id="business-heading">Business information</h2></header>
          <div class="business-fields form-grid">
            <div class="field"><label for="location">Location</label><input class="input" id="location" value="${esc(business.location || '')}"></div>
            <div class="field"><label for="hours">Business hours</label><input class="input" id="hours" value="${esc(business.business_hours || '')}"></div>
            <div class="field"><label for="contact">Contact</label><input class="input" id="contact" value="${esc(business.contact || '')}"></div>
            <div class="field"><label for="language">Language</label><select class="select" id="language">${options(['English','Malayalam','Manglish','English + Malayalam'], business.language || automation.language)}</select></div>
            <div class="field full"><label for="businessInfo">About the business</label><textarea class="textarea" id="businessInfo" rows="4">${esc(business.business_information || '')}</textarea></div>
            <div class="field full"><label for="delivery">Delivery information</label><textarea class="textarea" id="delivery" rows="3">${esc(business.delivery_info || '')}</textarea></div>
          </div>
        </section>
        <section class="card workspace-panel automation-panel" aria-labelledby="settings-automation-heading">
          <header class="workspace-panel-head"><h2 id="settings-automation-heading">Automation</h2></header>
          ${automationSwitch('autoToggle','DM automation','Automatically reply to incoming Instagram messages.',Boolean(automation.automation_enabled))}
          ${automationSwitch('llmToggle','AI model',automation.llm_available === false ? 'Ask your Meridin administrator to enable the LLM provider.' : 'Use the AI model with the conversation history mode below.',Boolean(automation.llm_enabled),automation.llm_available === false)}
          <div class="automation-fields">
            <div class="field">
              <label for="llmHistoryMode">AI conversation history</label>
              <select class="select" id="llmHistoryMode" aria-describedby="llmHistoryHelp">
                <option value="recent" ${automation.llm_history_mode === 'full' ? '' : 'selected'}>Recent history · AI fallback</option>
                <option value="full" ${automation.llm_history_mode === 'full' ? 'selected' : ''}>Full history · AI on every text message</option>
              </select>
              <small class="sub" id="llmHistoryHelp">With AI enabled, Full history sends all saved messages from the current Instagram chat to the configured AI provider. Provider limits can affect long chats.</small>
            </div>
            <div class="field"><label for="tone">Response tone</label><select class="select" id="tone">${options(['Friendly','Professional','Minimal','Warm','Casual'], automation.tone || business.tone)}</select></div>
            <div class="field"><label for="threshold">Minimum local intent confidence</label><input class="input" id="threshold" type="number" min="0" max="1" step="0.01" value="${esc(automation.low_confidence_threshold ?? .65)}"></div>
          </div>
        </section>
      </div>`;
  }

  function optionChoices(type, selected=''){
    const list=state.catalogueOptions?.[type]||[];const values=list.map(x=>x.value);if(selected&&!values.includes(selected))values.unshift(selected);
    return `<option value="">Select ${esc(type.replaceAll('_',' '))}</option>`+values.map(v=>`<option value="${esc(v)}" ${selected===v?'selected':''}>${esc(v)}</option>`).join('');
  }
  function multiOptionField(type,name,selected=[]){
    const list=state.catalogueOptions?.[type]||[];const current=Array.isArray(selected)?selected:[];const values=[...list.map(x=>x.value)];current.forEach(v=>{if(v&&!values.includes(v))values.unshift(v)});
    if(!values.length)return `<div class="field"><label>${esc(type==='color'?'Colours':'Sizes')} (comma-separated)</label><input class="input" name="${name}_text" value="${esc(current.join(', '))}" placeholder="${type==='color'?'Black, Blue':'S, M, L, XL'}"></div>`;
    return `<div class="field"><label>${esc(type==='color'?'Colours':'Sizes')} (select multiple)</label><select class="select" name="${name}" multiple size="4">${values.map(v=>`<option value="${esc(v)}" ${current.includes(v)?'selected':''}>${esc(v)}</option>`).join('')}</select><small class="sub">Use Ctrl (Windows) to select multiple values.</small></div>`;
  }
  let apparelTaxonomy = window.MERIDIN_CLOTHING_TAXONOMY || {};
  let variantPresets = window.MERIDIN_VARIANT_PRESETS || {};
  function categoryChildren(node){
    if(Array.isArray(node)) return node;
    if(node && typeof node==='object') return Object.keys(node);
    return [];
  }
  function categoryNodeAtPath(path){
    let node=apparelTaxonomy;
    for(const part of path){ if(Array.isArray(node)){ node=node.includes(part)?[]:[]; } else { node=node?.[part] ?? []; } }
    return node;
  }
  function renderCategoryMenu(node, prefix=[], selectedPath=[], expandedPaths=new Set()){
    const entries=categoryChildren(node);
    return `<ul class="category-menu-list">${entries.map(name=>{const next=Array.isArray(node)?[]:(node?.[name]??[]);const children=categoryChildren(next);const full=[...prefix,name];const key=JSON.stringify(full);const selected=full.length<=selectedPath.length&&full.every((v,i)=>selectedPath[i]===v);const expanded=expandedPaths.has(key);return `<li class="category-menu-item ${children.length?'has-children':''} ${selected?'is-selected':''} ${expanded?'is-expanded':''}"><div class="category-menu-row"><button type="button" class="category-menu-label" data-category-pick="${esc(key)}">${esc(name)}</button>${children.length?`<button type="button" class="category-menu-arrow" data-category-expand="${esc(key)}" aria-label="Show ${esc(name)} subcategories" aria-expanded="${expanded}">${expanded?'?':'>'}</button>`:''}</div>${children.length&&expanded?`<div class="category-submenu">${renderCategoryMenu(next,full,selectedPath,expandedPaths)}</div>`:''}</li>`}).join('')}</ul>`;
  }
  function autoSku(title,suffix='AUTO'){const base=String(title||'PRODUCT').normalize('NFKD').replace(/[^a-zA-Z0-9]+/g,'-').replace(/^-|-$/g,'').toUpperCase().slice(0,18)||'PRODUCT';return `MER-${base}-${suffix}`}
  function parseVariantLines(v){return String(v||'').split(',').map(x=>x.trim()).filter(Boolean)}
  function normalizeVariantOptions(options){return (options||[]).filter(o=>o&&o.name&&Array.isArray(o.values)&&o.values.length).map(o=>({name:String(o.name).trim(),values:[...new Set(o.values.map(v=>String(v).trim()).filter(Boolean))]})).filter(o=>o.name&&o.values.length).slice(0,3)}
  function buildVariantCombos(options){
    let combos=[{}];
    for(const option of normalizeVariantOptions(options)){
      const next=[];
      for(const combo of combos) for(const value of option.values){next.push({...combo,[option.name]:value});if(next.length>=100)break}
      combos=next.slice(0,100);
    }
    return combos;
  }
  function renderVariantOptionEditor(options, existingVariants=[]){
    const opts=(options||[]).filter(o=>o&&o.name).slice(0,3).map(o=>({name:String(o.name).trim()||'Custom',values:[...new Set((Array.isArray(o.values)?o.values:[]).map(v=>String(v).trim()).filter(Boolean))]}));const combos=buildVariantCombos(opts.filter(o=>o.values.length));
    const variantRows=combos.map((combo,i)=>{const existing=(existingVariants||[]).find(v=>opts.every(o=>String(v.options?.[o.name]??'')===String(combo[o.name]??'')))||{};return `<tr><td><strong>${esc(opts.map(o=>combo[o.name]).filter(Boolean).join(' / ')||`Variant ${i+1}`)}</strong></td><td><input class="input variant-sku" data-variant-index="${i}" value="${esc(existing.sku||'')}" placeholder="Auto SKU"></td><td><input class="input variant-price" data-variant-index="${i}" type="number" min="0" step="0.01" value="${existing.price??''}" placeholder="Product price"></td><td><input class="input variant-qty" data-variant-index="${i}" type="number" min="0" value="${existing.quantity??0}"></td></tr>`}).join('');
    const optionNames=Object.keys(variantPresets).filter(n=>n.toLowerCase()!=='target gender'&&!opts.some(o=>o.name.toLowerCase()===n.toLowerCase()));
    const optionCards=opts.map((o,i)=>{const values=variantPresets[o.name]||[];const selected=new Set(o.values);return `<div class="variant-option-card" data-option-index="${i}"><div class="variant-option-card-head"><label for="variantOptionSelect${i}">Option ${i+1}</label><button type="button" class="btn variant-remove" data-remove-option="${i}">Remove</button></div><select class="select variant-option-name" id="variantOptionSelect${i}" data-option-index="${i}">${Object.keys(variantPresets).filter(n=>n.toLowerCase()!=='target gender').map(n=>`<option value="${esc(n)}" ${n.toLowerCase()===o.name.toLowerCase()?'selected':''}>${esc(n)}</option>`).join('')}</select><div class="variant-values-heading">Select values</div><div class="variant-values-checklist">${values.map(v=>`<label class="variant-value-check"><input type="checkbox" data-option-value-index="${i}" value="${esc(v)}" ${selected.has(v)?'checked':''}><span>${esc(v)}</span></label>`).join('')}</div><div class="variant-selected-summary">${o.values.length?`${o.values.length} value${o.values.length===1?'':'s'} selected`:'Select one or more values above.'}</div></div>`}).join('');
    return `<div class="variant-builder"><div class="variant-options-list">${optionCards}</div><div class="variant-add-row">${opts.length<3?`<div class="variant-add-control"><label for="newVariantOption">Add another option</label><select class="select" id="newVariantOption"><option value="">Choose option.</option>${optionNames.map(n=>`<option value="${esc(n)}">${esc(n)}</option>`).join('')}</select></div><button type="button" class="btn" data-add-variant-option ${opts.length>=3?'disabled':''}>+ Add option</button>`:'<div class="sub">You can add up to 3 options.</div>'}</div><div class="sub" style="margin-top:8px">${combos.length?`${combos.length} variant combination${combos.length===1?'':'s'} generated (up to 100 shown).`:'Add an option and select its values to create variants.'}</div>${combos.length?`<div class="variant-table-wrap"><table class="table variant-table"><thead><tr><th>Variant</th><th>SKU</th><th>Price (?)</th><th>Quantity</th></tr></thead><tbody>${variantRows}</tbody></table></div>`:''}</div>`;
  }
  async function openProductModal(product=null){
    if (!catalogueEditorRequest) {
      catalogueEditorRequest = Promise.all([api('/api/catalogue-config'), api('/api/catalogue-options')])
        .then(([cfg, options]) => {
          apparelTaxonomy = cfg.taxonomy || apparelTaxonomy;
          variantPresets = cfg.variant_presets || variantPresets;
          state.catalogueOptions = options;
        }).catch(() => { catalogueEditorRequest = null; });
    }
    await catalogueEditorRequest;
    const p=product||{};const m=document.createElement('div');m.className='modal-backdrop';
    const existingPath=Array.isArray(p.category_path)?p.category_path:[p.department,p.category,p.subcategory,p.product_type].filter(Boolean);
    const initialOptions=normalizeVariantOptions(p.variant_options?.length?p.variant_options:[...(p.sizes?.length?[{name:'Size',values:p.sizes}]:[]),...(p.colors?.length?[{name:'Color',values:p.colors}]:[])]);
    const path=[...existingPath];
    m.innerHTML=`<div class="modal product-editor-modal"><div class="modal-head"><div><div class="eyebrow">PRODUCT CATALOGUE</div><h2>${product?'Edit product':'Add product'}</h2></div><button class="icon-btn" data-close aria-label="Close">x</button></div><form id="productForm">
      <div class="shopify-product-layout"><div class="shopify-product-main">
        <section class="shopify-card"><div class="field"><label>Title</label><input class="input product-title-input" name="name" required maxlength="200" value="${esc(p.name||'')}" placeholder="e.g. Floral Cotton Kurti"></div><div class="field" style="margin-top:16px"><label>Description</label><textarea class="textarea" name="description" rows="6" placeholder="Describe the product, fit, fabric and key details.">${esc(p.description||'')}</textarea></div><div class="field target-gender-main" style="margin-top:16px"><label>Target gender</label><select class="select" name="target_gender"><option value="">Select gender</option>${(variantPresets['Target gender']||[]).map(v=>`<option value="${esc(v)}" ${p.target_gender===v?'selected':''}>${esc(v)}</option>`).join('')}</select></div></section>
        <section class="shopify-card"><div class="shopify-section-head"><div><h3>Category</h3><p>Choose a category to help organize your products and make them easier to find.</p></div></div><div class="category-path-selectors" id="categoryPathSelectors"></div><div class="category-path-summary" id="categoryPathSummary"></div><div class="field" style="margin-top:14px"><label>Brand</label><input class="input" name="brand" value="${esc(p.brand||'')}" placeholder="Brand name"></div></section>
        <section class="shopify-card"><div class="shopify-section-head"><div><h3>Media</h3><p>Add photos of this product</p></div></div><label class="product-upload-drop" for="productImageFile"><span class="upload-icon">+</span><strong>Add media</strong><span>JPEG, PNG or WebP · max 4 MB</span><input id="productImageFile" name="product_image_file" type="file" accept="image/jpeg,image/png,image/webp" hidden></label><div id="productImagePreviewWrap" class="product-image-preview-wrap" style="display:${p.image_url?'flex':'none'}"><img id="productImagePreview" src="${esc(p.image_url||'')}" alt="Product image preview"><div><strong id="productImagePreviewLabel">${p.image_url?'Current product image':'Selected image'}</strong><div class="sub">Product image</div></div></div><input type="hidden" name="existing_image_url" value="${esc(p.image_url||'')}"></section>
        <section class="shopify-card"><div class="shopify-section-head"><div><h3>Pricing</h3><p>Set the price customers will see</p></div></div><div class="form-grid"><div class="field"><label>Price (?)</label><input class="input" name="price" type="number" min="0" step="0.01" required value="${p.price??''}" placeholder="0.00"></div><div class="field"><label>Compare-at / sale price (?)</label><input class="input" name="sale_price" type="number" min="0" step="0.01" value="${p.sale_price??''}" placeholder="Optional"></div></div></section>
        <section class="shopify-card"><div class="shopify-section-head"><div><h3>Inventory</h3><p>Track stock for this product</p></div></div><div class="form-grid"><div class="field"><label>SKU <span class="sub">· generated automatically</span></label><input class="input" name="sku" value="${esc(p.sku||'')}" placeholder="Generated from product title" readonly></div><div class="field"><label>Available quantity</label><input class="input" name="quantity" type="number" min="0" value="${p.quantity??0}"></div></div></section>
        <section class="shopify-card"><div class="shopify-section-head"><div><h3>Variants</h3><p>Offer this product in different sizes, colors or other options.</p></div></div><div id="variantEditor"></div></section>

      </div><aside class="shopify-product-side"><section class="shopify-card"><div class="shopify-section-head"><h3>Status</h3></div><select class="select" name="status"><option value="active" ${(p.active!==false)?'selected':''}>Active</option><option value="draft" ${p.active===false?'selected':''}>Draft</option></select><p class="sub">Active products can be used by Meridin's Instagram automation.</p></section><section class="shopify-card"><div class="shopify-section-head"><h3>Organization</h3></div><div class="field"><label>Product type (optional)</label><input class="input" name="product_type_extra" value="${esc(p.product_type_extra||'')}" placeholder="e.g. Everyday wear"></div></section><section class="shopify-card"><div class="shopify-section-head"><h3>Search preview</h3></div><div class="sub">This product's title, description, category, options, price and stock can help Meridin answer customer DMs using your actual catalogue data.</div></section></aside></div>
      <div id="formError"></div><div class="product-editor-footer"><span class="sub">Changes are saved to this brand's catalogue.</span><div><button type="button" class="btn" data-close>Cancel</button> <button type="submit" class="btn primary">${product?'Save changes':'Save product'}</button></div></div></form></div>`;
    document.body.appendChild(m);m.querySelectorAll('[data-close]').forEach(x=>x.onclick=()=>m.remove());
    const imageInput=m.querySelector('#productImageFile'), previewWrap=m.querySelector('#productImagePreviewWrap'), preview=m.querySelector('#productImagePreview'), previewLabel=m.querySelector('#productImagePreviewLabel');
    imageInput.onchange=()=>{const file=imageInput.files?.[0];if(!file)return;if(!['image/jpeg','image/png','image/webp'].includes(file.type)){imageInput.value='';toast('Choose a JPEG, PNG or WebP image');return}if(file.size>4*1024*1024){imageInput.value='';toast('Image must be 4 MB or smaller');return}preview.src=URL.createObjectURL(file);previewLabel.textContent='Selected image (not uploaded yet)';previewWrap.style.display='flex'};
    let categoryPickerOpen=false;const expandedCategoryPaths=new Set();
    function renderCategoryPath(){
      const host=m.querySelector('#categoryPathSelectors');const selectedText=path.length?path[path.length-1]:'Choose department and category';
      host.innerHTML=`<div class="category-picker"><div class="category-picker-label">Department and category</div><button type="button" class="category-picker-trigger" id="categoryPickerTrigger" aria-expanded="${categoryPickerOpen}"><span>${esc(selectedText)}</span><span class="category-trigger-chevron">${categoryPickerOpen?'^':'?'}</span></button>${categoryPickerOpen?`<div class="category-picker-dropdown">${renderCategoryMenu(apparelTaxonomy,[],path,expandedCategoryPaths)}</div>`:''}</div>`;
      host.querySelector('#categoryPickerTrigger').onclick=()=>{categoryPickerOpen=!categoryPickerOpen;renderCategoryPath()};
      host.querySelectorAll('[data-category-expand]').forEach(btn=>btn.onclick=()=>{const key=btn.dataset.categoryExpand;if(expandedCategoryPaths.has(key))expandedCategoryPaths.delete(key);else expandedCategoryPaths.add(key);renderCategoryPath()});
      host.querySelectorAll('[data-category-pick]').forEach(btn=>btn.onclick=()=>{try{const picked=JSON.parse(btn.dataset.categoryPick);const node=categoryNodeAtPath(picked);if(categoryChildren(node).length){const key=JSON.stringify(picked);if(expandedCategoryPaths.has(key))expandedCategoryPaths.delete(key);else expandedCategoryPaths.add(key);renderCategoryPath();return}path.splice(0,path.length,...picked);categoryPickerOpen=false;expandedCategoryPaths.clear();renderCategoryPath()}catch{}});
      const summary=m.querySelector('#categoryPathSummary');summary.textContent=path.length?`${path[path.length-1]} in ${path[0]}`:'No category selected';
    }
    renderCategoryPath();
    let workingOptions=initialOptions;
    function renderVariantEditor(){
      const oldHost=m.querySelector('#variantEditor');const oldScroll=oldHost?.querySelector('.variant-values-checklist')?.scrollTop||0;
      oldHost.innerHTML=renderVariantOptionEditor(workingOptions,p.variants||[]);const host=oldHost;
      const checklist=host.querySelector('.variant-values-checklist');if(checklist)checklist.scrollTop=oldScroll;
      host.querySelectorAll('.variant-option-name').forEach(sel=>sel.onchange=()=>{const i=Number(sel.dataset.optionIndex);const name=sel.value;workingOptions[i]={name,values:[]};renderVariantEditor()});
      host.querySelectorAll('[data-option-value-index]').forEach(box=>box.onchange=()=>{const i=Number(box.dataset.optionValueIndex);const name=workingOptions[i].name;const selected=[...host.querySelectorAll(`[data-option-value-index="${i}"]:checked`)].map(x=>x.value);workingOptions[i].values=selected;renderVariantEditor()});
      host.querySelectorAll('[data-remove-option]').forEach(btn=>btn.onclick=()=>{workingOptions.splice(Number(btn.dataset.removeOption),1);renderVariantEditor()});
      const add=host.querySelector('[data-add-variant-option]');if(add)add.onclick=()=>{const sel=host.querySelector('#newVariantOption');if(!sel?.value)return;const name=sel.value;workingOptions.push({name,values:[]});renderVariantEditor()};
    }
    renderVariantEditor();
    const skuInput=m.querySelector('[name="sku"]');const skuSuffix=Math.random().toString(36).slice(2,6).toUpperCase();if(!p.sku)skuInput.value=autoSku(m.querySelector('[name="name"]').value,skuSuffix);m.querySelector('[name="name"]').addEventListener('input',()=>{if(!product)skuInput.value=autoSku(m.querySelector('[name="name"]').value,skuSuffix)});
    m.querySelector('form').onsubmit=async e=>{e.preventDefault();const form=e.target;const submit=form.querySelector('button[type="submit"]');submit.disabled=true;submit.textContent='Saving.';const f=new FormData(form);
      try{
        let imageUrl=p.image_url||'';const imageFile=imageInput.files?.[0];
        if(imageFile){submit.textContent='Uploading image.';const fd=new FormData();fd.append('file',imageFile);const response=await fetch('/api/products/upload-image',{method:'POST',headers:token()?{Authorization:`Bearer ${token()}`}:{},body:fd});let uploaded={};try{uploaded=await response.json()}catch{}if(!response.ok)throw new Error(uploaded.detail||`Image upload failed (${response.status})`);imageUrl=uploaded.url;}
        const opts=normalizeVariantOptions(workingOptions);const combos=buildVariantCombos(opts);const variants=combos.map((combo,i)=>({options:combo,sku:m.querySelector(`.variant-sku[data-variant-index="${i}"]`)?.value.trim()||`${f.get('sku')||'MER-PRODUCT'}-${String(i+1).padStart(3,'0')}`,price:m.querySelector(`.variant-price[data-variant-index="${i}"]`)?.value?Number(m.querySelector(`.variant-price[data-variant-index="${i}"]`).value):null,quantity:Number(m.querySelector(`.variant-qty[data-variant-index="${i}"]`)?.value||0)}));
                const pathValues=path.slice();const body={name:f.get('name'),sku:f.get('sku')||autoSku(f.get('name'),skuSuffix),price:Number(f.get('price')),sale_price:f.get('sale_price')?Number(f.get('sale_price')):null,department:pathValues[0]||p.department||'',category:pathValues[1]||p.category||'',subcategory:pathValues[2]||p.subcategory||'',product_type:pathValues.length>3?pathValues.slice(3).join(' / '):(pathValues[2]||p.product_type||''),category_path:pathValues.length?pathValues:(p.category_path||[]),target_gender:f.get('target_gender')||'',brand:f.get('brand')||'',description:f.get('description')||'',sizes:[...new Set(opts.filter(o=>o.name.toLowerCase()==='size').flatMap(o=>o.values))],colors:[...new Set(opts.filter(o=>o.name.toLowerCase()==='color').flatMap(o=>o.values))],variant_options:opts,variants,quantity:Number(f.get('quantity')||0),stock:Number(f.get('quantity')||0)>0,image_url:imageUrl,active:f.get('status')==='active',product_type_extra:f.get('product_type_extra')||''};
        submit.textContent='Saving product.';const d=product?await api('/api/products/'+product.id,{method:'PATCH',body:JSON.stringify(body)}):await api('/api/products',{method:'POST',body:JSON.stringify(body)});if(product)state.products=state.products.map(x=>x.id===product.id?d:x);else state.products.unshift(d);m.remove();render();toast(product?'Product updated':'Product added');
      }catch(err){const x=document.createElement('div');x.className='error';x.textContent=err.message;m.querySelector('#formError').replaceChildren(x);submit.disabled=false;submit.textContent=product?'Save changes':'Save product'}
    };
  }

  const historyCache = new Map();
  const historyPageSize = 50;

  async function loadMessages(id, {older = false, force = false} = {}) {
    const box = $('#messages');
    if (!box) return;
    try {
      let history = historyCache.get(id);
      if (!history || older || force || history.expires < Date.now()) {
        const params = new URLSearchParams({limit: historyPageSize});
        if (older && history?.messages.length) params.set('before', history.messages[0].id);
        const page = await api('/api/conversations/' + id + '/messages?' + params);
        history = {messages: older && history ? [...page, ...history.messages] : page,
          more: page.length === historyPageSize, expires: Date.now() + 30000};
      }
      if (!box.isConnected || state.selected !== id) return;
      historyCache.delete(id);
      historyCache.set(id, history);
      if (historyCache.size > 15) historyCache.delete(historyCache.keys().next().value);
      const previousHeight = box.scrollHeight;
      const previousTop = box.scrollTop;
      box.innerHTML = (history.more ? '<button class="btn history-older" data-load-older>Load older messages</button>' : '') + (history.messages.map(message => {
        const incoming = message.direction === 'inbound';
        const human = message.sender_id === 'human';
        const author = incoming ? 'Customer' : human ? 'You' : 'Meridin';
        const time = message.created_at ? ' · ' + esc(date(message.created_at)) : '';
        const body = message.text === '[instagram_attachment:image]' ? 'Photo' : message.text;
        let delivery = '';
        if (!incoming && message.delivery_status === 'failed') {
          delivery = '<small>Delivery failed · ' + esc(message.delivery_error || 'Check Instagram before resending.') + '</small>';
        } else if (!incoming && ['pending', 'sending'].includes(message.delivery_status)) {
          delivery = '<small>Delivery pending</small>';
        }
        return `<div class="bubble ${incoming ? 'in' : human ? 'human' : 'out'}">${esc(body)}<small>${author}${time}</small>${delivery}</div>`;
      }).join('') || '<div class="empty">No messages yet.</div>');
      box.scrollTop = older ? previousTop + box.scrollHeight - previousHeight : box.scrollHeight;
      const button = box.querySelector('[data-load-older]');
      if (button) button.onclick = () => {
        button.disabled = true;
        button.textContent = 'Loading…';
        loadMessages(id, {older: true});
      };
    } catch (error) {
      if (!box.isConnected || state.selected !== id) return;
      const button = box.querySelector('[data-load-older]');
      if (older && button) {
        button.disabled = false;
        button.textContent = 'Retry older messages';
        toast(error.message);
      } else {
        box.innerHTML = `<div role="alert" class="error">Could not load messages. ${esc(error.message)}</div><button class="btn" data-history-retry>Try again</button>`;
        box.querySelector('[data-history-retry]').onclick = () => loadMessages(id, {force: true});
      }
    }
  }

  function bind(){
    activityGraph();
    document.querySelectorAll('[data-activity-days]').forEach(button => {
      button.onclick = () => {
        activityDays = Number(button.dataset.activityDays);
        render();
        $('[data-activity-days][aria-pressed="true"]')?.focus();
      };
    });
    document.querySelectorAll('[data-overview-product]').forEach(button => {
      button.onclick = () => editProduct(button, button.dataset.overviewProduct);
    });
    document.querySelectorAll('[data-inbox-filter]').forEach(button => {
      button.onclick = () => {
        inboxFilter = button.dataset.inboxFilter;
        state.mobileThreadOpen = false;
        render();
        $('[data-inbox-filter][aria-pressed="true"]')?.focus();
      };
    });
    const inboxSearch = $('#pulseInboxSearch');
    if (inboxSearch) {
      const apply = () => {
        const query = inboxQuery.trim().toLowerCase();
        let count = 0;
        document.querySelectorAll('[data-select-convo]').forEach(row => {
          row.hidden = !row.dataset.sender.toLowerCase().includes(query);
          if (!row.hidden) count++;
        });
        $('#pulseInboxCount').textContent = count;
        $('#pulseInboxEmpty').hidden = count !== 0;
      };
      inboxSearch.oninput = () => { inboxQuery = inboxSearch.value; apply(); };
      apply();
    }

    document.querySelectorAll('[data-ai-section]').forEach(details => {
      details.ontoggle = () => {
        if (!details.isConnected) return;
        const section = details.dataset.aiSection;
        if (details.open) expandedAiSections.add(section);
        else expandedAiSections.delete(section);
      };
    });const back=$('[data-inbox-back]');if(back)back.onclick=()=>{state.mobileThreadOpen=false;render();$('.conversation.selected')?.focus()};document.querySelectorAll('[data-go]').forEach(button => {
      button.onclick = () => {
        const tab = button.dataset.go;
        if (tab === 'conversations') { inboxFilter = button.dataset.viewFilter || 'all'; inboxQuery = ''; }
        if (tab === 'catalogue') { catalogueStockFilter = button.dataset.viewFilter || 'all'; window.catalogueQuery = ''; cataloguePage = 1; }
        openTab(tab);
        $('#content').focus({preventScroll:true});
      };
    });
    document.querySelectorAll('[data-open-convo]').forEach(button => {
      button.onclick = () => {
        inboxFilter = 'all';
        inboxQuery = '';
        state.selected = button.dataset.openConvo;
        openTab('conversations', {thread:true});
        if (matchMedia('(max-width: 760px)').matches) $('[data-inbox-back]')?.focus();
        else $('#content').focus({preventScroll:true});
      };
    });
    const search=$('#productSearch');
    const rows=$('#catalogueRows');
    if(search && rows){
      const pager = $('#cataloguePager');
      const update = () => {
        const products = filteredCatalogue();
        rows.innerHTML = catalogueRows(catalogueSlice(products));
        pager.innerHTML = cataloguePager(products);
        $('#catalogueCount').textContent = productCountLabel(products.length);
      };
      $('#catalogueStockFilter').onchange = event => { catalogueStockFilter = event.target.value; cataloguePage = 1; update(); };
      search.oninput = () => { window.catalogueQuery = search.value; cataloguePage = 1; update(); };
      pager.onclick = event => {
        const button = event.target.closest('[data-catalogue-page]');
        if (!button || button.disabled) return;
        cataloguePage += Number(button.dataset.cataloguePage);
        update();
        (pager.querySelector(`[data-catalogue-page="${button.dataset.cataloguePage}"]:not(:disabled)`) || pager.querySelector('button:not(:disabled)'))?.focus();
      };
      rows.onclick = event => {
        const button = event.target.closest('[data-edit]');
        if (button) editProduct(button, button.dataset.edit);
      };
    }
    document.querySelectorAll('[data-add-product]').forEach(x=>x.onclick=()=>openProductModal());document.querySelectorAll('[data-visual-reindex]').forEach(x=>x.onclick=async()=>{x.disabled=true;x.textContent='Indexing.';try{const r=await api('/api/products/visual-reindex',{method:'POST'});toast(`Image search index: ${r.indexed} indexed, ${r.failed} failed`)}catch(e){toast(e.message)}finally{x.disabled=false;x.textContent='Reindex image search'}});document.querySelectorAll('[data-refresh]').forEach(x=>x.onclick=async()=>{x.disabled=true;try{await refresh(state.tab);render();toast('Data refreshed')}catch(e){toast(e.message)}finally{x.disabled=false}});const toggle=$('[data-toggle-auto]');if(toggle)toggle.onclick=async()=>{try{await api('/api/clients/automation-settings',{method:'PATCH',body:JSON.stringify({automation_enabled:!state.automation.automation_enabled})});state.automation.automation_enabled=!state.automation.automation_enabled;render();toast('Automation updated')}catch(e){toast(e.message)}};document.querySelectorAll('[data-select-convo]').forEach(x=>x.onclick=()=>{state.selected=x.dataset.selectConvo;state.mobileThreadOpen=true;render();if(matchMedia('(max-width: 760px)').matches)$('[data-inbox-back]')?.focus()});document.querySelectorAll('[data-take]').forEach(x=>x.onclick=async()=>{await changeConversation(x,'take','takeover','Conversation handed to you')});document.querySelectorAll('[data-resume]').forEach(x=>x.onclick=async()=>{await changeConversation(x,'resume','resume','Automation resumed')});const rf=$('#replyForm');if(rf)rf.onsubmit=async e=>{e.preventDefault();const id=state.selected,input=rf.querySelector('#replyText'),submit=rf.querySelector('button[type="submit"]');submit.disabled=true;try{const delivery=await api('/api/conversations/'+id+'/reply',{method:'POST',body:JSON.stringify({text:input.value})});input.value='';historyCache.delete(id);if(rf.isConnected)await loadMessages(id,{force:true});toast(delivery.status==='pending'?'Reply queued':'Reply sent')}catch(err){toast(err.message)}finally{submit.disabled=false}};if($('#messages')&&state.selected)loadMessages(state.selected);const mf=$('#clientMetaForm');if(mf)mf.onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(mf));try{const saved=await api('/api/clients/meta-config',{method:'PUT',body:JSON.stringify(d)});state.metaConfig=saved;toast('Meta app settings saved securely. Configure the same webhook verify token in Meta.');await refresh('instagram');render()}catch(err){toast(err.message)}};const imf=$('#manualInstagramForm');if(imf)imf.onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(imf));if(!String(d.access_token||'').trim())delete d.access_token;try{await api('/api/instagram/accounts',{method:'POST',body:JSON.stringify(d)});await refresh('instagram');render();toast('Instagram credentials saved securely. Enable messaging after checking the webhook setup.')}catch(err){toast(err.message)}};document.querySelectorAll('[data-instagram-oauth]').forEach(b=>b.onclick=async()=>{const popup=window.open('about:blank','meridin-instagram-oauth','popup,width=620,height=780');if(!popup){toast('Allow popups to connect your Instagram account.');return}b.disabled=true;try{const result=await api('/api/instagram/oauth/start',{method:'POST',body:'{}'});popup.location.href=result.authorization_url}catch(e){popup.close();toast(e.message)}finally{b.disabled=false}});if(!window.__meridinInstagramOAuthListener){window.__meridinInstagramOAuthListener=true;window.addEventListener('message',async e=>{const c=state.metaConfig||{};let expected='';try{expected=new URL(c.instagram_oauth_callback_url).origin}catch{}if(!expected||e.origin!==expected||e.data?.type!=='meridin-instagram-oauth')return;if(e.data.status==='connected'||e.data.status==='subscription_pending'){try{await refresh('instagram');renderShell();render();toast(e.data.status==='connected'?'Instagram connected and messaging enabled.':'Instagram connected; enable messaging to finish setup.')}catch(err){toast('Instagram connected. Refresh the dashboard to update its status.')}}else if(e.data.status==='cancelled'){toast('Instagram connection was cancelled.')}else if(e.data.status==='already_connected'){toast('This Instagram account is connected to another Meridin workspace.')}else{toast('Instagram could not be connected. Reopen the login flow and try again.')}})};document.querySelectorAll('[data-copy-meta-url]').forEach(b=>b.onclick=async()=>{const el=$('#metaWebhookUrl');try{await navigator.clipboard.writeText(el.value);toast('Webhook URL copied')}catch(e){el.select();toast('Select and copy the URL manually')}});document.querySelectorAll('[data-subscribe]').forEach(x=>x.onclick=async()=>{try{await api('/api/instagram/accounts/'+x.dataset.subscribe+'/subscribe',{method:'POST'});await refresh('instagram');render();toast('Instagram messaging enabled')}catch(e){toast(e.message)}});const map=$('[data-map]');if(map)map.onclick=async()=>{try{await api('/api/instagram/mappings',{method:'POST',body:JSON.stringify({instagram_media_id:$('#mapMedia').value,instagram_post_id:$('#mapPost').value,product_id:$('#mapProduct').value})});toast('Product mapping saved')}catch(e){toast(e.message)}};bindAutomationSwitch('#autoToggle','automation_enabled');bindAutomationSwitch('#llmToggle','llm_enabled');const kf=$('#knowledgeForm');if(kf)kf.onsubmit=async e=>{e.preventDefault();const fd=new FormData(kf);try{await api('/api/knowledge',{method:'POST',body:JSON.stringify({title:fd.get('title'),category:fd.get('category'),content:fd.get('content'),tags:String(fd.get('tags_text')||'').split(',').map(x=>x.trim()).filter(Boolean)})});await loadKnowledge();render();toast('Knowledge document saved')}catch(err){toast(err.message)}};document.querySelectorAll('[data-delete-knowledge]').forEach(b=>b.onclick=async()=>{if(!confirm('Delete this knowledge document?'))return;try{await api('/api/knowledge/'+b.dataset.deleteKnowledge,{method:'DELETE'});await loadKnowledge();render();toast('Document deleted')}catch(err){toast(err.message)}});const rk=$('[data-refresh-knowledge]');if(rk)rk.onclick=()=>openDataPage('knowledge', true);const ra=$('[data-refresh-ai]');if(ra)ra.onclick=()=>openDataPage('ai', true);document.querySelectorAll('[data-review-event]').forEach(b=>b.onclick=async()=>{try{await api('/api/ai/evaluations/'+b.dataset.reviewEvent+'/review',{method:'POST',body:JSON.stringify({intent_correct:b.dataset.reviewValue==='true'})});await loadAiAnalytics();render();toast('Evaluation review saved')}catch(err){toast(err.message)}});const save=$('[data-save-settings]');if(save)save.onclick=async()=>{try{await api('/api/clients/business-settings',{method:'PATCH',body:JSON.stringify({business_information:$('#businessInfo').value,location:$('#location').value,delivery_info:$('#delivery').value,business_hours:$('#hours').value,contact:$('#contact').value,language:$('#language').value,tone:$('#tone').value})});await api('/api/clients/automation-settings',{method:'PATCH',body:JSON.stringify({language:$('#language').value,tone:$('#tone').value,low_confidence_threshold:Number($('#threshold').value),llm_history_mode:$('#llmHistoryMode').value})});await refresh('settings');render();toast('Settings saved')}catch(e){toast(e.message)}}}
  async function editProduct(button, id) {
    if (button.disabled) return;
    button.disabled = true;
    try {
      const product = await api('/api/products/' + encodeURIComponent(id));
      if (button.isConnected) await openProductModal(product);
    } catch (error) { toast(error.message); }
    finally { button.disabled = false; }
  }

  async function changeConversation(button, key, action, notice) {
    const id = button.dataset[key];
    button.disabled = true;
    try {
      const updated = await api('/api/conversations/' + id + '/' + action, {method:'POST'});
      const conversation = state.conversations.find(item => item.id === id);
      if (conversation) Object.assign(conversation, {automation_enabled: updated.automation_enabled, status: updated.status});
      if (state.tab === 'conversations') render();
      toast(notice);
    } catch (error) { toast(error.message); }
    finally { button.disabled = false; }
  }

  async function refresh(tab) {
    if (tab === 'catalogue') state.products = await api('/api/products?list_view=true');
    if (tab === 'conversations') {
      state.conversations = await api('/api/conversations');
      if (!state.conversations.some(item => item.id === state.selected)) state.selected = state.conversations[0]?.id || null;
      historyCache.delete(state.selected);
    }
    if (tab === 'instagram') {
      [state.accounts, state.metaConfig] = await Promise.all([api('/api/instagram/accounts'), api('/api/clients/meta-config')]);
    }
    if (tab === 'settings') {
      [state.business, state.automation] = await Promise.all([api('/api/clients/business-settings'), api('/api/clients/automation-settings')]);
    }
  }

  boot();
})();
