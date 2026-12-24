// The preflight bundle uses this entry for both branded and plain deployments.
import app from './src/index.tsx';

const headers = { 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff' };

export default {
  fetch(request, env, ctx) {
    // The promoted module also serves the plain, asset-first Worker profile.
    if (!env.NACCOUNT_ENTRY_ORIGIN && !env.ASSETS) return app.fetch(request, env, ctx);
    const url = new URL(request.url);
    const read = request.method === 'GET' || request.method === 'HEAD';
    if (url.origin === env.NACCOUNT_ENTRY_ORIGIN) {
      if (url.pathname !== '/') return new Response(null, { status: 404, headers });
      if (!read) return new Response(null, { status: 405, headers: { ...headers, Allow: 'GET, HEAD' } });
      // An explicit empty fragment prevents a browser inheriting a fragment from the old URL.
      return new Response(null, { status: 302, headers: { ...headers, Location: `${env.AUTH_SERVER_URL}/account#` } });
    }
    if (url.origin !== env.AUTH_SERVER_URL) return new Response(null, { status: 404, headers });
    // Match the static namespaces emitted by server/vite.config.ts. All auth routes stay with Hono.
    if (read && (/^\/(?:client\.(js|css)$|chunks\/|assets\/)/).test(url.pathname)) {
      return env.ASSETS.fetch(request);
    }
    return app.fetch(request, env, ctx);
  },
};
