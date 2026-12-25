(() => {
  window.createMeridinDashboardSession = (dashboard, legacyKey) => {
    const base = '/api/auth/session/' + dashboard;
    let accessToken;
    let refreshing;

    const readLegacy = () => {
      try { return localStorage.getItem(legacyKey); } catch { return null; }
    };
    const clearLegacy = () => {
      try { localStorage.removeItem(legacyKey); } catch { /* Storage may be unavailable. */ }
    };
    async function send(path, options, access) {
      const headers = new Headers(options.headers);
      if (!(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
      if (access) headers.set('Authorization', 'Bearer ' + access);
      const response = await fetch(path, {...options, headers, credentials:'same-origin'});
      let data = {};
      if (response.status !== 204) {
        try { data = await response.json(); } catch { /* The response may be a proxy error. */ }
      }
      if (!response.ok) {
        const detail = Array.isArray(data.detail) ? data.detail.map(issue => issue.msg).filter(Boolean).join(' ') : data.detail;
        const error = new Error(detail || data.message || 'Request failed (' + response.status + ')');
        error.status = response.status;
        throw error;
      }
      return data;
    }

    function refresh() {
      if (!refreshing) {
        refreshing = send(base + '/refresh', {method:'POST', headers:{'X-Meridin-Session':'1'}})
          .then(data => { accessToken = data.access_token; clearLegacy(); return accessToken; })
          .finally(() => { refreshing = null; });
      }
      return refreshing;
    }

    return {
      hasAccess: () => Boolean(accessToken || readLegacy()),
      acceptAccess: value => { accessToken = value; },
      async request(path, options = {}) {
        if (path === '/api/auth/register') return send(path, options);
        const current = accessToken || readLegacy() || await refresh();
        try {
          return await send(path, options, current);
        } catch (error) {
          if (error.status !== 401) throw error;
          try {
            const next = accessToken && accessToken !== current ? accessToken : await refresh();
            return await send(path, options, next);
          } catch (nextError) {
            if (nextError.status === 401) {
              if (accessToken === current) accessToken = undefined;
              clearLegacy();
            }
            throw nextError;
          }
        }
      },
      async login(form) {
        const data = await send(base + '/login', {
          method:'POST',
          headers:{'Content-Type':'application/x-www-form-urlencoded', 'X-Meridin-Session':'1'},
          body:new URLSearchParams(form),
        });
        accessToken = data.access_token;
        clearLegacy();
      },
      async logout() {
        await send(base + '/logout', {method:'POST', headers:{'X-Meridin-Session':'1'}});
        accessToken = undefined;
        clearLegacy();
      },
    };
  };
})();
