import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

// Keep the real edge entry intact. Stand in only for the Hono TS module (covered by its own suite).
registerHooks({ resolve(specifier, context, next) {
  if (specifier === './src/index.tsx' && context.parentURL.endsWith('/account_entry.mjs')) {
    return { url: 'data:text/javascript,export default {fetch: req => new Response("app:"+new URL(req.url).pathname)}', shortCircuit: true };
  }
  return next(specifier, context);
} });
const { default: worker } = await import('../account_entry.mjs');
const issuer = 'https://auth.example.test', entry = 'https://account.example.test';
const env = { AUTH_SERVER_URL: issuer, NACCOUNT_ENTRY_ORIGIN: entry, ASSETS: { fetch: () => new Response('asset') } };
const plain = await worker.fetch(new Request(issuer + '/account'), { AUTH_SERVER_URL: issuer }, {});
assert.equal(await plain.text(), 'app:/account');
const incomplete = await worker.fetch(new Request(entry + '/account'), { ...env, NACCOUNT_ENTRY_ORIGIN: '' }, {});
assert.equal(incomplete.status, 404);
const fetchAt = (url, method = 'GET') => worker.fetch(new Request(url, { method, headers: { 'X-Forwarded-Host': 'other.example.test' } }), env, {});
for (const method of ['GET', 'HEAD']) {
  const res = await fetchAt(`${entry}/?return_to=https://elsewhere.test&code=ignored#private`, method);
  assert.equal(res.status, 302);
  assert.equal(res.headers.get('Location'), `${issuer}/account#`);
  assert.equal(res.headers.get('Set-Cookie'), null);
  assert.equal(res.headers.get('Referrer-Policy'), 'no-referrer');
  assert.equal(await res.text(), '');
}
for (const method of ['OPTIONS', 'POST', 'PUT']) {
  const denied = await fetchAt(entry, method);
  assert.equal(denied.status, 405);
  assert.equal(denied.headers.get('Location'), null);
}
for (const path of ['/.well-known/openid-configuration', '/oauth2/v1/token', '/client.js', '/chunks/main.js', '/account']) {
  assert.equal((await fetchAt(entry + path)).status, 404);
  assert.equal((await fetchAt('https://old.example.test' + path)).status, 404);
}
assert.equal(await (await fetchAt(issuer + '/chunks/main.js')).text(), 'asset');
assert.equal(await (await fetchAt(issuer + '/client.css')).text(), 'asset');
assert.equal(await (await fetchAt(issuer + '/oauth2/v1/token', 'POST')).text(), 'app:/oauth2/v1/token');
assert.equal(await (await fetchAt(issuer + '/account/config')).text(), 'app:/account/config');
