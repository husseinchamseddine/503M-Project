(() => {
  let csrf = '';
  const authPaths = new Set(['/api/auth/login','/api/auth/me','/api/auth/password','/api/admin/credentials']);
  const sameOrigin = value => { try { const u = new URL(value, location.origin); return u.origin === location.origin ? u.pathname : ''; } catch { return ''; } };
  // Existing active session: recover CSRF without storing it in browser storage.
  fetch('/api/auth/me', {credentials:'same-origin', cache:'no-store'}).then(r => r.ok ? r.json() : null).then(v => { if (v && typeof v.csrf_token === 'string' && !csrf) csrf = v.csrf_token; }).catch(() => {});
  window.ui = SwaggerUIBundle({
    url:'/api/openapi.json', dom_id:'#swagger-ui', deepLinking:true,
    presets:[SwaggerUIBundle.presets.apis, SwaggerUIStandalonePreset], layout:'StandaloneLayout',
    persistAuthorization:false, validatorUrl:null, queryConfigEnabled:false,
    requestInterceptor:req => {
      const path = sameOrigin(req.url);
      if (!path.startsWith('/api/')) throw new Error('Only same-origin marketplace API requests are permitted');
      req.credentials = 'same-origin';
      if (csrf && !['GET','HEAD','OPTIONS'].includes((req.method || 'GET').toUpperCase())) {
        req.headers = req.headers || {};
        req.headers['X-CSRF-Token'] = csrf;
      }
      return req;
    },
    responseInterceptor:res => {
      const path = sameOrigin(res.url || '');
      if (res.status >= 200 && res.status < 300) {
        if (path === '/api/auth/logout') csrf = '';
        if (authPaths.has(path)) {
          let data = res.obj;
          if (!data || typeof data !== 'object') { try { data = JSON.parse(res.text); } catch { data = null; } }
          if (data && typeof data.csrf_token === 'string') csrf = data.csrf_token;
        }
      } else if (res.status === 401) csrf = '';
      return res;
    }
  });
})();
