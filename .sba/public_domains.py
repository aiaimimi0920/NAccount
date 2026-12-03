"""Branded custom domains: never let noninteractive Wrangler replace another origin or DNS record."""
import re
from urllib.parse import urlsplit

from stack import StackError


def require(condition, detail):
    if not condition:
        raise StackError('Public domain boundary: ' + detail)


def hostname(origin):
    require(isinstance(origin, str) and len(origin) <= 261, 'HTTPS origin required')
    host = urlsplit(origin).hostname
    require(host and origin == 'https://' + host and '.' in host and
            all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in host.split('.'))
            and not host.endswith('.workers.dev'), 'canonical custom HTTPS origin required')
    return host


def enabled(settings):
    return bool(settings['server'].get('accountUrl', ''))


def validate(settings):
    entry = settings['server'].get('accountUrl', '')
    if entry != '':
        hosts = {hostname(url) for url in (entry, settings['server']['url'], settings['admin']['url'])}
        require(len(hosts) == 3 and not settings.get('_sbaPreview'), 'three distinct non-preview origins required')
    require('NACCOUNT_ENTRY_ORIGIN' not in settings.get('vars', {}), 'entry origin must be a declared target')


def hosts_for(settings, role):
    hosts = {urlsplit(settings[role]['url']).hostname}
    if role == 'server' and enabled(settings):
        hosts.add(hostname(settings['server']['accountUrl']))
    return hosts


def inventory(settings, role, desired):
    import repair
    name = settings[role]['name']
    rows = [r for r in repair.domains(settings) if r['hostname'] in desired or r['service'] == name]
    require(all(r['service'] == name and r['environment'] == 'production' and
                isinstance(r.get('id'), str) and re.fullmatch(r'[a-f0-9]{32}', r['id']) for r in rows),
            'domain belongs to another service or has no confirmed provider ID')
    require(len({r['hostname'] for r in rows}) == len(rows), 'duplicate custom domain')
    return {r['hostname']: r['id'] for r in rows}


def preflight(settings, role, *, must_exist=False):
    import lifecycle
    name, desired = settings[role]['name'], hosts_for(settings, role)
    owned = inventory(settings, role, desired)
    worker = lifecycle.maybe_get(settings, '/workers/scripts/' + name + '/settings')
    if worker is None:
        require(not must_exist and not owned, 'existing instance Worker missing')
        return owned
    bindings = {r['name']: r for r in worker['bindings']}
    if role == 'server':
        db, kv = bindings.get('DB', {}), bindings.get('KV', {})
        require(db.get('type') == 'd1' and (db.get('id') or db.get('database_id')) == settings['database']['id']
                and kv.get('type') == 'kv_namespace' and kv.get('namespace_id') == settings['kvId'], 'auth storage drift')
        issuer = hostname(bindings.get('AUTH_SERVER_URL', {}).get('text'))
        old_entry = bindings.get('NACCOUNT_ENTRY_ORIGIN')
        expected = {issuer, hostname(old_entry.get('text'))} if old_entry else {issuer}
        require(set(owned) == expected, 'live auth origins do not match current Worker bindings')
    else:
        # A placeholder or a differently bound admin cannot be used as evidence of ownership.
        require(set(owned) == desired and bindings.get('NEXT_PUBLIC_CLIENT_URI', {}).get('text') == settings['admin']['url'],
                'admin origin differs from current instance')
    return owned


def bind(settings, role, before):
    import cloudflare as deploy
    desired = hosts_for(settings, role)
    require(inventory(settings, role, desired) == before, 'domain inventory changed during build or publish')
    missing = desired - before.keys()
    if missing:
        # Same endpoint as the pinned Wrangler, but explicitly *disable* every takeover flag.
        deploy.cloud_api(settings, '/workers/scripts/' + settings[role]['name'] + '/domains/records', method='PUT',
                         payload={'origins': [{'hostname': host} for host in sorted(set(before) | desired)],
                                  'override_scope': False, 'override_existing_origin': False,
                                  'override_existing_dns_record': False})
    after = inventory(settings, role, desired)
    require(set(after) == set(before) | desired and all(after[h] == ident for h, ident in before.items()),
            'custom domain assignment unconfirmed')
    if role == 'server':
        from public_readiness import wait_public
        wait_public(settings)
    for old in sorted(before.keys() - desired):
        # Never delete by hostname, or infer ownership from a name prefix. Read back the original ID again.
        require(inventory(settings, role, desired) == after, 'old domain ownership changed')
        deploy.cloud_api(settings, '/workers/domains/' + before[old], method='DELETE')
        del after[old]
    require(inventory(settings, role, desired) == after and set(after) == desired, 'final domain inventory unconfirmed')
