"""Branded cutover tests; use fake provider state, never real domains or account IDs."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cloudflare as deploy
import lifecycle
import public_domains as domains
import public_readiness as ready
from stack import StackError, run


class PublicDomainTests(unittest.TestCase):
    def setUp(self):
        self.issuer, self.entry = 'https://auth.example.test', 'https://account.example.test'
        self.old = 'old.example.test'
        self.settings = {'server': {'name': 'auth-worker', 'url': self.issuer, 'accountUrl': self.entry},
                         'admin': {'name': 'admin-worker', 'url': 'https://admin.example.test'},
                         'database': {'id': 'db-fixture'}, 'kvId': 'kv-fixture', 'vars': {}}
        self.rows = {self.old: 'a' * 32}

    def test_exact_origins_and_preview(self):
        domains.validate(self.settings)
        for value in (None, False, self.issuer, self.settings['admin']['url'], self.entry + '/', self.entry + '?',
                      'https://u@account.example.test', 'http://account.example.test', 'https://x.y.workers.dev',
                      'https://a..example.test', 'https://account.example.test:443'):
            with self.subTest(value=value), self.assertRaises((StackError, ValueError)):
                domains.validate({**self.settings, 'server': {**self.settings['server'], 'accountUrl': value}})
        with self.assertRaises(StackError):
            domains.validate({**self.settings, '_sbaPreview': True})
        with self.assertRaises(StackError):
            lifecycle.isolated_settings(self.settings)
        with self.assertRaises(StackError):
            domains.validate({**self.settings, 'vars': {'NACCOUNT_ENTRY_ORIGIN': self.issuer}})
        disabled = copy.deepcopy(self.settings)
        disabled['server'].pop('accountUrl')
        domains.validate(disabled)
        self.assertFalse(domains.enabled(disabled))

    def test_real_js_host_router(self):
        test = Path(__file__).with_name('account_entry.test.mjs')
        run(['node', str(test)], test.parent)

    def provider_rows(self):
        return [{'id': i, 'service': 'auth-worker', 'environment': 'production', 'hostname': h}
                for h, i in self.rows.items()]

    def test_domain_binding_id_is_not_an_account_id_or_an_arbitrary_path(self):
        for value in ('01234567' * 4, '01234567' * 5, None, 123, '', 'f'*31, '0'*33, '1'*39, '1'*41,
                      'a'*39+'/', 'g'*40, 'A'*32, 'f'*40+'\n', '0'*32+'/records'):
            self.rows = {self.old: value}
            with self.subTest(value=value), patch('repair.domains', return_value=self.provider_rows()):
                if value in ('01234567'*4, '01234567'*5):
                    self.assertEqual(domains.inventory(self.settings, 'server', {self.old}), self.rows)
                else:
                    with self.assertRaises(StackError): domains.inventory(self.settings, 'server', {self.old})
        self.rows = {self.old: 'a'*40, 'auth.example.test': 'a'*40}
        with patch('repair.domains', return_value=self.provider_rows()), self.assertRaises(StackError):
            domains.inventory(self.settings, 'server', {self.old})

    def test_preflight_validates_real_worker_storage_and_live_issuer(self):
        settings = {'bindings': [{'name': 'DB', 'type': 'd1', 'id': 'db-fixture'},
                                 {'name': 'KV', 'type': 'kv_namespace', 'namespace_id': 'kv-fixture'},
                                 {'name': 'AUTH_SERVER_URL', 'type': 'plain_text', 'text': 'https://' + self.old}]}
        for mutation in ('none', 'missing', 'db', 'kv', 'unexpected', 'occupied', 'alias', 'wrong-issuer'):
            live = copy.deepcopy(settings)
            rows = self.provider_rows()
            if mutation == 'missing': live = None
            if mutation == 'db': live['bindings'][0]['id'] = 'other'
            if mutation == 'kv': live['bindings'][1]['namespace_id'] = 'other'
            if mutation == 'wrong-issuer': live['bindings'][2]['text'] = self.issuer
            if mutation == 'unexpected': rows.append({**rows[0], 'id': 'b'*32, 'hostname': 'other.example.test'})
            if mutation == 'occupied': rows.append({**rows[0], 'service': 'someone-else', 'hostname': 'account.example.test'})
            if mutation == 'alias': live['bindings'].append({'name': 'NACCOUNT_ENTRY_ORIGIN', 'text': self.entry})
            with self.subTest(mutation=mutation), patch('repair.domains', return_value=rows), \
                    patch.object(lifecycle, 'maybe_get', return_value=live):
                if mutation == 'none':
                    self.assertEqual(domains.preflight(self.settings, 'server', must_exist=True), self.rows)
                else:
                    with self.assertRaises(StackError):
                        domains.preflight(self.settings, 'server', must_exist=True)

    def test_prior_workers_dev_issuer_is_verified_but_never_owned_as_custom_domain(self):
        worker = {'bindings': [{'name': 'DB', 'type': 'd1', 'id': 'db-fixture'},
                               {'name': 'KV', 'type': 'kv_namespace', 'namespace_id': 'kv-fixture'},
                               {'name': 'AUTH_SERVER_URL', 'text': 'https://auth-worker.team.workers.dev'}]}
        for namespace, active, rows in [('team', True, []), ('other', True, []), ('team', False, []),
                                        ('team', True, self.provider_rows())]:
            with self.subTest(namespace=namespace, active=active, rows=rows), \
                    patch('repair.domains', return_value=rows), patch.object(lifecycle, 'maybe_get', return_value=worker), \
                    patch.object(deploy, 'cloud_api', side_effect=[{'subdomain': namespace}, {'enabled': active}]) as reads:
                if namespace == 'team' and active and not rows:
                    self.assertEqual(domains.preflight(self.settings, 'server', must_exist=True), {})
                else:
                    with self.assertRaises(StackError): domains.preflight(self.settings, 'server', must_exist=True)
                self.assertEqual([call.args[1] for call in reads.call_args_list],
                                 ['/workers/subdomain', '/workers/scripts/auth-worker/subdomain'])

    def test_does_not_replace_dns_or_retire_before_verified_rebind(self):
        for mode in ('ok', 'dns-conflict', 'not-ready', 'id-changed', 'unexpected-binding', 'provider-alias'):
            self.rows = {self.old: '01234567' * 5}
            before = self.rows.copy()
            writes = []
            def api(_s, path, *, method='GET', payload=None):
                if method == 'GET':
                    self.assertEqual(path, '/workers/scripts/auth-worker/subdomain')
                    return {'enabled': mode == 'provider-alias', 'previews_enabled': False}
                writes.append(method)
                if method == 'DELETE':
                    self.assertEqual(path, '/workers/domains/' + before[self.old])
                    self.rows.pop(self.old)
                    return
                self.assertEqual(path, '/workers/scripts/auth-worker/domains/records')
                self.assertEqual(payload, {'origins': [{'hostname': h} for h in sorted(
                    [self.old, 'account.example.test', 'auth.example.test'])],
                    'override_scope': False, 'override_existing_origin': False, 'override_existing_dns_record': False})
                if mode == 'dns-conflict': raise StackError('DNS conflict')
                self.rows.update({'auth.example.test': 'b'*40, 'account.example.test': 'c'*32})
                if mode == 'unexpected-binding': self.rows['other.example.test'] = 'd'*32
            def observe(_s):
                self.assertIn(self.old, self.rows)
                if mode == 'not-ready': raise StackError('not ready')
                if mode == 'id-changed': self.rows[self.old] = 'e'*32
            with self.subTest(mode=mode), patch('repair.domains', side_effect=lambda _s: self.provider_rows()), \
                    patch.object(deploy, 'cloud_api', side_effect=api), patch.object(ready, 'wait_public', side_effect=observe):
                if mode == 'ok':
                    domains.bind(self.settings, 'server', before)
                    self.assertEqual(writes, ['PUT', 'DELETE'])
                    self.assertEqual(set(self.rows), {'auth.example.test', 'account.example.test'})
                else:
                    with self.assertRaises(StackError): domains.bind(self.settings, 'server', before)
                    self.assertEqual(writes, ['PUT'])
                    self.assertIn(self.old, self.rows)

    def test_readiness_observes_endpoints_callback_static_boundary_and_noncookie_redirect(self):
        config = {k: self.issuer + p for k, p in ready.ENDPOINTS.items()}
        config.update(issuer=self.issuer, code_challenge_methods_supported=['S256'],
                      token_endpoint_auth_methods_supported=['none'], id_token_signing_alg_values_supported=['RS256'])
        portal = {'clientId': 'naccount-user-portal', 'serverUri': self.issuer, 'redirectUri': self.issuer + '/account'}
        key = {'kty': 'RSA', 'alg': 'RS256', 'use': 'sig', 'kid': 'k1', 'n': 'abc', 'e': 'AQAB'}
        def result(payload):
            return 200, {'Content-Type': 'application/json'}, json.dumps(payload).encode()
        def probe(url, method='GET'):
            if url == self.issuer + '/.well-known/openid-configuration': return result(config)
            if url == self.issuer + '/.well-known/jwks.json': return result({'keys': [key]})
            if url == self.issuer + '/account/config': return result(portal)
            if url == self.issuer + '/account': return 200, {'Content-Type': 'text/html'}, b''
            if url == self.issuer + '/client.js': return 200, {'Content-Type': 'text/javascript'}, b''
            if url.startswith(self.entry + '/?'):
                return 302, {'Location': self.issuer + '/account#', 'Referrer-Policy': 'no-referrer'}, b''
            return 404, {}, b''
        with patch.object(ready, 'probe', side_effect=probe):
            self.assertEqual(len(ready.check_public(self.settings)), 4)
            for values, k, bad in ((config, 'token_endpoint', self.entry + '/token'), (portal, 'redirectUri', self.entry),
                                   (key, 'd', 'not-public'), (config, 'token_endpoint_auth_methods_supported', ['client_secret_basic'])):
                with self.subTest(k=k), patch.dict(values, {k: bad}), self.assertRaises(StackError):
                    ready.check_public(self.settings)

    def test_anonymous_admin_check_never_follows_offsite_and_rejects_access_to_users(self):
        for location, api_status, count in (('/en', 401, 3), ('https://unrelated.test/', 401, 1), ('/en', 200, 3)):
            with self.subTest(location=location, api_status=api_status), patch.object(ready, 'probe', side_effect=[
                    (307, {'Location': location}, b''), (200, {}, b''), (api_status, {}, b'')]) as probe:
                if location == '/en' and api_status == 401:
                    self.assertEqual(len(ready.check_admin(self.settings)), 2)
                else:
                    with self.assertRaises(StackError): ready.check_admin(self.settings)
                self.assertEqual(probe.call_count, count)

    def test_access_gated_admin_is_not_a_successful_admin_login(self):
        self.settings['admin']['url'] = 'https://naccount-admin.yamiyu.com'
        gate = 'https://aiaimimi.cloudflareaccess.com/cdn-cgi/access/login/naccount-admin.yamiyu.com'
        for location, deny, ok in [(gate+'?redirect_url=%2F', 403, True), (gate, 200, False),
                                   (gate.replace('aiaimimi.', 'other.'), 401, False),
                                   (gate.replace('login/naccount-', 'login/other-'), 401, False)]:
            with self.subTest(location=location, deny=deny), patch.object(ready, 'probe', side_effect=[
                    (302, {'Location': location}, b''), (deny, {}, b'')]) as reads:
                if ok:
                    self.assertEqual([c['id'] for c in ready.check_admin(self.settings)],
                                     ['admin-access-gated', 'anonymous-admin-api-denied'])
                else:
                    with self.assertRaises(StackError): ready.check_admin(self.settings)
                self.assertNotIn(location, [call.args[0] for call in reads.call_args_list])
