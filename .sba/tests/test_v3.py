"""非空 SQLite 快照、隔离代码和精确清理的无云写入回归。"""
import copy
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lifecycle as life
import springbok as sba
from stack import scratch, StackError, write_json, run


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.directory = scratch('naccount-v3-test-')
        self.environment = 'test-123456789abc'
        self.settings = {'accountId': '1'*32, 'database': {'id': '11111111-2222-3333-4444-555555555555', 'name': self.environment+'-db'}, 'kvId': '2'*32,
            'server': {'name': self.environment+'-auth', 'url': 'https://'+self.environment+'-auth.demo.workers.dev', 'secretNames': []},
            'admin': {'name': self.environment+'-admin', 'url': 'https://'+self.environment+'-admin.demo.workers.dev', 'spaClientId': '', 's2sClientId': ''}, 'vars': {'SUPPORTED_LOCALES': ['en', 'zh']}}
        self.request = {'schemaVersion': 3, 'taskId': 'dc-'+'3'*32, 'action': 'destroy-preview', 'repository': 'aiaimimi0920/NAccount', 'sourceSha': 'a'*40,
            'applicationId': 'naccount-cloudflare', 'applicationVersion': json.loads((sba.ROOT / '.sba/manifest.json').read_text(encoding='utf-8'))['version'], 'environment': self.environment, 'configuration': self.settings,
            'previous': {'sourceSha': 'a'*40, 'applicationVersion': json.loads((sba.ROOT / '.sba/manifest.json').read_text(encoding='utf-8'))['version']}, 'context': {'instanceId': 'dc-'+'4'*32, 'previewTaskId': 'dc-'+'4'*32, 'resultDigest': 'b'*64,
            'resources': [{'key': key, 'kind': kind, 'accountId': account, 'remoteId': remote, 'name': key} for key, kind, account, remote in sorted(life.inventory(self.settings))]}}

    def test_v3_request_binds_exact_test_inventory_and_rejects_production_cleanup(self):
        with patch.object(sba, 'clean'), patch.object(sba, 'git', return_value='a'*40):
            self.assertEqual(sba.validated_request(self.request, sba.ROOT), self.request)
            for mutation in ('id', 'environment', 'sha', 'extra'):
                value = copy.deepcopy(self.request)
                if mutation == 'id': value['context']['resources'][0]['remoteId'] = 'f'*32
                if mutation == 'environment': value['environment'] = 'production'
                if mutation == 'sha': value['previous']['sourceSha'] = 'b'*40
                if mutation == 'extra': value['context']['source'] = self.settings
                with self.assertRaises(StackError): sba.validated_request(value, sba.ROOT)

    def test_real_nonempty_snapshot_proves_values_not_just_counts(self):
        path = self.directory/'source.sql'
        path.write_text("CREATE TABLE user(id INTEGER PRIMARY KEY,email TEXT);INSERT INTO user VALUES(1,'first@example.invalid'),(2,'second@example.invalid');", encoding='utf-8')
        witness = life.snapshot_witness(path)
        db = sqlite3.connect(':memory:'); db.row_factory = sqlite3.Row; db.executescript(path.read_text())
        def query(_settings, sql, params=None): return [dict(row) for row in db.execute(sql, params or [])]
        try:
            with patch.object(life, 'query', side_effect=query):
                life.prove_rows(self.settings, witness)
                db.execute('ALTER TABLE user ADD COLUMN active INTEGER DEFAULT 1')
                db.execute("INSERT INTO user VALUES(3,'new@example.invalid',1)")
                life.prove_rows(self.settings, witness)
                db.execute("UPDATE user SET email='changed@example.invalid' WHERE id=1")
                with self.assertRaisesRegex(StackError, 'changed or lost'): life.prove_rows(self.settings, witness)
        finally: db.close()

    def test_keyset_pagination_and_transient_tables_do_not_break_preservation(self):
        path = self.directory / 'large.sql'
        inserts = ','.join(f"({i},'user{i}@example.invalid')" for i in range(1, 1105))
        path.write_text(
            f"CREATE TABLE user(id INTEGER PRIMARY KEY,email TEXT);INSERT INTO user VALUES {inserts};"
            "CREATE TABLE naccount_security_limit(bucket TEXT PRIMARY KEY,count INTEGER,expiresAt INTEGER);"
            "INSERT INTO naccount_security_limit VALUES('ip:1',2,1000);",
            encoding='utf-8')
        witness = life.snapshot_witness(path)
        self.assertNotIn('naccount_security_limit', witness)
        self.assertEqual(len(witness['user']['rows']), 1104)
        db = sqlite3.connect(':memory:'); db.row_factory = sqlite3.Row; db.executescript(path.read_text())
        seen_sql = []
        def query(_settings, sql, params=None):
            seen_sql.append(sql)
            return [dict(row) for row in db.execute(sql, params or [])]
        try:
            db.execute("DELETE FROM naccount_security_limit")
            with patch.object(life, 'query', side_effect=query):
                life.prove_rows(self.settings, witness)
            self.assertTrue(any('WHERE rowid > ?' in sql for sql in seen_sql))
            self.assertFalse(any('OFFSET' in sql for sql in seen_sql))
        finally:
            db.close()

    def test_snapshot_refuses_attach(self):
        path=self.directory/'unsafe.sql';path.write_text("ATTACH DATABASE 'outside.db' AS bad;", encoding='utf-8')
        with self.assertRaises(sqlite3.DatabaseError): life.snapshot_witness(path)

    def test_browser_session_churn_and_preview_cleanup_preserve_accounts(self):
        path = self.directory / 'sessions.sql'
        sql = ("CREATE TABLE user(id INTEGER PRIMARY KEY);INSERT INTO user VALUES(1);"
               "CREATE TABLE naccount_browser_session(id TEXT PRIMARY KEY, userId INTEGER REFERENCES user(id));"
               "INSERT INTO naccount_browser_session VALUES('live',1);")
        path.write_text(sql, encoding='utf-8')
        witness = life.snapshot_witness(path)
        self.assertEqual(set(witness), {'user'})
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.executescript(sql)
            def query(_settings, statement, params=None):
                self.assertIs(_settings, self.settings)
                return [dict(row) for row in db.execute(statement, params or [])]
            with patch.object(life, 'query', side_effect=query):
                life.clear_preview_browser_sessions(self.settings)
                self.assertFalse(query(self.settings, 'SELECT * FROM naccount_browser_session'))
                life.prove_rows(self.settings, witness, exact=True)

    def test_logout_registry_rejects_unsafe_locations_and_is_removed_from_preview(self):
        entry = {'clientId': 'rp-client', 'uri': 'https://rp.example.test/api/logout'}
        life.deploy.validate_logout_clients([entry])
        for bad in (None, [entry, entry], [None], [{'uri': entry['uri']}], [entry] * 65):
            with self.assertRaises(StackError):
                life.deploy.validate_logout_clients(bad)
        for uri in ('http://rp.example.test/logout', 'https://127.0.0.1/logout', 'https://user@rp.example.test/logout',
                    'https://rp.example.test/logout?secret=value', 'https://rp.example.test/logout#fragment'):
            with self.assertRaises(StackError):
                life.deploy.validate_logout_clients([dict(entry, uri=uri)])
        self.settings['vars']['NACCOUNT_BACKCHANNEL_LOGOUT'] = [entry]
        self.assertNotIn('NACCOUNT_BACKCHANNEL_LOGOUT', life.isolated_settings(self.settings)['vars'])
        self.assertEqual(self.settings['vars']['NACCOUNT_BACKCHANNEL_LOGOUT'], [entry])

    def test_account_security_migration_gate_and_preview_cleanup(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE d1_migrations(id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE naccount_activity(id,userId,kind,createdAt);
            CREATE TABLE naccount_step_up(proofHash,userId,binding,expiresAt,proofs,attempts);
            CREATE TABLE naccount_logout(sid,clientId,userId,securityVersion,registration,revokedAt,dueAt,attempts);
            CREATE TABLE naccount_link_request(securityVersion,browserSessionId);
            INSERT INTO naccount_activity(kind) VALUES('login');
            INSERT INTO naccount_logout(sid) VALUES('fixture');
            INSERT INTO naccount_step_up(userId) VALUES(1);
            INSERT INTO naccount_link_request(securityVersion) VALUES(0);
        """)
        names = [life.ACCOUNT_SECURITY_MIGRATION]
        db.execute('INSERT INTO d1_migrations(name) VALUES(?)', names)
        def query(_settings, sql, params=None):
            return [dict(row) for row in db.execute(sql, params or [])]
        with patch.object(life, 'query', side_effect=query):
            with self.assertRaisesRegex(StackError, 'security index'):
                life.check_migrations(self.settings, names, complete=True)
            for name in life.SECURITY_INDEXES:
                db.execute('CREATE INDEX ' + name + ' ON naccount_activity(id)')
            with self.assertRaisesRegex(StackError, 'security trigger'):
                life.check_migrations(self.settings, names, complete=True)
            for name in life.SECURITY_TRIGGERS:
                db.execute('CREATE TRIGGER ' + name + ' AFTER INSERT ON naccount_activity BEGIN SELECT 1; END')
            self.assertEqual(life.check_migrations(self.settings, names, complete=True), names)
            life.clear_preview_browser_sessions(self.settings)
            for table in ('naccount_step_up', 'naccount_logout', 'naccount_link_request'):
                self.assertFalse(query(self.settings, 'SELECT * FROM ' + table))
            self.assertEqual(query(self.settings, 'SELECT kind FROM naccount_activity'), [{'kind': 'login'}])

    def test_api_key_witness_and_isolation(self):
        path = self.directory / 'keys.sql'
        tables = ('naccount_api_key', 'naccount_api_key_event', 'naccount_api_key_code', 'naccount_api_key_proof')
        sql = ''.join(f'CREATE TABLE {t}(id TEXT); INSERT INTO {t} VALUES(1);' for t in tables)
        path.write_text(sql, encoding='utf-8')
        witness = life.snapshot_witness(path)
        self.assertEqual(set(witness), set(tables[:2]))
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.executescript(sql)
            def query(_settings, statement, params=None):
                return [dict(row) for row in db.execute(statement, params or [])]
            with patch.object(life, 'query', side_effect=query):
                life.prove_rows(self.settings, witness)
                life.clear_preview_browser_sessions(self.settings)
                for table in tables:
                    self.assertFalse(query(self.settings, 'SELECT * FROM ' + table))
                with self.assertRaisesRegex(StackError, 'changed or lost'):
                    life.prove_rows(self.settings, witness)

    def test_api_key_migration_requires_revocation_triggers(self):
        names = [life.API_KEY_MIGRATION]
        def query(_settings, statement, params=None):
            if 'd1_migrations' in statement:
                return [{'name': names[0]}]
            if 'sqlite_master' in statement:
                return [{'name': n} for n in params[1:] if n != 'naccount_key_unbound']
            self.assertIn('LIMIT 0', statement)
        with patch.object(life, 'query', side_effect=query), self.assertRaisesRegex(StackError, 'API key trigger'):
            life.check_migrations(self.settings, names, complete=True)

    def test_migration_manifest_requires_contiguous_unique_file_numbers(self):
        folder = self.directory / 'source/server/migrations/sqlite'
        folder.mkdir(parents=True)
        with self.assertRaises(StackError):
            life.release_migrations(self.directory)
        (folder / '0053_fixture.sql').touch()
        with self.assertRaises(StackError):
            life.release_migrations(self.directory)
        previous = [f'{n:04d}_fixture.sql' for n in range(1, 54)]
        for name in previous[:-1]:
            (folder / name).touch()
        with self.assertRaisesRegex(StackError, 'missing the browser session migration'):
            life.release_migrations(self.directory)
        (folder / '0054_naccount_browser_session.sql').touch()
        self.assertEqual(life.source_migrations(self.directory / 'source'), [*previous, life.BROWSER_SESSION_MIGRATION])
        with self.assertRaisesRegex(StackError, 'missing the account security migration'):
            life.release_migrations(self.directory)
        (folder / '0055_naccount_account_security.sql').touch()
        with self.assertRaisesRegex(StackError, 'missing the API key migration'):
            life.release_migrations(self.directory)
        extra = ['0056_fixture.sql', '0057_fixture.sql', life.API_KEY_MIGRATION]
        for name in extra:
            (folder / name).touch()
        self.assertEqual(life.release_migrations(self.directory),
                         [*previous, life.BROWSER_SESSION_MIGRATION, life.ACCOUNT_SECURITY_MIGRATION, *extra])
        (folder / '0002_duplicate.sql').touch()
        with self.assertRaises(StackError):
            life.release_migrations(self.directory)

    def test_migration_history_and_session_schema_are_read_from_sqlite(self):
        expected = ['0001_fixture.sql', '0054_naccount_browser_session.sql']
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE d1_migrations(id INTEGER PRIMARY KEY, name TEXT)')

        def query(_settings, sql, params=None):
            return [dict(row) for row in db.execute(sql, params or [])]

        with patch.object(life, 'query', side_effect=query):
            for names in ([], expected[::-1], expected[:1] * 2, [*expected, '0055_future.sql']):
                with self.subTest(names=names):
                    db.execute('DELETE FROM d1_migrations')
                    db.executemany('INSERT INTO d1_migrations(name) VALUES(?)', [(name,) for name in names])
                    with self.assertRaisesRegex(StackError, 'history diverges'):
                        life.check_migrations(self.settings, expected)
            db.execute('DELETE FROM d1_migrations')
            db.execute('INSERT INTO d1_migrations(name) VALUES(?)', expected[:1])
            self.assertEqual(life.check_migrations(self.settings, expected), expected[:1])
            with self.assertRaisesRegex(StackError, 'incomplete'):
                life.check_migrations(self.settings, expected, complete=True)
            db.execute('INSERT INTO d1_migrations(name) VALUES(?)', expected[1:])
            with self.assertRaisesRegex(sqlite3.OperationalError, 'no such table'):
                life.check_migrations(self.settings, expected, complete=True)
            db.execute('CREATE TABLE naccount_browser_session(id,userId,securityVersion,browser,platform,createdAt,expiresAt,revokedAt)')
            with self.assertRaisesRegex(StackError, 'missing required indexes'):
                life.check_migrations(self.settings, expected, complete=True)
            db.execute('CREATE INDEX idx_browser_session_owner ON naccount_browser_session(userId)')
            db.execute('CREATE INDEX idx_browser_session_expiry ON naccount_browser_session(expiresAt)')
            self.assertEqual(life.check_migrations(self.settings, expected, complete=True), expected)

    def test_export_polls_downloads_same_bytes_without_forwarding_credentials(self):
        payload=b'CREATE TABLE user(id INTEGER);INSERT INTO user VALUES(7);'
        calls=[]
        def download(request, timeout):
            calls.append(request);self.assertEqual(dict(request.header_items()), {});return io.BytesIO(payload)
        with patch.object(life.deploy, 'cloud_api', side_effect=[{'status':'active','at_bookmark':'opaque'}, {'status':'complete','result':{'signed_url':'https://export.r2.cloudflarestorage.com/file?signature=private'}}]) as api, \
                patch.object(life, 'urlopen', side_effect=download), patch.object(life.time, 'sleep'):
            result=life.export_snapshot(self.settings,self.directory)
        self.assertEqual(result['path'].read_bytes(),payload)
        self.assertEqual(len(result['witness']['user']['rows']),1)
        self.assertEqual(api.call_args_list[1].kwargs['payload']['current_bookmark'],'opaque')

    def test_workers_dev_config_preserves_required_flags_and_removes_unsafe_channels(self):
        path=self.directory/'config.json';write_json(path,self.settings)
        self.assertEqual(sba.deploy.config(path,'server')['server']['url'],self.settings['server']['url'])
        base={'main':'src/index.tsx','compatibility_flags':['nodejs_compat'],'send_email':[{}],'services':[{}],'queues':{},'triggers':{},'unsafe':{},'placement':{'mode':'smart'},'observability':{'enabled':True}}
        result=sba.deploy.runtime_config(base,{**self.settings,'_sbaPreview':True},'server')
        self.assertTrue(result['workers_dev']);self.assertEqual(result['routes'],[])
        self.assertEqual(result['compatibility_flags'],['global_fetch_strictly_public','nodejs_compat'])
        self.assertFalse(set(result)&{'send_email','services','queues','triggers','unsafe','placement','observability'})

    def test_actual_javascript_guard_blocks_egress_and_external_redirects(self):
        (self.directory/'naccount-preview-guard.mjs').write_text(life.preview_guard(self.settings,'server'),encoding='utf-8')
        (self.directory/'main.mjs').write_text("export default {fetch:async()=>new Response(null,{status:302,headers:{location:'https://production.example.invalid'}})};",encoding='utf-8')
        (self.directory/'entry.mjs').write_text(life.preview_entry('main.mjs',self.settings,'server'),encoding='utf-8')
        script="import assert from 'node:assert/strict';import app from './entry.mjs';assert.throws(()=>fetch('https://outside.example.invalid'),/EGRESS_BLOCKED/);const response=await app.fetch(new Request('https://test.example.invalid'),{},{});assert.equal(response.status,409);"
        (self.directory/'check.mjs').write_text(script,encoding='utf-8')
        run(['node','check.mjs'],self.directory)

    def test_cleanup_validates_all_ownership_before_delete_and_never_replays(self):
        calls=[];deleted=set()
        def api(settings,path,method='GET',payload=None):
            calls.append((method,path))
            if method=='DELETE':deleted.add(path);return None
            if path=='/workers/domains':return []
            if path.removesuffix('/settings') in deleted:raise StackError('missing') from HTTPError('https://api.cloudflare.com',404,'',{},None)
            if path.startswith('/d1/database/'):return {'name':self.settings['database']['name']}
            if path.startswith('/storage/kv/'):return {'title':self.environment+'-session'}
            if path.endswith('-auth/settings'):return {'bindings':[{'name':'DB','id':self.settings['database']['id']},{'name':'KV','namespace_id':self.settings['kvId']}]}
            return {'bindings':[]}
        with patch.object(life.deploy,'cloud_api',side_effect=api):
            result=life.destroy_preview(self.request,lambda *_:None)
        self.assertEqual(len(deleted),4)
        self.assertTrue(all(row['status'] in ('removed','absent') for row in result['resources']))
        self.assertEqual(len([c for c in calls if c[0]=='DELETE']),4)
        with patch.object(life.deploy,'cloud_api',return_value={'name':'somebody-elses-db'}) as bad:
            with self.assertRaises(StackError):life.destroy_preview(self.request,lambda *_:None)
            self.assertTrue(all(c.kwargs.get('method','GET')=='GET' for c in bad.call_args_list))

    def test_partial_cleanup_failure_is_unknown_in_result_not_success(self):
        path,result=self.directory/'request.json',self.directory/'result.json';write_json(path,self.request)
        def failure(_request,_stage):raise StackError('private-error')
        with patch.object(sys,'argv',['springbok.py','--request',str(path),'--result',str(result)]), \
                patch.dict(os.environ,{'SBA_EXECUTE':'1','CLOUDFLARE_API_TOKEN':'fixture'}), \
                patch.object(sba,'validated_request',return_value=self.request), patch.object(life,'destroy_preview',side_effect=lambda r,stage:(stage('cleanup',True),failure(r,stage))):
            self.assertEqual(sba.main(),1)
        value=json.loads(result.read_text());self.assertEqual(value['status'],'unknown');self.assertEqual(value['errorCode'],'NACCOUNT_CLEANUP_FAILED');self.assertNotIn('private-error',result.read_text())

    def test_preview_real_sqlite_copy_migration_isolation_before_publish_and_source_unchanged(self):
        source=copy.deepcopy(self.settings);source['database']={'name':'source-db','id':'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'};source['kvId']='8'*32
        source['server'].update(name='source-auth',url='https://source-auth.example.com');source['admin'].update(name='source-admin',url='https://source-admin.example.com')
        request=copy.deepcopy(self.request);request['action']='preview';request['previous']={'sourceSha':'b'*40,'applicationVersion':'2.0.0'}
        request['context']={'resources':request['context']['resources'],'urls':[self.settings['server']['url'],self.settings['admin']['url']],
            'source':{'instanceId':'dc-'+'4'*32,'taskId':'dc-'+'4'*32,'sourceSha':'b'*40,'applicationVersion':'2.0.0','environment':'source','configuration':source,'resultDigest':'b'*64,
            'resources':[{'key':k,'kind':t,'accountId':a,'remoteId':i,'name':k} for k,t,a,i in sorted(life.inventory(source))]}}
        source_db=sqlite3.connect(':memory:');target_db=sqlite3.connect(':memory:')
        for db in (source_db,target_db):db.row_factory=sqlite3.Row
        source_db.executescript("""CREATE TABLE d1_migrations(id INTEGER PRIMARY KEY,name TEXT);
        INSERT INTO d1_migrations VALUES(1,'0001_fixture.sql');
        CREATE TABLE user(id INTEGER PRIMARY KEY,email TEXT);INSERT INTO user VALUES(1,'retained@example.invalid');
        CREATE TABLE app(id INTEGER PRIMARY KEY,name TEXT,type TEXT,isActive INTEGER,deletedAt TEXT,clientId TEXT,secret TEXT,redirectUris TEXT);
        INSERT INTO app VALUES(1,'Admin Panel (SPA)','spa',1,NULL,'spa-id','','https://source-admin.example.com/en/dashboard');
        INSERT INTO app VALUES(2,'Admin Panel (S2S)','s2s',1,NULL,'s2s-id','source-secret','');
        INSERT INTO app VALUES(3,'External','spa',1,NULL,'external-id','','https://production.example.invalid');
        CREATE TABLE saml_idp(id INTEGER PRIMARY KEY,isActive INTEGER);INSERT INTO saml_idp VALUES(1,1);""")
        original='\n'.join(source_db.iterdump());path=self.directory/'original.sql';path.write_text(original,encoding='utf-8')
        snapshot={'path':path,'id':'f'*64,'createdAt':1,'witness':life.snapshot_witness(path)};published=[]
        def api(settings,suffix,method='GET',payload=None):
            if suffix.endswith('/settings'):raise StackError('missing') from HTTPError('https://api.cloudflare.com',404,'',{},None)
            if suffix=='/workers/domains':return []
            if '/keys?' in suffix:return []
            db=source_db if settings['database']['id']==source['database']['id'] else target_db
            return [{'success':True,'results':[dict(row) for row in db.execute(payload['sql'],payload['params'])]}]
        def wrangler(_source,_role,args,*_args,**_kwargs):
            if args[1]=='execute':target_db.executescript(path.read_text())
            elif args[1]=='migrations':
                target_db.executescript("""INSERT INTO d1_migrations VALUES(2,'0002_fixture.sql');
                ALTER TABLE user ADD COLUMN migrated INTEGER DEFAULT 1;
                INSERT INTO app VALUES(4,'NAccount User Portal (SPA)','spa',1,NULL,'naccount-user-portal','','');
                CREATE TABLE scope(id INTEGER PRIMARY KEY,name TEXT,type TEXT,deletedAt TEXT);
                INSERT INTO scope VALUES(1,'openid','spa',NULL),(2,'profile','spa',NULL),(3,'offline_access','spa',NULL);
                CREATE TABLE app_scope(appId INTEGER,scopeId INTEGER,deletedAt TEXT);
                INSERT INTO app_scope VALUES(4,1,NULL),(4,2,NULL),(4,3,NULL);""")
            else:raise AssertionError(args)
        def publish(_release,**_):
            self.assertEqual(target_db.execute('SELECT isActive FROM app WHERE id=3').fetchone()[0],0)
            self.assertNotEqual(target_db.execute('SELECT secret FROM app WHERE id=2').fetchone()[0],'source-secret')
            published.append(str(_release))
        try:
            with patch.object(sba,'clean'),patch.object(sba,'git',return_value='a'*40),patch.object(sba,'Stack'), \
                    patch.dict(os.environ,{'SBA_EXECUTE':'1','CLOUDFLARE_API_TOKEN':'test-only'}), \
                    patch.object(sba.deploy,'build',side_effect=[self.directory/'server',self.directory/'admin']), \
                    patch.object(sba.deploy,'cloud_api',side_effect=api),patch.object(sba.deploy,'wrangler',side_effect=wrangler), \
                    patch.object(sba.deploy,'bootstrap_keys',return_value={'state':'initialized'}),patch.object(sba.deploy,'publish',side_effect=publish), \
                    patch.object(life,'export_snapshot',return_value=snapshot),patch.object(life,'isolation_checks'), \
                    patch.object(life,'release_migrations',return_value=['0001_fixture.sql','0002_fixture.sql']), \
                    patch.object(sba,'readiness',return_value=[]):
                status,checks,result=sba.execute(request)
            self.assertEqual(status,'deployed-unverified');self.assertEqual(len(published),2)
            self.assertEqual('\n'.join(source_db.iterdump()),original)
            self.assertEqual(target_db.execute('SELECT email FROM user').fetchone()[0],'retained@example.invalid')
            self.assertEqual({c['id'] for c in checks},{'snapshot-copied','migration-verified','source-unchanged','side-effects-isolated'})
            self.assertEqual(result['snapshot']['id'],'f'*64)
            self.assertEqual(target_db.execute('SELECT redirectUris,isActive FROM app WHERE id=4').fetchone()[:], (self.settings['server']['url']+'/account',1))
        finally:source_db.close();target_db.close()

    def test_preview_settings_remove_external_login_and_embedded_origins(self):
        settings=copy.deepcopy(self.settings);settings['vars'].update(DISCORD_AUTH_CLIENT_ID='live',OIDC_AUTH_PROVIDERS=['live'],EMBEDDED_AUTH_ORIGINS=['https://production.example.invalid'])
        isolated=life.isolated_settings(settings)
        self.assertEqual(isolated['vars']['DISCORD_AUTH_CLIENT_ID'],'')
        self.assertEqual(isolated['vars']['OIDC_AUTH_PROVIDERS'],[])
        self.assertEqual(isolated['vars']['EMBEDDED_AUTH_ORIGINS'],[])
        self.assertEqual(settings['vars']['DISCORD_AUTH_CLIENT_ID'],'live')
        settings['server']['secretNames']=['GITHUB_AUTH_CLIENT_SECRET']
        self.assertEqual(life.isolated_settings(settings)['server']['secretNames'],[])

    def test_live_isolation_probe_rejects_wrong_origin_allowlist(self):
        bad={'kind':'naccount-preview-v3','egressBlocked':True,'allowedOrigins':['https://production.example.invalid']}
        with patch.object(life,'urlopen',return_value=io.BytesIO(json.dumps(bad).encode())):
            with self.assertRaises(StackError):life.isolation_checks(self.settings)

    def test_existing_worker_or_domain_blocks_new_deployment_without_writes(self):
        with patch.object(life.deploy,'cloud_api',return_value={'bindings':[]}) as api:
            with self.assertRaisesRegex(StackError,'Worker already exists'):life.require_unused_workers(self.settings)
            self.assertEqual(api.call_count,1)
        with patch.object(life,'maybe_get',return_value=None), patch.object(life.deploy,'cloud_api',return_value=[{'hostname':urlparse(self.settings['admin']['url']).hostname}]) as api:
            with self.assertRaisesRegex(StackError,'domain already exists'):life.require_unused_workers(self.settings)
            self.assertTrue(all(call.kwargs.get('method','GET')=='GET' for call in api.call_args_list))

    def test_d1_absent_requires_7404_when_http_404_has_body(self):
        d1_path = '/d1/database/' + self.settings['database']['id']
        valid_404 = HTTPError('https://api.cloudflare.com', 404, 'Not Found', {},
                              io.BytesIO(json.dumps({'success': False, 'result': None, 'errors': [{'code': 7404}]}).encode()))
        html_404 = HTTPError('https://api.cloudflare.com', 404, 'Not Found', {}, io.BytesIO(b'<html>404</html>'))
        wrong_code_404 = HTTPError('https://api.cloudflare.com', 404, 'Not Found', {},
                                   io.BytesIO(json.dumps({'success': False, 'result': None, 'errors': [{'code': 10000}]}).encode()))
        with patch.dict(os.environ, {'CLOUDFLARE_API_TOKEN': 'fixture'}):
            with patch.object(life.deploy, 'urlopen', side_effect=valid_404):
                self.assertIsNone(life.maybe_get(self.settings, d1_path))
            for bad in (html_404, wrong_code_404):
                with patch.object(life.deploy, 'urlopen', side_effect=bad):
                    with self.assertRaises(life.deploy.CloudApiError):
                        life.maybe_get(self.settings, d1_path)

    def test_preview_source_inventory_allows_readonly_email_routing_only_on_source(self):
        source = copy.deepcopy(self.settings)
        source['database'] = {'name': 'source-db', 'id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'}
        source['kvId'] = '8' * 32
        source['server'].update(name='source-auth', url='https://source-auth.example.com', accountUrl='https://account.example.com')
        source['admin'].update(name='source-admin', url='https://source-admin.example.com')
        email_row = {'key': 'target-email', 'kind': 'email-routing', 'accountId': source['accountId'],
                     'remoteId': 'email-routing:' + 'c' * 32, 'name': 'source-email'}
        request = copy.deepcopy(self.request)
        request['action'] = 'preview'
        request['previous'] = {'sourceSha': 'b' * 40, 'applicationVersion': '2.0.0'}
        request['context'] = {
            'resources': request['context']['resources'],
            'urls': [self.settings['server']['url'], self.settings['admin']['url']],
            'source': {
                'instanceId': 'dc-' + '4' * 32, 'taskId': 'dc-' + '4' * 32,
                'sourceSha': 'b' * 40, 'applicationVersion': '2.0.0', 'environment': 'source',
                'configuration': source, 'resultDigest': 'b' * 64,
                'resources': [{'key': k, 'kind': t, 'accountId': a, 'remoteId': i, 'name': k}
                              for k, t, a, i in sorted(life.inventory(source))] + [email_row],
            },
        }
        life.validate_context(request)
        bad_brand = copy.deepcopy(request)
        bad_brand['configuration']['server']['accountUrl'] = source['server']['accountUrl']
        with self.assertRaises(StackError):
            life.validate_context(bad_brand)
        missing_source = copy.deepcopy(request)
        missing_source['context']['source']['resources'] = [r for r in request['context']['source']['resources'] if r['key'] != 'target-4']
        with self.assertRaises(StackError):
            life.validate_context(missing_source)
        bad_preview = copy.deepcopy(request)
        bad_preview['context']['resources'] = bad_preview['context']['resources'] + [
            {**email_row, 'accountId': self.settings['accountId']}]
        with self.assertRaises(StackError):
            life.validate_context(bad_preview)
        bad_cleanup = copy.deepcopy(self.request)
        bad_cleanup['context']['resources'] = bad_cleanup['context']['resources'] + [
            {**email_row, 'accountId': self.settings['accountId']}]
        with self.assertRaises(StackError):
            life.validate_context(bad_cleanup)
