"""Only promote verified bytes. A skipped module is read from the live instance."""
from contextlib import contextmanager

import auth_artifact as artifact
import checkpoints
import cloudflare as deploy
import public_domains
import repair
from stack import read_json


def stage_module(root, settings, module):
    release = deploy.prepare(root, settings, 'server')
    source = release / 'source'
    deploy.app_command(source, 'server', ['npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund'], settings)
    artifact.install(source / 'server', module)
    destination = release / 'dry-run/server'
    deploy.wrangler(source, 'server', ['deploy', '--dry-run', '--outdir', str(destination)], settings)
    artifact.require((destination / artifact.MAIN).read_bytes() == module[0])
    return deploy.seal(release)


def verify_bindings(settings, role, release):
    folder = 'server' if role == 'server' else 'admin-panel'
    expected = read_json(release / 'source' / folder / 'wrangler.json')
    live = repair.worker(settings, role, workers_dev=expected['workers_dev'])
    repair.verify_worker_configuration(settings, role, live, expected)
    if expected['workers_dev']:
        namespace = deploy.cloud_api(settings, '/workers/subdomain')['subdomain']
        artifact.require(settings[role]['url'] == 'https://' + settings[role]['name'] + '.' + namespace + '.workers.dev')
    else:
        repair.bound_domain(settings, repair.domains(settings), role)
    if role == 'server':
        bindings = {b['name']: b for b in live['settings']['bindings']}
        artifact.require(('ASSETS' in bindings) == ('binding' in expected['assets']))
        artifact.require(('NACCOUNT_ENTRY_ORIGIN' in bindings) == public_domains.enabled(settings))
        email = bindings.get('CLOUDFLARE_EMAIL')
        if expected.get('send_email'):
            artifact.require(email and email['type'] == 'send_email' and email.get('allowed_sender_addresses') ==
                             expected['send_email'][0]['allowed_sender_addresses'])
        else:
            artifact.require(not email)
    return live['version']['id']


class Promotion:
    def __init__(self, request, settings):
        plan = request['executionPlan']
        self.settings = settings
        self.creating = request['action'] == 'deploy'
        self.item = plan['artifacts'][0]
        self.skip = bool(plan['skip'])
        self.mailbox = checkpoints.Mailbox()
        self.pinned = {}
        self.keys = None

    def prepare(self, root):
        if not self.creating:
            self.pinned = {r: checkpoints.version(self.settings, r) for r in ('server', 'admin')}
            if not public_domains.enabled(self.settings):
                self.keys = repair.key_witness(self.settings)
                path = '/workers/scripts/' + self.settings['server']['name'] + '/settings'
                bindings = {b['name']: b for b in deploy.cloud_api(self.settings, path)['bindings']}
                db, kv = bindings['DB'], bindings['KV']
                artifact.require(db['type'] == 'd1' and (db.get('id') or db.get('database_id')) == self.settings['database']['id']
                                 and kv['type'] == 'kv_namespace' and kv['namespace_id'] == self.settings['kvId'])
        if self.skip:
            module = artifact.live_module(self.settings, self.item)
        else:
            module = artifact.read_module(self.item)
        release = stage_module(root, self.settings, module)
        if self.skip:
            artifact.require(verify_bindings(self.settings, 'server', release) == self.pinned['server'])
        return release

    @contextmanager
    def writing(self, stage, role):
        current = None
        if stage == 'data-prepare':
            for name, expected in self.pinned.items():
                artifact.require(checkpoints.version(self.settings, name) == expected)
        if role != 'data':
            current = checkpoints.version(self.settings, role, creating=self.creating)
            artifact.require(self.creating or current == self.pinned[role])
        before = checkpoints.resources(self.settings, role, current)
        self.mailbox.send(stage, 'started', before)
        # On exception leave the acknowledged intent open: never invent a post-state.
        yield
        if role != 'data':
            self.pinned[role] = checkpoints.version(self.settings, role)
            artifact.require(current != self.pinned[role])
        after = checkpoints.resources(self.settings, role, self.pinned.get(role))
        self.mailbox.send(stage, 'succeeded', after)

    def verify_auth(self, release):
        current = verify_bindings(self.settings, 'server', release)
        artifact.require(current == self.pinned['server'])
        artifact.live_module(self.settings, self.item)
        artifact.require(checkpoints.version(self.settings, 'server') == current)
        if self.keys is not None:
            artifact.require(repair.key_witness(self.settings) == self.keys)

    def verify_admin(self, settings, release):
        artifact.require(verify_bindings(settings, 'admin', release) == self.pinned['admin'])
