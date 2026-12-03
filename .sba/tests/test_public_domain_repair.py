import copy
import hashlib
import os
from contextlib import ExitStack
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import public_domain_repair as cut
import repair
from stack import ROOT, StackError, read_json, scratch


class PublicDomainRepairTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {'accountId': 'c'*32, 'database': {'id': 'fixture', 'name': 'db'}, 'kvId': 'f'*32,
                    'server': {'url': 'https://auth.example.test', 'accountUrl': 'https://account.example.test',
                               'name': 'fixture-server', 'secretNames': []},
                    'admin': {'url': 'https://admin.example.test', 'name': 'fixture-admin',
                              'spaClientId': 'spa', 's2sClientId': 'service'}, 'vars': {}}
        self.request = {'action': 'repair', 'applicationVersion': '3.5.1', 'configuration': self.cfg,
                        'taskId': 'dc-'+'1'*32, 'previous': {'applicationVersion': '3.5.0',
                        'sourceSha': '93ed9e4bd30bd9045f6b0bd332f9481408dc7a61'},
                        'context': {'repairId': 'public-domain-cutover', 'parentTaskId': 'dc-3738332138b6419db1868b358c5f31aa',
                                    'parentRunId': 47115160239, 'errorCode': 'NACCOUNT_CONFIGURATION_FAILED',
                                    'requestDigest': '47a6d4359fcd3a3100ed02fe8ab3110d2565814a8832ea5bd74217cae52c2483',
                                    'resultDigest': '9b343000785dce26164dc10c5c57b809dc943f2f773341ff18cf86d5233076e9'}}

    def test_only_the_signed_no_write_update_with_its_original_configuration_is_repairable(self):
        row = next(r for r in read_json(ROOT / '.sba/manifest.json')['repairs'] if r['id'] == 'public-domain-cutover')
        self.assertEqual((row['fromActions'], row['fromErrorCodes'], row['secretNames']),
                         (['update'], ['NACCOUNT_CONFIGURATION_FAILED'], ['CLOUDFLARE_API_TOKEN']))
        parent_result = {'schemaVersion': 3, 'action': 'update', 'taskId': self.request['context']['parentTaskId'],
                         **self.request['previous'], 'status': 'failed', 'errorCode': row['fromErrorCodes'][0],
                         'checks': [{'id': 'cloud-writes-not-started', 'passed': True}]}
        self.assertEqual(repair.digest(parent_result), self.request['context']['resultDigest'])
        with patch.object(cut, 'CONFIG_DIGEST', repair.digest(self.cfg)):
            repair.validate_context(self.request)
            for path, value in [(('action',), 'update'), (('applicationVersion',), '3.5.2'),
                                (('previous','sourceSha'), '0'*40), (('previous','applicationVersion'), '3.4.0'),
                                (('context','parentRunId'), 47115160240), (('context','requestDigest'), 'a'*64),
                                (('context','resultDigest'), repair.digest({**parent_result, 'status':'unknown'})),
                                (('context','parentTaskId'), 'dc-'+'2'*32), (('configuration','kvId'), 'd'*32),
                                (('taskId',), self.request['context']['parentTaskId'])]:
                candidate = copy.deepcopy(self.request)
                (candidate if len(path)==1 else candidate[path[0]])[path[-1]] = value
                with self.subTest(path=path), self.assertRaises(StackError): repair.validate_context(candidate)

    def test_donor_schema_must_have_exactly_the_locked_migrations(self):
        source = scratch('naccount-domain-schema-')
        folder = source / 'server/migrations/sqlite'; folder.mkdir(parents=True)
        names = ['0001_initial.sql', '0053_naccount_hosted_vault.sql']
        for n in names: (folder/n).write_text('-- fixture', encoding='utf-8')
        for applied in (names, names[:-1], [*names,'another.sql'], [*names,names[0]]):
            with self.subTest(applied=applied), patch.object(cut.lifecycle, 'query', side_effect=[
                    [{'name': n} for n in applied], [{'name': 'app', 'sql': 'fixture'}]]):
                if applied == names: self.assertTrue(cut.schema(self.cfg, source))
                else:
                    with self.assertRaises(StackError): cut.schema(self.cfg, source)

    def test_old_worker_version_and_original_binding_both_required(self):
        host, ident = cut.public_domains.hostname(cut.OLD), 'a'*40
        worker = {'version': {'id': cut.VERSIONS['server']},
                  'settings': {'bindings': [{'name': 'AUTH_SERVER_URL', 'text': cut.OLD}]}}
        original = {**cut.ORIGINAL_IDS, 'server': hashlib.sha256(ident.encode()).hexdigest()}
        for drift in ('none','binding','host','worker','issuer','entry'):
            w, d = copy.deepcopy(worker), {host: ident}
            if drift == 'binding': d[host] = 'f'*40
            if drift == 'host': d = {'auth.example.test': ident}
            if drift == 'worker': w['version']['id'] = 'another-version'
            if drift == 'issuer': w['settings']['bindings'][0]['text'] = self.cfg['server']['url']
            if drift == 'entry': w['settings']['bindings'].append({'name': 'NACCOUNT_ENTRY_ORIGIN'})
            with self.subTest(drift=drift), patch.object(cut, 'ORIGINAL_IDS', original), \
                    patch.object(cut.public_domains, 'preflight', return_value=d), patch.object(repair, 'worker', return_value=w):
                if drift == 'none': self.assertEqual(cut.worker_state(self.cfg, 'server', original=True), d)
                else:
                    with self.assertRaises(StackError): cut.worker_state(self.cfg, 'server', original=True)

    def test_write_boundary_stops_on_drift_and_never_replays_migrations_or_bootstrap(self):
        folder = scratch('naccount-domain-flow-')
        for failure in ('none', 'schema', 'backup', 'second-server-check', 'keys-before', 'server', 'keys-after'):
            checkpoints, writes, reads = [], [], []
            def provider(_s, role, *, original):
                if failure == 'second-server-check' and role == 'server' and role in reads:
                    raise StackError('version drift')
                reads.append(role)
                return {role:'old-binding'} if original else {role:'new-binding'}
            def publish(path, *, migrate, expected_domains, portal_read_only=False):
                self.assertFalse(migrate)
                self.assertEqual(expected_domains, {('server' if path.name=='server' else 'admin-panel'):{path.name:'old-binding'}})
                self.assertEqual(portal_read_only, path.name=='server')
                writes.append(path.name)
                if failure == path.name: raise StackError('uncertain release')
            def configure(_s, _q, **kw):
                if not kw.get('read_only'):
                    self.assertEqual(kw, {'previous_redirect': cut.OLD+'/account'}); writes.append('portal')
            def admin(_s, *, read_only):
                self.assertTrue(read_only)
                return self.cfg, 'fixture-secret'
            with self.subTest(failure=failure), ExitStack() as st:
                stub = lambda obj, method, **kw: st.enter_context(patch.object(obj, method, **kw))
                st.enter_context(patch.dict(os.environ, {'SBA_EXECUTE':'1', 'CLOUDFLARE_API_TOKEN':'fixture'}, clear=True))
                st.enter_context(patch.object(cut, 'CONFIG_DIGEST', repair.digest(self.cfg)))
                stub(cut,'Stack'); stub(cut,'read_json',return_value={'generation':cut.GENERATION})
                stub(cut,'worker_state',side_effect=provider); stub(cut.public_readiness,'check_admin')
                stub(cut,'schema',side_effect=StackError('schema drift') if failure=='schema' else ['same']*3)
                stub(repair,'key_witness',side_effect=['same','different' if failure=='keys-before' else 'same',
                                                       'different' if failure=='keys-after' else 'same'])
                stub(cut.deploy,'build',side_effect=lambda _root,_s,r:folder/r)
                stub(cut.deploy,'checked_release',side_effect=lambda p:(self.cfg,{'component':p.name}))
                stub(cut.lifecycle,'export_snapshot',side_effect=StackError('backup failed') if failure=='backup' else None,
                     return_value={'witness':{'original':True}}); stub(cut.lifecycle,'record_recovery_point')
                prove = stub(cut.lifecycle,'prove_rows'); stub(cut.portal,'expected_rows_after_cutover',return_value={'after':True})
                stub(cut.portal,'configure',side_effect=configure); stub(cut.deploy,'publish',side_effect=publish)
                migrations = stub(cut.deploy,'wrangler'); bootstrap = stub(cut.deploy,'bootstrap_keys')
                args = (self.request, self.cfg, folder, lambda s,w: checkpoints.append((s,w)), admin, lambda _s:[])
                if failure == 'none':
                    state, checks, _ = cut.execute(*args)
                    self.assertEqual(state,'succeeded'); self.assertEqual(writes,['portal','server','admin'])
                    self.assertTrue({'repair-completed','backup-created','data-preserved','existing-keys-preserved',
                                     'unchanged-resources-verified','service-ready'} <= {c['id'] for c in checks if c['passed']})
                    self.assertEqual([c.args[1] for c in prove.call_args_list],[{'original':True},{'after':True}])
                    self.assertTrue(all(c.kwargs == {'exact':True} for c in prove.call_args_list))
                else:
                    with self.assertRaises(StackError): cut.execute(*args)
                    if failure not in ('server','keys-after'):
                        self.assertFalse(any(w for _,w in checkpoints)); self.assertEqual(writes,[])
                    else:
                        self.assertTrue(checkpoints[-1][1])
                        self.assertEqual(writes,['portal','server'] if failure=='server' else ['portal','server','admin'])
                migrations.assert_not_called(); bootstrap.assert_not_called()
                self.assertNotIn('SERVER_CLIENT_SECRET',os.environ)
