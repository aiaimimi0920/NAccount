"""Reconcile a fixed 3.6.0 update without publishing or claiming historical preservation."""
import cloudflare as deploy
import lifecycle
import portal
import public_domains
import repair
from stack import Stack, read_json


GENERATION = 'a877a7dde985192b4c90f72a4ab3b78092182552d487c9f2f40d63ac6c6267fc'
VERSIONS = {
    'server': 'b94d7178-90a2-416c-9e39-b0aaad1890f9',
    'admin': 'dde9bf06-938a-4a49-bafa-0004a469aff4',
}


def validate_parent(request):
    repair.require(request.get('action') == 'repair' and request.get('applicationVersion') == '3.6.1'
                   and request.get('environment') == 'naccount')
    repair.require(request.get('previous') == {
        'applicationVersion': '3.6.0', 'sourceSha': '6992a08aee8742d7069bdd9120c586aef139ad1c'})
    # SpringBok constructs the context and configuration from the fixed, verified parent.
    context = request['context']
    repair.require(context['parentTaskId'] == 'dc-ffddb1705dcb45659f81258cba59d911'
                   and context['parentRunId'] == 48667525767)
    config = request['configuration']
    server, admin = config['server'], config['admin']
    repair.require((server['name'], server['url'], server.get('accountUrl')) ==
                   ('naccount-auth', 'https://auth.aiaimimi.com', 'https://account.aiaimimi.com'))
    repair.require((admin['name'], admin['url']) == ('naccount-admin', 'https://naccount-admin.yamiyu.com'))


def runtime_witness(settings, source):
    workers, domains = {}, {}
    for role, expected in (('server', deploy.server_config), ('admin', deploy.admin_config)):
        live = repair.worker(settings, role)
        repair.require(live['version']['id'] == VERSIONS[role])
        repair.verify_worker_configuration(settings, role, live, expected(source, settings))
        hosts = public_domains.hosts_for(settings, role)
        bound = public_domains.inventory(settings, role, hosts)
        repair.require(set(bound) == hosts)
        workers[role], domains[role] = live, bound
    database = settings['database']
    live_db = deploy.cloud_api(settings, '/d1/database/' + database['id'])
    repair.require((live_db.get('uuid'), live_db.get('name')) == (database['id'], database['name']))
    # The Worker binding and the actual reads of the three known KV keys both use the same namespace ID.
    return repair.digest({'workers': workers, 'domains': domains})


def execute(request, settings, root, on_stage, configure_admin, readiness):
    repair.validate_context(request)
    on_stage('upstream', False)
    repair.require(read_json(root / 'customizations/current.json') == {'generation': GENERATION})
    Stack(root).initialize()
    source = root / 'melody-auth'
    on_stage('configuration', False)
    configured, secret = configure_admin(settings, read_only=True)
    runtime = runtime_witness(configured, source)
    on_stage('preservation', False)
    data = repair.data_witness(configured)
    keys = repair.key_witness(configured)
    on_stage('migration-verification', False)
    lifecycle.check_migrations(configured, lifecycle.source_migrations(source), complete=True)
    on_stage('readiness', False)
    portal.configure(configured, lifecycle.query, read_only=True)
    checks = readiness(configured)
    on_stage('preservation', False)
    repair.require(configure_admin(settings, read_only=True) == (configured, secret))
    repair.require(repair.data_witness(configured) == data)
    repair.require(repair.key_witness(configured) == keys)
    repair.require(runtime_witness(configured, source) == runtime)
    # SpringBok requires data-preserved for this repair's interval, not for the parent update.
    return 'succeeded', checks + [{'id': name, 'passed': True} for name in (
        'repair-completed', 'read-only-verification', 'data-preserved', 'unchanged-resources-verified',
        'service-ready', 'historical-preservation-unconfirmed',
    )], None
