"""Finish one 3.5.0 domain cutover that demonstrably stopped before the first write."""
import hashlib
import os

import cloudflare as deploy
import lifecycle
import portal
import public_domains
import public_readiness
import repair
from stack import Stack, read_json, scratch

OLD = 'https://naccount-auth.aiaimimi.com'
VERSIONS = {'server': 'babd0c00-b232-422e-901e-03f6146276e7', 'admin': 'a65402ec-e407-4386-ba9e-43af2e63ee2d'}
ORIGINAL_IDS = {'server': '598bbf494fe9bc842cb7e04a487ecd04e8558463a30a38d1e341a78efb823512',
                'admin': '9c7e2e47bcd5a5b2cbd757773f75504e87494aa80d9eb4b711a203b02063608a'}
GENERATION = '003ec65fce4df13030c875af67b527ffcde03e114b60a40e8574c0cb4ab41aa9'
CONFIG_DIGEST = '39bf78d338b8afd53201e434bef6848d96e831bc454228832d3be260abdaa62c'


def validate_parent(request):
    repair.require(request.get('action') == 'repair' and request.get('applicationVersion') == '3.5.1')
    repair.require(request.get('previous') == {
        'applicationVersion': '3.5.0', 'sourceSha': '93ed9e4bd30bd9045f6b0bd332f9481408dc7a61'})
    # SpringBok constructs this context from the verified parent receipt, not from caller-supplied flags.
    repair.require(request.get('context') == {
        'repairId': 'public-domain-cutover', 'parentTaskId': 'dc-3738332138b6419db1868b358c5f31aa',
        'parentRunId': 47115160239, 'errorCode': 'NACCOUNT_CONFIGURATION_FAILED',
        'requestDigest': '47a6d4359fcd3a3100ed02fe8ab3110d2565814a8832ea5bd74217cae52c2483',
        'resultDigest': '9b343000785dce26164dc10c5c57b809dc943f2f773341ff18cf86d5233076e9'})
    repair.require(repair.digest(request.get('configuration')) == CONFIG_DIGEST)


def schema(settings, source):
    expected = sorted(f.name for f in (source / 'server/migrations/sqlite').glob('*.sql'))
    applied = sorted(r['name'] for r in lifecycle.query(settings, 'SELECT name FROM d1_migrations'))
    repair.require(expected and expected[-1] == '0053_naccount_hosted_vault.sql' and expected == applied)
    rows = lifecycle.query(settings, "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT GLOB "
                           "'sqlite_*' AND name NOT GLOB '_cf_*' ORDER BY type,name")
    repair.require(rows)
    return repair.digest(rows)


def worker_state(settings, role, *, original):
    domains = public_domains.preflight(settings, role, must_exist=True)
    if original or role == 'admin':
        host = public_domains.hostname(OLD if role == 'server' else settings['admin']['url'])
        repair.require(set(domains) == {host} and hashlib.sha256(domains[host].encode('ascii')).hexdigest() == ORIGINAL_IDS[role])
    else:
        repair.require(set(domains) == public_domains.hosts_for(settings, role))
    worker = repair.worker(settings, role)  # Requires a single 100% version, no workers.dev / preview aliases.
    repair.require((worker['version']['id'] == VERSIONS[role]) == original)
    bindings = {r['name']: r for r in worker['settings']['bindings']}
    issuer = OLD if original else settings['server']['url']
    if role == 'server':
        repair.require(bindings['AUTH_SERVER_URL'].get('text') == issuer)
        if original:
            repair.require('NACCOUNT_ENTRY_ORIGIN' not in bindings)
        else:
            repair.require(bindings['NACCOUNT_ENTRY_ORIGIN'].get('text') == settings['server']['accountUrl'] and
                           bindings['ASSETS'].get('type') == 'assets')
    else:
        repair.require(bindings['NEXT_PUBLIC_SERVER_URI'].get('text') == issuer and
                       bindings['SERVER_CLIENT_SECRET'].get('type') == 'secret_text' and bindings['ASSETS'].get('type') == 'assets')
        for key, value in deploy.admin_env(settings).items():
            if key != 'NEXT_PUBLIC_SERVER_URI':
                repair.require(bindings[key].get('text') == value)
    return domains


def execute(request, settings, root, on_stage, configure_admin, readiness):
    repair.validate_context(request)
    repair.require(os.environ.get('SBA_EXECUTE') == '1' and os.environ.get('CLOUDFLARE_API_TOKEN'))
    repair.require(not settings['server']['secretNames'] and read_json(root / 'customizations/current.json') == {'generation': GENERATION})
    on_stage('upstream', False)
    Stack(root).initialize()
    on_stage('configuration', False)
    settings, secret = configure_admin(settings, read_only=True)
    donor = {**settings, 'server': {**settings['server'], 'url': OLD, 'accountUrl': ''}}
    domains = {r: worker_state(settings, r, original=True) for r in VERSIONS}
    print('NACCOUNT_DOMAIN_CUTOVER original-workers-and-bindings-verified', flush=True)
    old_schema = schema(settings, root / 'melody-auth')
    portal.configure(donor, lifecycle.query, read_only=True)
    public_readiness.check_admin(donor)
    keys = repair.key_witness(settings)
    print('NACCOUNT_DOMAIN_CUTOVER original-schema-callback-access-and-keys-verified', flush=True)
    releases = {}
    for role in VERSIONS:
        on_stage(role + '-build', False)
        release = releases[role] = deploy.build(root, settings, role)
        checked, receipt = deploy.checked_release(release)
        repair.require(checked == settings and receipt['component'] == role)

    on_stage('snapshot', False)
    snapshot = lifecycle.export_snapshot(settings, scratch('naccount-domain-repair-'))
    lifecycle.record_recovery_point(settings, snapshot)
    lifecycle.prove_rows(settings, snapshot['witness'], exact=True)
    after = portal.expected_rows_after_cutover(settings, snapshot['witness'], lifecycle.query)
    repair.require(schema(settings, releases['server'] / 'source') == old_schema)
    repair.require(configure_admin(settings, read_only=True) == (settings, secret) and repair.key_witness(settings) == keys)
    repair.require({r: worker_state(settings, r, original=True) for r in VERSIONS} == domains)
    # First mutation: compare-and-set only the original active portal client's callback. No migration or bootstrap.
    on_stage('server-publish', True)
    portal.configure(settings, lifecycle.query, previous_redirect=OLD + '/account')
    deploy.publish(releases['server'], migrate=False, portal_read_only=True, expected_domains={'server': domains['server']})
    on_stage('admin-publish', True)
    repair.require(worker_state(settings, 'admin', original=True) == domains['admin'])
    repair.require(configure_admin(settings, read_only=True) == (settings, secret))
    with deploy.temporary_secret('SERVER_CLIENT_SECRET', secret):
        deploy.publish(releases['admin'], migrate=False, expected_domains={'admin-panel': domains['admin']})
    on_stage('preservation', True)
    for role in VERSIONS:
        worker_state(settings, role, original=False)
    lifecycle.prove_rows(settings, after, exact=True)
    repair.require(schema(settings, releases['server'] / 'source') == old_schema and repair.key_witness(settings) == keys)
    portal.configure(settings, lifecycle.query, read_only=True)
    on_stage('readiness', True)
    checks = readiness(settings)
    checks.extend({'id': name, 'passed': True} for name in (
        'backup-created', 'data-preserved', 'existing-keys-preserved', 'unchanged-resources-verified', 'service-ready', 'repair-completed'))
    return 'succeeded', checks, None
