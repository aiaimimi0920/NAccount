// Run only with an SBA --component server/all dry-run release. No external traffic or production stores.
import assert from 'node:assert/strict';
import { generateKeyPairSync } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';

const release = path.resolve(process.argv[2] || ''), server = path.join(release, 'source', 'server');
const read = f => fs.readFile(f, 'utf8');
const cfg = JSON.parse(await read(path.join(server, 'wrangler.json')));
const { vars, assets } = cfg;
const issuer = vars.AUTH_SERVER_URL, entry = vars.NACCOUNT_ENTRY_ORIGIN;
assert.ok(new URL(issuer).hostname.endsWith('.test') && new URL(entry).hostname.endsWith('.test'),
  'Use reserved .test origins for this isolated fixture');
assert.equal(assets.run_worker_first, true);
assert.equal(assets.binding, 'ASSETS');
assert.deepEqual(cfg.routes, []);
const { Miniflare, convertV4MiniflareOptions } = createRequire(path.join(server, 'package.json'))('miniflare');
// Disable the host's default download of Request.cf metadata as well as Worker egress.
const mf = new Miniflare(convertV4MiniflareOptions({ host: '127.0.0.1', cf: false, workers: [{
  modules: true, script: await read(cfg.no_bundle ? path.join(server, cfg.main) : path.join(release, 'dry-run', 'server', 'naccount-public-entry.js')),
  name: cfg.name, compatibilityDate: cfg.compatibility_date, compatibilityFlags: cfg.compatibility_flags,
  bindings: vars, d1Databases: ['DB'], kvNamespaces: ['KV'],
  assets: { ...assets, directory: path.join(server, assets.directory),
    routerConfig: { has_user_worker: true, invoke_user_worker_ahead_of_assets: assets.run_worker_first } },
  outboundService: () => { throw new Error('Public bundle fixture forbids external traffic'); },
}] }));
try {
  const db = await mf.getD1Database('DB'), kv = await mf.getKVNamespace('KV');
  // Only anonymous portal columns are needed. No production data, passwords or credentials are loaded.
  await db.prepare('CREATE TABLE app(clientId TEXT, type TEXT, redirectUris TEXT, isActive INTEGER, deletedAt TEXT)').run();
  await db.prepare('INSERT INTO app VALUES (?,?,?,1,NULL)').bind(vars.NACCOUNT_PORTAL_CLIENT_ID, 'spa', issuer + '/account').run();
  const { publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  await kv.put('jwtPublicSecret', publicKey.export({ type: 'spki', format: 'pem' }));
  const req = (url, method = 'GET') => mf.dispatchFetch(url, { method, redirect: 'manual' });
  for (const method of ['GET', 'HEAD']) {
    const r = await req(entry + '/?state=ignore&return_to=ignore', method);
    assert.equal(r.status, 302); assert.equal(r.headers.get('Location'), issuer + '/account#');
    assert.equal(r.headers.get('Set-Cookie'), null);
  }
  assert.equal((await req(entry, 'POST')).status, 405);
  for (const p of ['/client.js', '/.well-known/openid-configuration', '/account/config', '/oauth2/v1/token']) {
    assert.equal((await req(entry + p)).status, 404);
    assert.equal((await req('https://former.example.test' + p)).status, 404);
  }
  const discovery = await (await req(issuer + '/.well-known/openid-configuration')).json();
  assert.equal(discovery.issuer, issuer);
  assert.ok(discovery.token_endpoint_auth_methods_supported.includes('none'));
  for (const [k,v] of Object.entries(discovery).filter(([k]) => k.endsWith('_endpoint') || k === 'jwks_uri')) {
    assert.equal(new URL(v).origin, issuer, k);
  }
  const { keys } = await (await req(discovery.jwks_uri)).json();
  assert.equal(keys[0].n, publicKey.export({ format: 'jwk' }).n);
  const portal = await (await req(issuer + '/account/config')).json();
  assert.equal(portal.serverUri, issuer); assert.equal(portal.redirectUri, issuer + '/account');
  assert.match(await (await req(issuer + '/account')).text(), /<title>.*NAccount/);
  for (const file of ['client.js', 'client.css']) {
    const bytes = Buffer.from(await (await req(issuer + '/' + file)).arrayBuffer());
    assert.ok(bytes.equals(await fs.readFile(path.join(server, assets.directory, file))), 'served bytes: ' + file);
  }
  assert.ok([401, 403].includes((await req(issuer + '/api/v1/users', 'HEAD')).status));
  console.log('PASS branded workerd: host/method isolation, actual static bytes, discovery, JWKS, portal, anonymous admin denial');
} finally {
  await mf.dispose();
}
