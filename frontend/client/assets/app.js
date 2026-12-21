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

  function renderAuth({heading, description, content}) {
    $('#app').innerHTML = `<main class="workspace-auth"><div class="workspace-auth-card workspace-auth-compact">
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
      state.tab = routeFromLocation();
      renderShell();
      if (dataPages[state.tab]) await openDataPage(state.tab);
      else render();
    }catch(e){ if(/token|authentication|401|unauthorized/i.test(e.message)) {logout();return;} $('#app').innerHTML = `<div class="container"><p role="alert">Could not load the workspace. ${esc(e.message)}</p><button id="retryClientBoot" class="btn">Try again</button></div>`;$('#retryClientBoot').onclick=boot; }
  }
  const workspaceNavigation = [['dashboard','<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></svg>','Overview'],['catalogue','<svg viewBox="0 0 24 24"><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5z"/><path d="m4.5 7.5 7.5 4.3 7.5-4.3M12 12v9"/></svg>','Products'],['conversations','<svg viewBox="0 0 24 24"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-6.2A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 10h8M8 13.5h5"/></svg>','Inbox'],['instagram','<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.8" r=".8" fill="currentColor" stroke="none"/></svg>','Instagram'],['knowledge','<svg viewBox="0 0 24 24"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 5.5v13A2.5 2.5 0 0 1 6.5 16H20M8 7h8M8 10h8"/></svg>','Reply knowledge'],['ai','<svg viewBox="0 0 24 24"><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1"/><circle cx="12" cy="12" r="5"/></svg>','AI performance'],['settings','<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.1 1.8-2 3.4-2.1-.6a8 8 0 0 1-2 .9L14 22h-4l-.5-1.4a8 8 0 0 1-2-.9l-2.1.6-2-3.4L4.5 15a8 8 0 0 1 0-2l-1.1-1.8 2-3.4 2.1.6a8 8 0 0 1 2-.9L10 6h4l.5 1.5a8 8 0 0 1 2 .9l2.1-.6 2 3.4-1.1 1.8a8 8 0 0 1-.1 2Z" transform="translate(0 -2)"/></svg>','Store settings']];

  const routes = {dashboard:'overview', conversations:'inbox', catalogue:'products', instagram:'instagram', knowledge:'knowledge', ai:'ai', settings:'settings'};

  function routeFromLocation() {
    return Object.keys(routes).find(tab => '#' + routes[tab] === location.hash) || 'dashboard';
  }

  function openTab(tab, {historyEntry = true, threadOpen = false} = {}) {
    if (historyEntry && tab !== state.tab) history.pushState(null, '', '#' + routes[tab]);
    state.tab = tab;
    state.mobileThreadOpen = threadOpen;
    const tools = $('#workspace-tools');
    if (tools) tools.open = false;
    if (dataPages[tab]) openDataPage(tab);
    else render();
  }

  window.addEventListener('hashchange', () => {
    if (state.client) openTab(routeFromLocation(), {historyEntry:false});
  });

  function workspaceLink(tab) {
    const [,icon,label] = workspaceNavigation.find(item => item[0] === tab);
    return `<a href="#${routes[tab]}" data-tab="${tab}"><span class="nav-icon" aria-hidden="true">${icon}</span><span>${label}</span></a>`;
  }

  function renderShell(){
    const client = state.client || {};
    const managementLinks = ['instagram','knowledge','ai','settings'].map(workspaceLink).join('');
    $('#app').innerHTML = `<div class="desk-shell app-shell">
      <a class="desk-skip" href="#content">Skip to content</a>
      <header class="desk-bar">
        <a class="desk-brand" href="#overview" data-brand-home><img src="/dashboard/assets/meridin-logo.png" alt="" width="38" height="38"><span>${esc(client.name || client.brand_name || 'Meridin')}</span></a>
        <nav class="desk-nav" aria-label="Workspace">
          ${['dashboard','conversations','catalogue'].map(workspaceLink).join('')}
          <div class="desk-sidebar-tools">
            <div class="desk-nav-heading">Management</div>
            ${managementLinks}
          </div>
          <details id="workspace-tools" class="desk-tools">
            <summary><span class="desk-more-icon" aria-hidden="true">•••</span><span>More</span></summary>
            <div class="desk-tools-panel">
              ${managementLinks}
              <button type="button" data-sign-out><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5m5 5H3m10-9h5a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-5"/></svg><span>Sign out</span></button>
            </div>
          </details>
        </nav>
        <div class="desk-account">
          <button class="desk-channel" type="button" data-channel></button>
          <button class="desk-sign-out" type="button" data-sign-out><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5m5 5H3m10-9h5a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-5"/></svg><span>Sign out</span></button>
        </div>
      </header>
      <section class="app-main desk-main"><main class="container" id="content" tabindex="-1"></main></section>
    </div>`;
    document.querySelectorAll('[data-sign-out]').forEach(button => { button.onclick = logout; });
    $('[data-brand-home]').onclick = event => { event.preventDefault(); openTab('dashboard'); };
    $('[data-channel]').onclick = () => openTab('instagram');
    $('.desk-skip').onclick = event => { event.preventDefault(); $('#content').focus(); };
    document.querySelectorAll('[data-tab]').forEach(link => {
      link.onclick = event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        openTab(link.dataset.tab);
        $('#content').focus({preventScroll:true});
      };
    });
    const tools = $('#workspace-tools');
    tools.onkeydown = event => {
      if (event.key === 'Escape' && tools.open) {
        tools.open = false;
        tools.querySelector('summary').focus();
      }
    };
    $('.desk-shell').addEventListener('click', event => {
      if (tools.open && !tools.contains(event.target)) tools.open = false;
    });
  }

  function updateWorkspaceNavigation() {
    document.querySelectorAll('[data-tab]').forEach(link => {
      const active = link.dataset.tab === state.tab;
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
    $('#workspace-tools').classList.toggle('current', ['instagram','knowledge','ai','settings'].includes(state.tab));
    const channel = $('[data-channel]');
    const account = state.accounts[0];
    channel.classList.toggle('connected', Boolean(account?.webhook_subscribed));
    channel.textContent = account ? '@' + account.username : 'Connect Instagram';
    channel.setAttribute('aria-label', account?.webhook_subscribed ? 'Instagram messaging connected' : account ? 'Instagram messaging setup needed' : 'Connect Instagram');
  }
  const dataPages = {
    ai: { title: 'AI performance', load: loadAiAnalytics },
    knowledge: { title: 'Reply knowledge', load: loadKnowledge },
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
  function render(){
    updateWorkspaceNavigation();
    const c = $('#content');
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

  let todayFilter;

  function dashboard() {
    const manual = state.conversations.filter(conversation => !conversation.automation_enabled);
    const queue = todayFilter || (manual.length ? 'attention' : 'recent');
    const visibleConversations = queue === 'attention' ? manual : state.conversations;
    const account = state.accounts[0];
    const handle = account?.username ? '@' + account.username.replace(/^@/, '') : '';
    const automation = state.automation?.automation_enabled;
    const lowStock = state.products.filter(product => product.active && isLowStock(product)).sort((left, right) => stockQuantity(left) - stockQuantity(right));
    const outOfStock = state.products.filter(product => product.active && !stockQuantity(product));
    const inventory = [...outOfStock, ...lowStock];
    const today = new Intl.DateTimeFormat(undefined, {weekday:'long', month:'long', day:'numeric'}).format(new Date());

    return `<header class="desk-hero">
      <div class="desk-hero-content">
        <h1>Welcome back${handle ? `, <span>${esc(handle)}</span>` : ''}</h1>
        <p class="desk-date">${esc(today)}</p>
      </div>
      <div class="desk-hero-actions">
        <button class="btn primary" type="button" data-go="catalogue" data-product-create><span aria-hidden="true">+</span> Add product</button>
      </div>
    </header>
    <section class="desk-summary" aria-label="Store activity">
      <button class="desk-summary-item" type="button" data-go="conversations" data-go-filter="manual">
        <span>Team queue</span><strong>${manual.length}</strong><span aria-hidden="true">→</span>
      </button>
      <button class="desk-summary-item" type="button" data-go="catalogue" data-go-filter="low">
        <span>Low stock</span><strong>${lowStock.length}</strong><span aria-hidden="true">→</span>
      </button>
      <button class="desk-summary-item" type="button" data-go="catalogue" data-go-filter="out">
        <span>Out of stock</span><strong>${outOfStock.length}</strong><span aria-hidden="true">→</span>
      </button>
    </section>
    <div class="desk-agenda">
      <section class="desk-queue" aria-labelledby="desk-queue-title">
        <header class="desk-section-head desk-queue-head">
          <h2 id="desk-queue-title">Conversations</h2>
          <div class="desk-filters" aria-label="Conversation queue">
            <button type="button" data-today-filter="attention" aria-pressed="${queue === 'attention'}">Team queue</button>
            <button type="button" data-today-filter="recent" aria-pressed="${queue === 'recent'}">Recent</button>
          </div>
        </header>
        ${visibleConversations.slice(0,3).map(conversation => `<button type="button" class="client-recent-row" data-open-convo="${esc(conversation.id)}">
          <span class="overview-avatar" aria-hidden="true">${esc(initials(conversation.sender_username || 'Instagram'))}</span>
          <span class="overview-row-detail"><strong>${esc(senderLabel(conversation))}</strong>
            <span class="sub">${esc(conversation.updated_at ? date(conversation.updated_at) : 'Instagram DM')}</span></span>
          <span class="client-pill ${conversation.automation_enabled ? 'client-pill-blue' : 'client-pill-amber'}">${conversation.automation_enabled ? 'Automated' : 'Team reply'}</span>
          <span class="client-row-arrow" aria-hidden="true">→</span>
        </button>`).join('') || `<p class="desk-empty">${queue === 'attention' ? 'No conversations assigned to your team.' : 'New Instagram messages will appear here.'}</p>`}
        <button class="desk-text-link desk-queue-more" type="button" data-go="conversations" data-go-filter="${queue === 'attention' ? 'manual' : 'all'}">Open inbox <span aria-hidden="true">→</span></button>
      </section>

        <section class="desk-inventory" aria-labelledby="desk-stock-title">
          <header class="desk-section-head"><h2 id="desk-stock-title">Stock watch</h2><button type="button" class="desk-text-link" data-go="catalogue">Products <span aria-hidden="true">→</span></button></header>
          ${inventory.slice(0,3).map(product => `<button type="button" class="desk-stock-row" data-edit="${esc(product.id)}" aria-label="Edit ${esc(product.name)}">
            ${productThumbnail(product)}<strong>${esc(product.name)}</strong>
            <span class="client-pill ${stockQuantity(product) ? 'client-pill-amber' : ''}">${stockQuantity(product) ? stockQuantity(product) + ' left' : 'Out of stock'}</span>
          </button>`).join('') || '<p class="desk-empty">No active products are low or out of stock.</p>'}
        </section>
    </div>
    <section class="desk-controls" aria-labelledby="workspace-channel-heading">
      <div class="desk-channel-detail">
        <span class="desk-panel-icon" aria-hidden="true">${workspaceNavigation.find(([tab]) => tab === 'instagram')[1]}</span>
        <div><h2 id="workspace-channel-heading">Instagram</h2>
          <p class="sub">${esc(handle || 'No account connected')} <span class="client-pill ${account?.webhook_subscribed ? 'client-pill-green' : 'client-pill-amber'}">${account?.webhook_subscribed ? 'Messaging active' : account ? 'Setup needed' : 'Not connected'}</span></p>
        </div>
      </div>
      <div class="desk-channel-actions">
        <div class="desk-control-link"><span><strong>Automatic replies</strong><small>${automation ? 'On' : 'Off'}</small></span><button type="button" class="toggle ${automation ? 'on' : ''}" data-toggle-auto aria-label="DM automation" role="switch" aria-checked="${Boolean(automation)}"><span></span></button></div>
        <button type="button" class="btn" data-go="instagram">${account ? 'Manage Instagram' : 'Connect Instagram'}</button>
      </div>
    </section>`;
  }

  const cataloguePageSize = 25;
  let cataloguePage = 1;
  let catalogueEditorRequest;

  let catalogueFilter = 'all';

  function stockQuantity(product) {
    return product.stock ? Math.max(0, Number(product.quantity) || 0) : 0;
  }

  function isLowStock(product) {
    const quantity = stockQuantity(product);
    return quantity > 0 && quantity <= 5;
  }

  function filteredCatalogue() {
    const query = (window.catalogueQuery || '').trim().toLowerCase();
    return state.products.filter(product => {
      if (catalogueFilter === 'active' && !product.active) return false;
      if (catalogueFilter === 'low' && !(product.active && isLowStock(product))) return false;
      if (catalogueFilter === 'out' && (!product.active || stockQuantity(product) > 0)) return false;
      return [product.name, product.sku, product.category, product.subcategory, product.product_type, product.department]
        .some(value => String(value || '').toLowerCase().includes(query));
    });
  }

  function productThumbnail(product) {
    return `<span class="client-product-thumb"><span aria-hidden="true">${esc(initials(product.name))}</span>
      ${product.image_url ? `<img src="${esc(product.image_url)}" alt="" width="48" height="48" loading="lazy" decoding="async">` : ''}</span>`;
  }

  function catalogueRows(products) {
    if (!products.length) return '<tr><td colspan="5"><div class="empty">No products match your search.</div></td></tr>';
    return products.map(product => {
      const quantity = stockQuantity(product);
      return `<tr>
      <td class="client-product-cell"><div class="client-product">
        ${productThumbnail(product)}
        <div><strong>${esc(product.name)}</strong><span class="sub">${esc(product.sku || product.product_type || product.category || 'Product')}</span></div>
      </div></td>
      <td data-label="Price"><strong>${money(product.sale_price ?? product.price)}</strong>
        ${product.sale_price != null ? `<del class="sub">${money(product.price)}</del>` : ''}</td>
      <td data-label="Stock"><span class="client-pill ${quantity > 5 ? 'client-pill-green' : quantity > 0 ? 'client-pill-amber' : ''}">${quantity > 0 ? `${esc(quantity)} in stock` : 'Out of stock'}</span></td>
      <td data-label="Status"><span class="client-pill ${product.active ? 'client-pill-blue' : ''}">${product.active ? 'Active' : 'Paused'}</span>
        ${product.instagram_media_id ? '<span class="sub">Instagram mapped</span>' : ''}</td>
      <td class="client-product-action"><button class="btn" data-edit="${esc(product.id)}" aria-label="Edit ${esc(product.name)}">Edit</button></td>
    </tr>`;
    }).join('');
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
    return `<header class="client-page-heading"><div><h1>Products</h1><p>Manage your catalogue, stock, and Instagram listings.</p></div><button class="btn primary" data-add-product>Add product</button></header>
      <section class="card client-panel catalogue-panel" aria-label="Product catalogue">
        <div class="client-table-toolbar">
          <label class="client-search"><span class="search-glyph" aria-hidden="true"></span><input class="input" id="productSearch" aria-label="Search products" value="${esc(window.catalogueQuery || '')}" placeholder="Search name or SKU"></label>
          <span class="sub client-product-count" id="catalogueCount" aria-live="polite">${productCountLabel(products.length)}</span>
          <button class="btn" data-refresh>Refresh</button>
          <button class="btn" data-visual-reindex>Reindex images</button>
        </div>
        <div class="desk-filters desk-product-filters" aria-label="Filter products">
          ${[['all','All products'],['active','Active'],['low','Low stock'],['out','Out of stock']].map(([value,label]) => `<button type="button" data-catalogue-filter="${value}" aria-pressed="${catalogueFilter === value}">${label}</button>`).join('')}
        </div>
        <div class="table-wrap client-table-wrap"><table class="table client-product-table" aria-label="Products">
          <thead><tr><th scope="col">Product</th><th scope="col">Price</th><th scope="col">Stock</th><th scope="col">Status</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
          <tbody id="catalogueRows">${catalogueRows(catalogueSlice(products))}</tbody>
        </table></div>
        <nav class="workspace-pagination" id="cataloguePager" aria-label="Catalogue pages">${cataloguePager(products)}</nav>
      </section>`;
  }

  let inboxFilter = 'all';
  let inboxQuery = '';
  const inboxPageSize = 12;
  let inboxLimit = inboxPageSize;
  const replyDrafts = new Map();

  function updateInboxSearch() {
    const query = inboxQuery.trim().toLowerCase().replace(/^@/, '');
    const rows = Array.from(document.querySelectorAll('[data-select-convo]'));
    let count = 0;
    for (const row of rows) {
      const matches = row.dataset.senderSearch.toLowerCase().includes(query);
      if (matches) count++;
      row.hidden = !matches || (count > inboxLimit && row.dataset.selectConvo !== state.selected);
    }
    $('#inboxSearchCount').textContent = count;
    $('#inboxSearchEmpty').hidden = count !== 0;
    $('#inboxShowMore').hidden = !rows.some(row => row.hidden && row.dataset.senderSearch.toLowerCase().includes(query));
  }

  function inbox() {
    const visible = inboxFilter === 'manual' ? state.conversations.filter(item => !item.automation_enabled) : state.conversations;
    const selected = visible.find(item => item.id === state.selected) || visible[0];
    state.selected = selected?.id || null;
    return `<header class="client-page-heading"><h1>Inbox</h1><button class="btn" data-refresh>Refresh</button></header>
      <div class="inbox workspace-inbox ${selected && state.mobileThreadOpen ? 'show-thread' : ''}">
        <section class="conversation-list" aria-labelledby="inbox-list-title">
          <header class="conversation-list-head"><h2 id="inbox-list-title">Conversations</h2><span class="sub" id="inboxSearchCount" aria-live="polite">${visible.length}</span></header>
          <label class="client-search desk-inbox-search"><span class="search-glyph" aria-hidden="true"></span><input id="inboxSearch" class="input" type="search" aria-label="Search conversations" placeholder="Find a customer" value="${esc(inboxQuery)}"></label>
          <div class="client-inbox-filters" aria-label="Filter conversations">
            <button type="button" data-inbox-filter="all" aria-pressed="${inboxFilter === 'all'}">All messages</button>
            <button type="button" data-inbox-filter="manual" aria-pressed="${inboxFilter === 'manual'}">Team queue</button>
          </div>
          ${visible.map(item => `<button type="button" class="conversation ${selected?.id === item.id ? 'selected' : ''}" data-select-convo="${esc(item.id)}" data-sender-search="${esc([item.sender_username, item.sender_id].filter(Boolean).join(' '))}" ${selected?.id === item.id ? 'aria-current="true"' : ''}>
            <span class="overview-avatar" aria-hidden="true">${esc((item.sender_username || 'Instagram').charAt(0).toUpperCase())}</span>
            <span class="inbox-row-detail"><span class="conversation-top"><span class="conversation-name">${esc(senderLabel(item))}</span>${item.automation_enabled ? '' : '<span class="thread-status manual">Team</span>'}</span>
            <span class="conversation-preview">${item.updated_at ? `<time datetime="${esc(item.updated_at)}">${esc(date(item.updated_at))}</time>` : ''}</span></span>
          </button>`).join('')}
          <button type="button" class="btn inbox-show-more" id="inboxShowMore" hidden>Show more conversations</button>
          <p class="desk-empty" id="inboxSearchEmpty" hidden>No matching conversations.</p>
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
    <form class="composer" id="replyForm"><textarea class="textarea" id="replyText" rows="1" aria-label="Reply" placeholder="Write a reply…" required>${esc(replyDrafts.get(conversation.id) || '')}</textarea><button class="btn primary" type="submit">Send</button></form>`;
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
  const knowledgeCategories = {
    faq: 'FAQ', delivery: 'Delivery', returns: 'Returns', exchange: 'Exchange',
    payment: 'Payment', sizing: 'Sizing', business: 'Business information',
  };
  let knowledgeQuery = '';
  let knowledgeCategory = '';

  function knowledge() {
    const categories = current => Object.entries(knowledgeCategories).map(([value, label]) =>
      `<option value="${value}" ${value === current ? 'selected' : ''}>${label}</option>`).join('');

    return `<header class="client-page-heading"><div><h1>Reply knowledge</h1><p>Approved answers Meridin can use in customer replies.</p></div>
      <button type="button" class="btn primary" data-add-knowledge>+ Add answer</button></header>
      <section class="desk-library" aria-label="Saved answers">
        <div class="desk-library-tools">
          <label class="client-search"><span class="search-glyph" aria-hidden="true"></span><input class="input" id="knowledgeSearch" type="search" aria-label="Search answers" placeholder="Search answers" value="${esc(knowledgeQuery)}"></label>
          <select class="select" id="knowledgeCategory" aria-label="Filter answer category"><option value="">All categories</option>${categories(knowledgeCategory)}</select>
          <span class="sub" id="knowledgeCount" aria-live="polite"></span>
        </div>
        <div id="knowledgeResults"></div>
      </section>
      <dialog class="desk-editor" id="knowledgeEditor" aria-labelledby="knowledgeEditorTitle">
        <form id="knowledgeForm">
          <header class="desk-editor-head"><h2 id="knowledgeEditorTitle">Add answer</h2><button class="btn" type="button" data-close-knowledge aria-label="Close editor">×</button></header>
          <div class="desk-editor-fields">
            <input type="hidden" name="id">
            <div class="field"><label for="answerTitle">Title</label><input class="input" id="answerTitle" name="title" required maxlength="200" placeholder="Return and exchange policy"></div>
            <div class="field"><label for="answerCategory">Category</label><select class="select" id="answerCategory" name="category">${categories()}</select></div>
            <div class="field"><label for="answerContent">Approved answer</label><textarea class="textarea" id="answerContent" name="content" rows="5" required maxlength="12000"></textarea></div>
            <div class="field"><label for="answerTags">Tags <span class="sub">(optional, separated by commas)</span></label><input class="input" id="answerTags" name="tags_text" placeholder="exchange, 7 days"></div>
            <p id="knowledgeSaveError" role="alert" class="error" hidden></p>
          </div>
          <footer class="desk-editor-foot"><button class="btn danger" type="button" data-delete-knowledge hidden>Delete answer</button>
            <button class="btn" type="button" data-close-knowledge>Cancel</button><button class="btn primary" type="submit">Save answer</button></footer>
        </form>
      </dialog>`;
  }

  function bindKnowledge() {
    const form = $('#knowledgeForm');
    if (!form) return;
    const library = $('#knowledgeResults');
    const dialog = $('#knowledgeEditor');
    const search = $('#knowledgeSearch');
    const category = $('#knowledgeCategory');
    const notice = $('#knowledgeSaveError');
    const submit = form.querySelector('[type="submit"]');
    const remove = $('[data-delete-knowledge]');
    let busy = false;

    function updateLibrary() {
      const query = knowledgeQuery.trim().toLowerCase();
      const documents = state.knowledgeDocs.filter(item => (
        (!knowledgeCategory || item.category === knowledgeCategory) &&
        [item.title, item.content, ...(item.tags || [])].some(value => String(value || '').toLowerCase().includes(query))
      ));
      $('#knowledgeCount').textContent = `${documents.length} ${documents.length === 1 ? 'answer' : 'answers'}`;
      library.innerHTML = documents.map(item => `<article class="desk-library-row">
        <div><h2>${esc(item.title)}</h2><span class="client-pill client-pill-blue">${esc(knowledgeCategories[item.category] || item.category || 'FAQ')}</span>
        <p>${esc(item.content)}</p></div>
        <button class="btn" type="button" data-edit-answer="${esc(item.id)}" aria-label="Edit ${esc(item.title)}">Edit</button>
      </article>`).join('') || `<p class="desk-empty">${state.knowledgeDocs.length ? 'No answers match your filters.' : 'Add an approved answer to get started.'}</p>`;
    }

    function openEditor(item) {
      form.reset();
      notice.hidden = true;
      $('#knowledgeEditorTitle').textContent = item ? 'Edit answer' : 'Add answer';
      form.elements.id.value = item?.id || '';
      form.elements.title.value = item?.title || '';
      const categoryField = form.elements.category;
      categoryField.querySelector('[data-legacy-category]')?.remove();
      const savedCategory = item?.category || 'faq';
      if (!Object.hasOwn(knowledgeCategories, savedCategory)) {
        const option = new Option(savedCategory, savedCategory);
        option.dataset.legacyCategory = '';
        categoryField.add(option);
      }
      categoryField.value = savedCategory;
      form.elements.content.value = item?.content || '';
      form.elements.tags_text.value = (item?.tags || []).join(', ');
      remove.hidden = !item;
      dialog.showModal();
      form.elements.title.focus();
    }

    async function changeDocument(path, method, payload) {
      if (busy) return;
      busy = submit.disabled = remove.disabled = true;
      notice.hidden = true;
      try {
        await api(path, {method, body:payload ? JSON.stringify(payload) : undefined});
        await loadKnowledge();
        dialog.close();
        updateLibrary();
        $('[data-add-knowledge]').focus();
        toast(method === 'DELETE' ? 'Answer deleted' : 'Answer saved');
      } catch (error) {
        notice.textContent = error.message;
        notice.hidden = false;
      } finally {
        busy = submit.disabled = remove.disabled = false;
      }
    }

    search.oninput = () => { knowledgeQuery = search.value; updateLibrary(); };
    category.onchange = () => { knowledgeCategory = category.value; updateLibrary(); };
    $('[data-add-knowledge]').onclick = () => openEditor();
    library.onclick = event => {
      const button = event.target.closest('[data-edit-answer]');
      if (button) openEditor(state.knowledgeDocs.find(item => item.id === button.dataset.editAnswer));
    };
    document.querySelectorAll('[data-close-knowledge]').forEach(button => { button.onclick = () => { if (!busy) dialog.close(); }; });
    dialog.oncancel = event => { if (busy) event.preventDefault(); };
    form.onsubmit = event => {
      event.preventDefault();
      const fields = new FormData(form);
      const id = fields.get('id');
      const tags = String(fields.get('tags_text') || '').split(',').map(tag => tag.trim()).filter(Boolean);
      const title = String(fields.get('title')).trim();
      const content = String(fields.get('content')).trim();
      if (!title || !content || tags.length > 30) {
        notice.textContent = 'Enter a title and an approved answer. Use up to 30 tags.';
        notice.hidden = false;
        return;
      }
      changeDocument(id ? '/api/knowledge/' + encodeURIComponent(id) : '/api/knowledge', id ? 'PUT' : 'POST', {
        title, content, category:fields.get('category'), tags,
      });
    };
    remove.onclick = () => {
      if (confirm('Delete this answer?')) changeDocument('/api/knowledge/' + encodeURIComponent(form.elements.id.value), 'DELETE');
    };
    updateLibrary();
  }

  let aiView = 'review';
  let aiNeedsReview = true;
  let aiOpenReview;

  function aiQuality() {
    const analytics = state.aiAnalytics || {};
    const quality = analytics.reviewed_quality || {};
    const processed = analytics.summary?.message_processed || {};
    const usage = analytics.usage?.monthly || {};
    const evaluations = state.aiEvaluations || [];
    const pending = evaluations.filter(item => typeof item.intent_correct !== 'boolean');
    const visible = aiNeedsReview ? pending : evaluations;
    const accuracy = quality.intent_accuracy == null ? '—' : Math.round(quality.intent_accuracy * 100) + '%';
    const distribution = (items, key, empty) => items?.map(item =>
      `<div class="switchline"><span>${esc(item[key] || 'Unknown')}</span><strong>${esc(item.count)}</strong></div>`
    ).join('') || `<p class="sub">${empty}</p>`;

    return `<header class="client-page-heading">
      <div><h1>AI performance</h1><p>Last ${esc(analytics.period_days || 30)} days</p></div>
      <button type="button" class="btn" data-refresh-ai>Refresh</button>
    </header>
    <dl class="desk-ai-metrics">
      <div><dt>Messages processed</dt><dd>${esc(processed.count || 0)}</dd></div>
      <div><dt>Reviewed accuracy</dt><dd>${accuracy}</dd><small>${esc(quality.reviewed || 0)} human reviews</small></div>
      <div><dt>Avg. response time</dt><dd>${processed.avg_response_latency_ms == null ? '—' : Math.round(processed.avg_response_latency_ms) + ' ms'}</dd></div>
    </dl>
    <section class="desk-library" aria-label="Performance details">
      <div class="desk-library-tools desk-ai-tabs">
        <div class="desk-filters" aria-label="Performance view">
          <button type="button" data-ai-view="review" aria-pressed="${aiView === 'review'}">Review queue <span>${pending.length}</span></button>
          <button type="button" data-ai-view="breakdown" aria-pressed="${aiView === 'breakdown'}">Breakdown</button>
        </div>
        ${aiView === 'review' ? `<label class="desk-review-filter"><input type="checkbox" id="aiNeedsReview" ${aiNeedsReview ? 'checked' : ''}> Needs review only</label>` : ''}
      </div>
      ${aiView === 'review' ? (visible.map(e => `<details class="desk-review-row" name="ai-reviews" data-ai-review="${esc(e.id)}" ${aiOpenReview === e.id ? 'open' : ''}>
        <summary><span class="desk-review-copy"><strong>${esc(e.customer_text || 'Conversation')}</strong><small>${esc(date(e.created_at))} · ${esc(e.intent || 'Unknown intent')}</small></span>
          <span class="client-pill ${typeof e.intent_correct === 'boolean' ? 'client-pill-blue' : 'client-pill-amber'}">${e.intent_correct === true ? 'Correct' : e.intent_correct === false ? 'Incorrect' : 'Needs review'}</span>
          <span class="disclosure-glyph" aria-hidden="true"></span></summary>
        <div class="desk-review-body">
          <p><strong>Customer</strong><br>${esc(e.customer_text || '')}</p>
          <p><strong>Meridin</strong><br>${esc(e.reply_text || 'No reply recorded')}</p>
          <p class="sub">Intent confidence ${Math.round(Number(e.confidence || 0) * 100)}%</p>
          <div class="workspace-actions">
            <button type="button" class="btn" data-review-event="${esc(e.id)}" data-review-value="true">Intent correct</button>
            <button type="button" class="btn" data-review-event="${esc(e.id)}" data-review-value="false">Intent incorrect</button>
          </div>
        </div>
      </details>`).join('') || `<p class="desk-empty">${evaluations.length ? 'You’re caught up on recent reviews.' : 'Evaluation events will appear after replies are processed.'}</p>`) : `
        <div class="ai-breakdown desk-ai-breakdown">
          <section><h3>Intents</h3>${distribution(analytics.intents, 'intent', 'No processed messages yet.')}</section>
          <section><h3>Outcomes</h3>${distribution(analytics.outcomes, 'status', 'No outcomes yet.')}</section>
          <section><h3>AI usage this month</h3><p>${Number(usage.llm_total_tokens || 0).toLocaleString()} tokens · ${esc(usage.llm_requests || 0)} requests</p>
            <p class="sub">${usage.llm_cost_rates_configured ? `Estimated cost $${Number(usage.llm_estimated_cost_usd || 0).toFixed(4)}` : 'Cost rate not configured'}</p>
          </section>
        </div>`}
    </section>`;
  }

  function bindAiPage() {
    document.querySelectorAll('[data-ai-view]').forEach(button => {
      button.onclick = () => {
        aiView = button.dataset.aiView;
        render();
        $('[data-ai-view][aria-pressed="true"]').focus();
      };
    });
    const filter = $('#aiNeedsReview');
    if (filter) filter.onchange = () => { aiNeedsReview = filter.checked; render(); $('#aiNeedsReview')?.focus(); };
    document.querySelectorAll('[data-ai-review]').forEach(details => {
      details.ontoggle = () => {
        if (details.open && details.isConnected) aiOpenReview = details.dataset.aiReview;
        else if (details.isConnected && aiOpenReview === details.dataset.aiReview) aiOpenReview = undefined;
      };
    });
    document.querySelectorAll('[data-review-event]').forEach(button => {
      button.onclick = async () => {
        const actions = Array.from(button.parentElement.querySelectorAll('button'));
        actions.forEach(action => { action.disabled = true; });
        try {
          await api('/api/ai/evaluations/' + encodeURIComponent(button.dataset.reviewEvent) + '/review', {
            method:'POST', body:JSON.stringify({intent_correct:button.dataset.reviewValue === 'true'}),
          });
          await loadAiAnalytics();
          if (state.tab === 'ai') { render(); $('[data-ai-view][aria-pressed="true"]')?.focus(); }
          toast('Evaluation review saved');
        } catch (error) { toast(error.message); }
        finally { actions.forEach(action => { action.disabled = false; }); }
      };
    });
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
    return `<header class="client-page-heading"><h1>Store settings</h1><button class="btn primary" type="submit" form="storeSettingsForm">Save changes</button></header>
      <form id="storeSettingsForm" class="settings-panels desk-settings">
        <section class="card workspace-panel business-panel" aria-labelledby="business-heading">
          <header class="workspace-panel-head"><h2 id="business-heading">Store profile</h2></header>
          <div class="business-fields form-grid">
            <div class="field"><label for="location">Location</label><input class="input" id="location" name="location" value="${esc(business.location || '')}"></div>
            <div class="field"><label for="hours">Business hours</label><input class="input" id="hours" name="hours" value="${esc(business.business_hours || '')}"></div>
            <div class="field"><label for="contact">Contact</label><input class="input" id="contact" name="contact" value="${esc(business.contact || '')}"></div>

            <div class="field full"><label for="businessInfo">About the business</label><textarea class="textarea" id="businessInfo" name="businessInfo" rows="4">${esc(business.business_information || '')}</textarea></div>
            <div class="field full"><label for="delivery">Delivery information</label><textarea class="textarea" id="delivery" name="delivery" rows="3">${esc(business.delivery_info || '')}</textarea></div>
          </div>
        </section>
        <section class="card workspace-panel automation-panel" aria-labelledby="settings-automation-heading">
          <header class="workspace-panel-head"><h2 id="settings-automation-heading">Reply settings</h2></header>
          ${automationSwitch('autoToggle','DM automation','Automatically reply to incoming Instagram messages.',Boolean(automation.automation_enabled))}
          ${automationSwitch('llmToggle','AI model',automation.llm_available === false ? 'Ask your Meridin administrator to enable the LLM provider.' : 'Use the AI model with the conversation history mode below.',Boolean(automation.llm_enabled),automation.llm_available === false)}
          <div class="automation-fields desk-reply-fields">
            <div class="field"><label for="language">Language</label><select class="select" id="language" name="language">${options(['English','Malayalam','Manglish','English + Malayalam'], business.language || automation.language)}</select></div>
            <div class="field"><label for="tone">Response tone</label><select class="select" id="tone" name="tone">${options(['Friendly','Professional','Minimal','Warm','Casual'], automation.tone || business.tone)}</select></div>
          </div>
          <details class="desk-settings-advanced"><summary>Advanced reply controls <span class="disclosure-glyph" aria-hidden="true"></span></summary>
          <div class="automation-fields">
            <div class="field">
              <label for="llmHistoryMode">AI conversation history</label>
              <select class="select" id="llmHistoryMode" name="llmHistoryMode" aria-describedby="llmHistoryHelp">
                <option value="recent" ${automation.llm_history_mode === 'full' ? '' : 'selected'}>Recent history · AI fallback</option>
                <option value="full" ${automation.llm_history_mode === 'full' ? 'selected' : ''}>Full history · AI on every text message</option>
              </select>
              <small class="sub" id="llmHistoryHelp">With AI enabled, Full history sends all saved messages from the current Instagram chat to the configured AI provider. Provider limits can affect long chats.</small>
            </div>

            <div class="field"><label for="threshold">Minimum local intent confidence</label><input class="input" id="threshold" name="threshold" type="number" min="0" max="1" step="0.01" value="${esc(automation.low_confidence_threshold ?? .65)}"></div>
          </div>
          </details>
        </section>
        <p class="error" id="storeSettingsError" role="alert" hidden></p>
      </form>`;
  }

  function bindStoreSettings() {
    const form = $('#storeSettingsForm');
    if (!form) return;
    $('#threshold').addEventListener('invalid', () => { $('.desk-settings-advanced').open = true; });
    const submit = $('[form="storeSettingsForm"]');
    const notice = $('#storeSettingsError');
    form.onsubmit = async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = true;
      submit.textContent = 'Saving…';
      notice.hidden = true;
      const values = Object.fromEntries(new FormData(form));
      try {
        await api('/api/clients/business-settings', {method:'PATCH', body:JSON.stringify({
          business_information:values.businessInfo, location:values.location, delivery_info:values.delivery,
          business_hours:values.hours, contact:values.contact, language:values.language, tone:values.tone,
        })});
        await api('/api/clients/automation-settings', {method:'PATCH', body:JSON.stringify({
          language:values.language, tone:values.tone, low_confidence_threshold:Number(values.threshold), llm_history_mode:values.llmHistoryMode,
        })});
        await refresh('settings');
        toast('Settings saved');
      } catch (error) {
        notice.textContent = error.message;
        notice.hidden = false;
        toast(error.message);
      } finally {
        submit.disabled = false;
        submit.textContent = 'Save changes';
      }
    };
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
  const historyPageSize = 25;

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

  function removeFailedThumbnail(event) {
    if (event.target.matches('.client-product-thumb img')) event.target.remove();
  }

  function bind(){
    bindKnowledge();
    bindAiPage();
    const back=$('[data-inbox-back]');if (back) back.onclick = () => { state.mobileThreadOpen = false; render(); $('.conversation.selected')?.focus(); };
    document.querySelectorAll('[data-today-filter]').forEach(button => {
      button.onclick = () => {
        todayFilter = button.dataset.todayFilter;
        render();
        $('[data-today-filter][aria-pressed="true"]')?.focus();
      };
    });
    document.querySelectorAll('[data-go]').forEach(button => {
      button.onclick = () => {
        const tab = button.dataset.go;
        if (tab === 'catalogue') {
          catalogueFilter = button.dataset.goFilter || 'all';
          window.catalogueQuery = '';
          cataloguePage = 1;
        }
        if (tab === 'conversations') {
          inboxFilter = button.dataset.goFilter || 'all';
          inboxQuery = '';
          inboxLimit = inboxPageSize;
        }
        openTab(tab);
        $('#content').focus({preventScroll:true});
        if (button.hasAttribute('data-product-create')) openProductModal();
      };
    });
    document.querySelectorAll('[data-open-convo]').forEach(button => {
      button.onclick = () => {
        inboxFilter = 'all';
        inboxQuery = '';
        inboxLimit = inboxPageSize;
        state.selected = button.dataset.openConvo;
        openTab('conversations', {threadOpen:true});
        if (matchMedia('(max-width: 760px)').matches) $('[data-inbox-back]')?.focus();
        else $('#content').focus({preventScroll:true});
      };
    });
    document.querySelectorAll('[data-inbox-filter]').forEach(button => {
      button.onclick = () => {
        inboxFilter = button.dataset.inboxFilter;
        inboxLimit = inboxPageSize;
        state.mobileThreadOpen = false;
        render();
        $('[data-inbox-filter][aria-pressed="true"]')?.focus();
      };
    });
    const inboxSearch = $('#inboxSearch');
    if (inboxSearch) {
      inboxSearch.oninput = () => { inboxQuery = inboxSearch.value; inboxLimit = inboxPageSize; updateInboxSearch(); };
      const more = $('#inboxShowMore');
      more.onclick = () => {
        const previous = new Set(document.querySelectorAll('[data-select-convo]:not([hidden])'));
        inboxLimit += inboxPageSize;
        updateInboxSearch();
        if (more.hidden) Array.from(document.querySelectorAll('[data-select-convo]:not([hidden])')).find(row => !previous.has(row))?.focus();
      };
      updateInboxSearch();
    }
    const composerInput = $('#replyText');
    if (composerInput) {
      const conversationId = state.selected;
      composerInput.oninput = () => {
        if (composerInput.value) replyDrafts.set(conversationId, composerInput.value);
        else replyDrafts.delete(conversationId);
      };
    }
    const replyForm = $('#replyForm');
    if (replyForm) {
      const conversationId = state.selected;
      replyForm.onsubmit = async event => {
        event.preventDefault();
        const submit = replyForm.querySelector('button[type="submit"]');
        const text = composerInput.value;
        if (submit.disabled) return;
        submit.disabled = true;
        try {
          const delivery = await api('/api/conversations/' + conversationId + '/reply', {
            method: 'POST', body: JSON.stringify({text}),
          });
          if (replyDrafts.get(conversationId) === text) {
            replyDrafts.delete(conversationId);
            if (replyForm.isConnected) composerInput.value = '';
          }
          historyCache.delete(conversationId);
          if (state.tab === 'conversations' && state.selected === conversationId) {
            await loadMessages(conversationId, {force:true});
          }
          toast(delivery.status === 'pending' ? 'Reply queued' : 'Reply sent');
        } catch (error) { toast(error.message); }
        finally { submit.disabled = false; }
      };
    }
    const editScope = $('#content');
    editScope.onclick = async event => {
      const button = event.target.closest('[data-edit]');
      if (!button || button.disabled) return;
      const tab = state.tab;
      button.disabled = true;
      try {
        const product = await api('/api/products/' + encodeURIComponent(button.dataset.edit));
        if (state.tab === tab && button.isConnected) await openProductModal(product);
      } catch (error) { toast(error.message); }
      finally { button.disabled = false; }
    };
    editScope.addEventListener('error', removeFailedThumbnail, true);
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
      const filterButtons = document.querySelectorAll('[data-catalogue-filter]');
      filterButtons.forEach(button => {
        button.onclick = () => {
          catalogueFilter = button.dataset.catalogueFilter;
          cataloguePage = 1;
          filterButtons.forEach(filter => filter.setAttribute('aria-pressed', String(filter === button)));
          update();
        };
      });
      search.oninput = () => { window.catalogueQuery = search.value; cataloguePage = 1; update(); };
      pager.onclick = event => {
        const button = event.target.closest('[data-catalogue-page]');
        if (!button || button.disabled) return;
        cataloguePage += Number(button.dataset.cataloguePage);
        update();
        (pager.querySelector(`[data-catalogue-page="${button.dataset.cataloguePage}"]:not(:disabled)`) || pager.querySelector('button:not(:disabled)'))?.focus();
      };
    }
    document.querySelectorAll('[data-add-product]').forEach(x=>x.onclick=()=>openProductModal());document.querySelectorAll('[data-visual-reindex]').forEach(x=>x.onclick=async()=>{x.disabled=true;x.textContent='Indexing.';try{const r=await api('/api/products/visual-reindex',{method:'POST'});toast(`Image search index: ${r.indexed} indexed, ${r.failed} failed`)}catch(e){toast(e.message)}finally{x.disabled=false;x.textContent='Reindex image search'}});document.querySelectorAll('[data-refresh]').forEach(x=>x.onclick=async()=>{x.disabled=true;try{await refresh(state.tab);render();toast('Data refreshed')}catch(e){toast(e.message)}finally{x.disabled=false}});const toggle=$('[data-toggle-auto]');if(toggle)toggle.onclick=async()=>{try{await api('/api/clients/automation-settings',{method:'PATCH',body:JSON.stringify({automation_enabled:!state.automation.automation_enabled})});state.automation.automation_enabled=!state.automation.automation_enabled;render();$('[data-toggle-auto]')?.focus();toast('Automation updated')}catch(e){toast(e.message)}};document.querySelectorAll('[data-select-convo]').forEach(x=>x.onclick=()=>{state.selected=x.dataset.selectConvo;state.mobileThreadOpen=true;render();if(matchMedia('(max-width: 760px)').matches)$('[data-inbox-back]')?.focus()});document.querySelectorAll('[data-take]').forEach(x=>x.onclick=async()=>{await changeConversation(x,'take','takeover','Conversation handed to you')});document.querySelectorAll('[data-resume]').forEach(x=>x.onclick=async()=>{await changeConversation(x,'resume','resume','Automation resumed')});if($('#messages')&&state.selected)loadMessages(state.selected);const mf=$('#clientMetaForm');if(mf)mf.onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(mf));try{const saved=await api('/api/clients/meta-config',{method:'PUT',body:JSON.stringify(d)});state.metaConfig=saved;toast('Meta app settings saved securely. Configure the same webhook verify token in Meta.');await refresh('instagram');render()}catch(err){toast(err.message)}};const imf=$('#manualInstagramForm');if(imf)imf.onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(imf));if(!String(d.access_token||'').trim())delete d.access_token;try{await api('/api/instagram/accounts',{method:'POST',body:JSON.stringify(d)});await refresh('instagram');render();toast('Instagram credentials saved securely. Enable messaging after checking the webhook setup.')}catch(err){toast(err.message)}};document.querySelectorAll('[data-instagram-oauth]').forEach(b=>b.onclick=async()=>{const popup=window.open('about:blank','meridin-instagram-oauth','popup,width=620,height=780');if(!popup){toast('Allow popups to connect your Instagram account.');return}b.disabled=true;try{const result=await api('/api/instagram/oauth/start',{method:'POST',body:'{}'});popup.location.href=result.authorization_url}catch(e){popup.close();toast(e.message)}finally{b.disabled=false}});if(!window.__meridinInstagramOAuthListener){window.__meridinInstagramOAuthListener=true;window.addEventListener('message',async e=>{const c=state.metaConfig||{};let expected='';try{expected=new URL(c.instagram_oauth_callback_url).origin}catch{}if(!expected||e.origin!==expected||e.data?.type!=='meridin-instagram-oauth')return;if(e.data.status==='connected'||e.data.status==='subscription_pending'){try{await refresh('instagram');renderShell();render();toast(e.data.status==='connected'?'Instagram connected and messaging enabled.':'Instagram connected; enable messaging to finish setup.')}catch(err){toast('Instagram connected. Refresh the dashboard to update its status.')}}else if(e.data.status==='cancelled'){toast('Instagram connection was cancelled.')}else if(e.data.status==='already_connected'){toast('This Instagram account is connected to another Meridin workspace.')}else{toast('Instagram could not be connected. Reopen the login flow and try again.')}})};document.querySelectorAll('[data-copy-meta-url]').forEach(b=>b.onclick=async()=>{const el=$('#metaWebhookUrl');try{await navigator.clipboard.writeText(el.value);toast('Webhook URL copied')}catch(e){el.select();toast('Select and copy the URL manually')}});document.querySelectorAll('[data-subscribe]').forEach(x=>x.onclick=async()=>{try{await api('/api/instagram/accounts/'+x.dataset.subscribe+'/subscribe',{method:'POST'});await refresh('instagram');render();toast('Instagram messaging enabled')}catch(e){toast(e.message)}});const map=$('[data-map]');if(map)map.onclick=async()=>{try{await api('/api/instagram/mappings',{method:'POST',body:JSON.stringify({instagram_media_id:$('#mapMedia').value,instagram_post_id:$('#mapPost').value,product_id:$('#mapProduct').value})});toast('Product mapping saved')}catch(e){toast(e.message)}};bindAutomationSwitch('#autoToggle','automation_enabled');bindAutomationSwitch('#llmToggle','llm_enabled');const ra=$('[data-refresh-ai]');if(ra)ra.onclick=()=>openDataPage('ai', true);bindStoreSettings();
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
