"""Read-only recovery for one authenticated preservation failure."""
import copy
import os
from contextlib import ExitStack
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import repair
import springbok as sba
import preservation_repair as case
from stack import StackError, scratch, write_json


class PreservationRepairTests(unittest.TestCase):
    def setUp(self):
        self.root = scratch('naccount-preservation-test-')
        write_json(self.root / 'customizations/current.json', {'generation': case.GENERATION})
        manifest = sba.read_json(sba.ROOT / '.sba/manifest.json')
        manifest['version'] = '3.6.1'
        manifest['repairs'].append({
            'id': 'preservation-readonly', 'name': '只读核验当前数据与服务（不追认历史保全）',
            'fromActions': ['update'], 'fromErrorCodes': ['NACCOUNT_PRESERVATION_FAILED'],
            'secretNames': ['CLOUDFLARE_API_TOKEN'],
        })
        write_json(self.root / '.sba/manifest.json', manifest)
        self.settings = {
            'accountId': '1' * 32, 'database': {'id': '1' * 8 + '-2222-3333-4444-' + '5' * 12, 'name': 'naccount-db'},
            'kvId': '2' * 32, 'vars': {},
            'server': {'name': 'naccount-auth', 'url': 'https://auth.aiaimimi.com',
                       'accountUrl': 'https://account.aiaimimi.com', 'secretNames': []},
            'admin': {'name': 'naccount-admin', 'url': 'https://naccount-admin.yamiyu.com',
                      'spaClientId': 'fixture-spa', 's2sClientId': 'fixture-s2s'},
        }
        self.request = {
            'schemaVersion': 3, 'action': 'repair', 'repository': 'aiaimimi0920/NAccount',
            'sourceSha': 'a' * 40, 'applicationId': 'naccount-cloudflare', 'applicationVersion': '3.6.1',
            'environment': 'naccount', 'taskId': 'dc-' + '9' * 32, 'configuration': self.settings,
            'previous': {'sourceSha': '6992a08aee8742d7069bdd9120c586aef139ad1c', 'applicationVersion': '3.6.0'},
            'context': {'repairId': 'preservation-readonly', 'parentTaskId': 'dc-ffddb1705dcb45659f81258cba59d911',
                        'parentRunId': 48667525767, 'requestDigest': 'b' * 64, 'resultDigest': 'c' * 64,
                        'errorCode': 'NACCOUNT_PRESERVATION_FAILED'},
        }

    def test_current_manifest_refuses_historical_repair(self):
        manifest = sba.read_json(sba.ROOT / '.sba/manifest.json')
        self.assertNotIn('preservation-readonly', [item['id'] for item in manifest['repairs']])
        with patch.object(sba, 'clean'), patch.object(sba, 'git', return_value=self.request['sourceSha']):
            with self.assertRaisesRegex(StackError, 'Application or source identity mismatch'):
                sba.validated_request(self.request, sba.ROOT)
            with self.assertRaises(StackError):
                sba.validated_request(dict(self.request, applicationVersion=manifest['version']), sba.ROOT)

    def test_historical_request_only_accepts_the_fixed_parent(self):
        with patch.object(sba, 'clean'), patch.object(sba, 'git', return_value=self.request['sourceSha']):
            self.assertEqual(sba.validated_request(self.request, self.root), self.request)
            for section, name, value in (
                (None, 'action', 'update'), (None, 'environment', 'preview'),
                ('previous', 'sourceSha', 'f' * 40), ('previous', 'applicationVersion', '3.5.1'),
                ('context', 'parentTaskId', 'dc-' + '8' * 32), ('context', 'parentRunId', 1),
                ('context', 'resultDigest', 'untrusted'), ('context', 'errorCode', 'NACCOUNT_READINESS_FAILED'),
            ):
                request = copy.deepcopy(self.request)
                (request if section is None else request[section])[name] = value
                with self.subTest(name=name), self.assertRaises(StackError):
                    sba.validated_request(request, self.root)

    def test_read_only_flow_fails_closed_on_drift(self):
        for failure in ('none', 'migration', 'portal', 'runtime', 'data', 'keys', 'admin', 'readiness', 'generation'):
            with self.subTest(failure=failure), ExitStack() as stack:
                stack.enter_context(patch.dict(os.environ, {'SBA_EXECUTE': '1', 'CLOUDFLARE_API_TOKEN': 'fixture'}, clear=True))
                init = stack.enter_context(patch.object(case, 'Stack'))
                if failure == 'generation':
                    stack.enter_context(patch.object(case, 'read_json', return_value={'generation': 'other'}))
                migrations = stack.enter_context(patch.object(case.lifecycle, 'source_migrations', return_value=['0054']))
                check_migrations = stack.enter_context(patch.object(case.lifecycle, 'check_migrations',
                    side_effect=StackError('migration drift') if failure == 'migration' else None))
                portal = stack.enter_context(patch.object(case.portal, 'configure',
                    side_effect=StackError('portal drift') if failure == 'portal' else None))
                for module, name, label in ((case, 'runtime_witness', 'runtime'), (repair, 'data_witness', 'data'),
                                            (repair, 'key_witness', 'keys')):
                    stack.enter_context(patch.object(module, name, side_effect=['same', 'changed' if failure == label else 'same']))
                for module, name in ((case.deploy, 'build'), (case.deploy, 'publish'), (case.deploy, 'wrangler'),
                                     (case.deploy, 'bootstrap_keys'), (case.lifecycle, 'export_snapshot')):
                    stack.enter_context(patch.object(module, name, side_effect=AssertionError('operation not allowed')))
                admin = Mock(side_effect=[(self.settings, 'fixture-secret'),
                    (self.settings, 'changed-secret' if failure == 'admin' else 'fixture-secret')])
                readiness = Mock(return_value=[{'id': 'oidc-discovery', 'passed': True}],
                                 side_effect=StackError('not ready') if failure == 'readiness' else None)
                stages = []
                run = lambda: repair.execute(self.request, self.settings, self.root,
                                             lambda stage, writes: stages.append((stage, writes)), admin, readiness)
                if failure == 'none':
                    status, checks, extra = run()
                    self.assertEqual((status, extra), ('succeeded', None))
                    self.assertEqual({r['id'] for r in checks if r['passed']}, {
                        'oidc-discovery', 'read-only-verification', 'historical-preservation-unconfirmed',
                        'repair-completed', 'data-preserved', 'unchanged-resources-verified', 'service-ready'})
                    init.return_value.initialize.assert_called_once_with()
                    migrations.assert_called_once_with(self.root / 'melody-auth')
                    check_migrations.assert_called_once_with(self.settings, ['0054'], complete=True)
                    portal.assert_called_once_with(self.settings, case.lifecycle.query, read_only=True)
                    readiness.assert_called_once_with(self.settings)
                    self.assertEqual(admin.call_count, 2)
                    self.assertTrue(all(call.kwargs == {'read_only': True} for call in admin.call_args_list))
                else:
                    with self.assertRaises(StackError):
                        run()
                self.assertTrue(all(not writes for _, writes in stages))

    def test_runtime_witness_checks_version_domains_and_resource_identity(self):
        for failure in ('none', 'version', 'domains', 'database', 'namespace', 'admin-binding'):
            with self.subTest(failure=failure), ExitStack() as stack:
                expected = {'compatibility_date': '2025-01-01', 'assets': {'binding': 'ASSETS'}}
                bindings = {
                    'server': [{'name': 'DB', 'type': 'd1', 'id': self.settings['database']['id']},
                               {'name': 'KV', 'type': 'kv_namespace',
                                'namespace_id': 'other' if failure == 'namespace' else self.settings['kvId']}],
                    'admin': [{'name': 'SERVER_CLIENT_SECRET',
                               'type': 'plain_text' if failure == 'admin-binding' else 'secret_text'}],
                }
                def worker(_, role):
                    return {'settings': {'compatibility_date': expected['compatibility_date'],
                                         'bindings': [*bindings[role], {'name': 'ASSETS', 'type': 'assets'}]},
                            'version': {'id': 'other' if failure == 'version' else case.VERSIONS[role],
                                        'resources': {'script_runtime': {'assets': {'base_path': '/'}}}}}
                stack.enter_context(patch.object(repair, 'worker', side_effect=worker))
                stack.enter_context(patch.object(case.deploy, 'server_config', return_value=expected))
                stack.enter_context(patch.object(case.deploy, 'admin_config', return_value=expected))
                stack.enter_context(patch.object(case.public_domains, 'inventory', side_effect=lambda _, role, hosts: {
                    host: 'domain-' + host for host in hosts if not (failure == 'domains' and role == 'admin')}))
                cloud = stack.enter_context(patch.object(case.deploy, 'cloud_api', return_value={
                    'uuid': self.settings['database']['id'], 'name': 'other' if failure == 'database' else 'naccount-db',
                }))
                if failure == 'none':
                    self.assertRegex(case.runtime_witness(self.settings, sba.ROOT), r'^[a-f0-9]{64}$')
                    cloud.assert_called_once_with(self.settings, '/d1/database/' + self.settings['database']['id'])
                else:
                    with self.assertRaises(StackError):
                        case.runtime_witness(self.settings, sba.ROOT)
