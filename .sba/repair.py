"""显式 admin-publish 修复；只发布后台，保全证据仅在内存中比较。"""
from __future__ import annotations

import hashlib
import json
import os
import re
from urllib.parse import quote, urlparse
from urllib.request import Request, HTTPRedirectHandler, build_opener

import cloudflare as deploy
import lifecycle
import public_domains
from stack import Stack, StackError, read_json


def require(condition):
    if not condition:
        raise StackError('Repair identity or preservation check failed; do not replay')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


ADMIN_PUBLISH_ERRORS = frozenset({
    'NACCOUNT_ADMIN_PUBLISH_FAILED',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_EXIT_NONZERO',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_NETWORK',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_SPAWN_FAILED',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_CF_10000',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_CF_10013',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_CF_10021',
    'NACCOUNT_ADMIN_PUBLISH_WRANGLER_SECRET_EXIT_NONZERO',
})


def validate_context(request):
    context = request.get('context')
    require(isinstance(context, dict) and set(context) == {
        'repairId', 'parentTaskId', 'parentRunId', 'requestDigest', 'resultDigest', 'errorCode'})
    allowed = {('admin-publish', code) for code in ADMIN_PUBLISH_ERRORS} | {
        ('security-migration', 'NACCOUNT_SERVER_PUBLISH_COMMAND_CF_7500'),
        ('readiness-only', 'NACCOUNT_READINESS_FAILED'),
        ('public-domain-cutover', 'NACCOUNT_CONFIGURATION_FAILED'),
        ('preservation-readonly', 'NACCOUNT_PRESERVATION_FAILED'),
    }
    require((context['repairId'], context['errorCode']) in allowed)
    if context['repairId'] == 'public-domain-cutover':
        from public_domain_repair import validate_parent
        validate_parent(request)
    if context['repairId'] == 'security-migration':
        require(request.get('previous') == {
            'applicationVersion': '3.2.0', 'sourceSha': 'a8621252ab167e70f4abae6896cc7458faf17235'})
    if context['repairId'] == 'readiness-only':
        require(request.get('previous') == {
            'applicationVersion': '3.2.1', 'sourceSha': 'ee09fb42efddcf1f96d1a84206ceeec578546c07'})
        require(context['parentTaskId'] == 'dc-9595995db7764b0e88462de04d63b56d'
                and context['parentRunId'] == 38021757950)
    require(isinstance(context['parentTaskId'], str) and re.fullmatch(r'dc-[a-f0-9]{32}', context['parentTaskId'])
            and context['parentTaskId'] != request['taskId'])
    require(type(context['parentRunId']) is int and 0 < context['parentRunId'] <= 9007199254740991)
    for name in ('requestDigest', 'resultDigest'):
        require(isinstance(context[name], str) and re.fullmatch(r'[a-f0-9]{64}', context[name]))
    if context['repairId'] == 'preservation-readonly':
        from preservation_repair import validate_parent
        validate_parent(request)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def key_witness(settings):
    token = os.environ.get('CLOUDFLARE_API_TOKEN'); require(bool(token))
    result = {}
    for name in sorted(deploy.KEY_NAMES):
        request = Request('https://api.cloudflare.com/client/v4/accounts/' + settings['accountId'] +
                          '/storage/kv/namespaces/' + settings['kvId'] + '/values/' + quote(name),
                          headers={'Authorization': 'Bearer ' + token, 'User-Agent': 'NAccount-SBA/3.0'})
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(65537)
            require(response.status == 200 and 0 < len(raw) <= 65536)
        result[name] = hashlib.sha256(raw).hexdigest()
    return result


def data_witness(settings):
    # 含迁移表、索引、触发器和视图；不将账号/客户端密钥或SQL导出写入artifact。
    schema = lifecycle.query(settings, "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' AND name NOT GLOB '_cf_*' ORDER BY type,name")
    tables = [row['name'] for row in schema if row['type'] == 'table']
    require(0 < len(tables) <= 100)
    result = {'schema': digest(schema), 'tables': {}}
    for table in tables:
        name = lifecycle.sql_name(table)
        columns = [row['name'] for row in lifecycle.query(settings, 'PRAGMA table_info(' + name + ')')]
        require(bool(columns))
        hashes = lifecycle.fetch_table_digests(
            lifecycle.query, settings, table, columns,
            max_rows=100000, max_json_bytes=64 * 1024 * 1024,
            overflow_error='Repair data witness exceeds bounded size')
        result['tables'][table] = digest({'columns': columns, 'rows': sorted(hashes)})
    require(not lifecycle.query(settings, 'PRAGMA foreign_key_check'))
    return result


def domains(settings):
    result = []
    for page in range(1, 21):
        rows = deploy.cloud_api(settings, '/workers/domains?per_page=100&page=' + str(page))
        require(isinstance(rows, list) and len(rows) <= 100)
        result.extend(rows)
        if len(rows) < 100:
            return result
    raise StackError('Repair domain inventory incomplete')


def worker(settings, role, *, workers_dev=False):
    path = '/workers/scripts/' + settings[role]['name']
    configuration = deploy.cloud_api(settings, path + '/settings')
    subdomain = deploy.cloud_api(settings, path + '/subdomain')
    deployments = deploy.cloud_api(settings, path + '/deployments')['deployments']
    require(bool(deployments))
    current = deployments[0]
    require(len(current['versions']) == 1 and current['versions'][0]['percentage'] == 100)
    version_id = current['versions'][0]['version_id']
    require(isinstance(version_id, str) and re.fullmatch(r'[a-f0-9-]{36}', version_id))
    version = deploy.cloud_api(settings, path + '/versions/' + version_id)
    require(version['id'] == version_id)
    require(subdomain.get('enabled') is workers_dev and subdomain.get('previews_enabled') is False)
    return {'settings': configuration, 'subdomain': subdomain, 'deployment': current, 'version': version}


def role_domains(settings, rows, role):
    hosts = public_domains.hosts_for(settings, role)
    return sorted((row for row in rows if row.get('service') == settings[role]['name'] or row.get('hostname') in hosts),
                  key=lambda r: r['hostname'])


def bound_domain(settings, rows, role):
    selected = role_domains(settings, rows, role)
    hosts = public_domains.hosts_for(settings, role)
    require(len(selected) == len(hosts) and {r['hostname'] for r in selected} == hosts
            and all(r['service'] == settings[role]['name'] and r['environment'] == 'production' for r in selected))
    return selected


def verify_worker_configuration(settings, role, worker, expected):
    config = worker['settings']
    require(config.get('compatibility_date') == expected['compatibility_date'])
    require(set(config.get('compatibility_flags', [])) == set(expected.get('compatibility_flags', [])))
    bindings = {row['name']: row for row in config['bindings']}
    for name, value in expected.get('vars', {}).items():
        binding = bindings.get(name, {})
        if isinstance(value, str):
            require(binding.get('type') == 'plain_text' and binding.get('text') == value)
        else:
            require(binding.get('type') == 'json' and binding.get('json') == value)
    require(bool(worker['version']['resources'].get('script_runtime', {}).get('assets', {}).get('base_path')))
    asset_binding = expected.get('assets', {}).get('binding')
    if asset_binding:
        require(bindings.get(asset_binding, {}).get('type') == 'assets')
    if role == 'server':
        db, kv = bindings.get('DB', {}), bindings.get('KV', {})
        require(db.get('type') == 'd1' and (db.get('id') or db.get('database_id')) == settings['database']['id'])
        require(kv.get('type') == 'kv_namespace' and kv.get('namespace_id') == settings['kvId'])
    else:
        require(bindings.get('SERVER_CLIENT_SECRET', {}).get('type') == 'secret_text')


def preflight(settings):
    rows = domains(settings); auth = worker(settings, 'server'); admin = worker(settings, 'admin')
    require(not role_domains(settings, rows, 'admin'))
    configuration = admin['settings']
    require(configuration.get('compatibility_date') == '' and configuration.get('annotations', {}).get('workers/triggered_by') == 'secret')
    require(configuration.get('bindings') == [{'name': 'SERVER_CLIENT_SECRET', 'type': 'secret_text'}])
    require(not admin['version']['resources'].get('script_runtime', {}).get('assets'))
    bindings = {row['name']: row for row in auth['settings']['bindings']}
    require(bindings['DB']['type'] == 'd1' and (bindings['DB'].get('id') or bindings['DB'].get('database_id')) == settings['database']['id'])
    require(bindings['KV']['type'] == 'kv_namespace' and bindings['KV']['namespace_id'] == settings['kvId'])
    require(bool(auth['settings'].get('compatibility_date')))
    require(deploy.cloud_api(settings, '/d1/database/' + settings['database']['id'])['name'] == settings['database']['name'])
    return {'auth': digest(auth), 'domain': digest(bound_domain(settings, rows, 'server')), 'admin': digest(admin)}


def published(settings, before, release):
    admin = worker(settings, 'admin'); expected = read_json(release / 'source/admin-panel/wrangler.json')
    require(digest(admin) != before['admin'])
    config = admin['settings']; bindings = {row['name']: row for row in config['bindings']}
    require(config.get('compatibility_date') == expected['compatibility_date'])
    require(set(config.get('compatibility_flags', [])) == set(expected.get('compatibility_flags', [])))
    require(bindings['SERVER_CLIENT_SECRET']['type'] == 'secret_text' and bindings['ASSETS']['type'] == 'assets')
    for name, value in deploy.admin_env(settings).items():
        require(bindings[name]['type'] == 'plain_text' and bindings[name].get('text') == value)
    require(bool(admin['version']['resources']['script_runtime'].get('assets', {}).get('base_path')))
    rows = domains(settings); bound_domain(settings, rows, 'admin')
    require(digest(worker(settings, 'server')) == before['auth'])
    require(digest(bound_domain(settings, rows, 'server')) == before['domain'])


def execute(request, settings, root, on_stage, configure_admin, readiness):
    require(os.environ.get('SBA_EXECUTE') == '1' and bool(os.environ.get('CLOUDFLARE_API_TOKEN')))
    if request['context']['repairId'] == 'readiness-only':
        from readiness_repair import execute as verify
        return verify(request, settings, root, on_stage, configure_admin, readiness)
    if request['context']['repairId'] == 'security-migration':
        from security_migration_repair import execute as resume
        return resume(request, settings, root, on_stage, configure_admin, readiness)
    if request['context']['repairId'] == 'public-domain-cutover':
        from public_domain_repair import execute as cutover
        return cutover(request, settings, root, on_stage, configure_admin, readiness)
    if request['context']['repairId'] == 'preservation-readonly':
        from preservation_repair import execute as verify_preservation
        return verify_preservation(request, settings, root, on_stage, configure_admin, readiness)
    on_stage('admin-config', False)
    before = preflight(settings)
    settings, secret = configure_admin(settings, read_only=True)
    on_stage('upstream', False); Stack(root).initialize()
    on_stage('admin-build', False); release = deploy.build(root, settings, 'admin')
    checked, receipt = deploy.checked_release(release)
    require(receipt['component'] == 'admin' and checked == settings)
    on_stage('preservation', False)
    require(preflight(settings) == before)
    data = data_witness(settings); keys = key_witness(settings)
    current, current_secret = configure_admin(settings, read_only=True)
    require(current == settings and current_secret == secret)
    with deploy.temporary_secret('SERVER_CLIENT_SECRET', secret):
        on_stage('admin-publish', True)
        deploy.publish(release, migrate=False)
    on_stage('preservation', True)
    require(data_witness(settings) == data and key_witness(settings) == keys)
    on_stage('readiness', True)
    published(settings, before, release)
    checks = readiness(settings, admin_http=False)
    checks.extend({'id': name, 'passed': True} for name in (
        'repair-completed', 'data-preserved', 'unchanged-resources-verified', 'service-ready'))
    return 'succeeded', checks, None
