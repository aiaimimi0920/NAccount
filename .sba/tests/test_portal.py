"""SQLite portal configuration contracts; no ignored checkout or cloud requests required."""
import copy
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import portal
import lifecycle
from stack import ROOT, StackError, scratch


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript("""CREATE TABLE app(id INTEGER PRIMARY KEY,name TEXT,type TEXT,clientId TEXT,redirectUris TEXT DEFAULT '',isActive INTEGER DEFAULT 1,deletedAt TEXT);
        INSERT INTO app(name,type,clientId) VALUES('Admin Panel (SPA)','spa','admin-spa'),('Admin Panel (S2S)','s2s','admin-s2s'),('NAccount User Portal (SPA)','spa','naccount-user-portal');
        CREATE TABLE scope(id INTEGER PRIMARY KEY,name TEXT,type TEXT,deletedAt TEXT);
        INSERT INTO scope(name,type) VALUES('openid','spa'),('profile','spa'),('offline_access','spa');
        CREATE TABLE app_scope(appId INTEGER,scopeId INTEGER,deletedAt TEXT);
        INSERT INTO app_scope(appId,scopeId) VALUES(3,1),(3,2),(3,3);""")
        self.settings = {'server': {'url': 'https://auth.example.test'}}
        self.writes = []

    def query(self, settings, sql, params):
        if sql.startswith('UPDATE'): self.writes.append(sql)
        return [dict(row) for row in self.db.execute(sql, params)]

    def test_portal_is_independent_and_configuration_is_idempotent(self):
        admins = [tuple(row) for row in self.db.execute("SELECT * FROM app WHERE name LIKE 'Admin Panel%'")]
        portal.configure(self.settings, self.query)
        self.assertEqual(len(self.writes), 1)
        portal.configure(self.settings, self.query)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(admins, [tuple(row) for row in self.db.execute("SELECT * FROM app WHERE name LIKE 'Admin Panel%'")])
        self.assertEqual(self.db.execute('SELECT redirectUris FROM app WHERE clientId=?', [portal.CLIENT_ID]).fetchone()[0], 'https://auth.example.test/account')

    def test_disabled_client_is_not_silently_reactivated_except_isolated_preview(self):
        self.db.execute('UPDATE app SET isActive=0 WHERE clientId=?', [portal.CLIENT_ID])
        with self.assertRaisesRegex(StackError, 'disabled'): portal.configure(self.settings, self.query)
        portal.configure(self.settings, self.query, preview=True)
        self.assertEqual(self.db.execute('SELECT isActive FROM app WHERE clientId=?', [portal.CLIENT_ID]).fetchone()[0], 1)

    def test_wrong_identity_or_duplicate_name_refuses_without_updates(self):
        self.db.execute('INSERT INTO app(name,type) VALUES(?,?)', [portal.CLIENT_NAME, 'spa'])
        with self.assertRaisesRegex(StackError, 'Unique'): portal.configure(self.settings, self.query)
        self.assertEqual(self.writes, [])

    def test_missing_or_privileged_grants_are_rejected(self):
        self.db.execute('DELETE FROM app_scope WHERE appId=(SELECT id FROM app WHERE clientId=?)', [portal.CLIENT_ID])
        with self.assertRaisesRegex(StackError, 'three ordinary-user scopes'): portal.configure(self.settings, self.query)
        self.assertEqual(self.writes, [])

    def test_uncertain_callback_write_is_not_replayed(self):
        def no_write(settings, sql, params):
            if sql.startswith('UPDATE'): self.writes.append(sql); return []
            return self.query(settings, sql, params)
        with self.assertRaisesRegex(StackError, 'uncertain'): portal.configure(self.settings, no_write)
        self.assertEqual(len(self.writes), 1)

    def test_repair_only_replaces_its_expected_original_redirect_once(self):
        old = 'https://old.example.test/account'
        with self.assertRaisesRegex(StackError, 'Original portal callback'):
            portal.configure(self.settings, self.query, previous_redirect=old)
        self.assertEqual(self.writes, [])
        self.db.execute('UPDATE app SET redirectUris=? WHERE clientId=?', [old, portal.CLIENT_ID])
        portal.configure(self.settings, self.query, previous_redirect=old)
        with self.assertRaisesRegex(StackError, 'Original portal callback'):
            portal.configure(self.settings, self.query, previous_redirect=old)
        self.assertEqual(len(self.writes), 1)

    def test_read_only_repair_never_rewrites_missing_or_additional_callbacks(self):
        for value in ['', 'https://auth.example.test/account,https://other.example.test/callback']:
            self.db.execute('UPDATE app SET redirectUris=? WHERE clientId=?', [value, portal.CLIENT_ID])
            with self.assertRaisesRegex(StackError, 'exact portal callback'):
                portal.configure(self.settings, self.query, read_only=True)
            self.assertEqual(self.writes, [])
        self.db.execute('UPDATE app SET redirectUris=? WHERE clientId=?', ['https://auth.example.test/account', portal.CLIENT_ID])
        portal.configure(self.settings, self.query, read_only=True)
        self.assertEqual(self.writes, [])

    def test_cutover_witness_permits_only_exact_portal_callback_not_data_loss(self):
        source = scratch('naccount-portal-witness-') / 'before.sql'
        source.write_text('\n'.join(self.db.iterdump()), encoding='utf-8')
        before = lifecycle.snapshot_witness(source)
        expected = portal.expected_rows_after_cutover(self.settings, before, self.query)
        self.assertNotEqual(before['app']['rows'], expected['app']['rows'])
        portal.configure(self.settings, self.query)
        with patch_query(self.db):
            lifecycle.prove_rows(self.settings, expected)
            self.db.execute("UPDATE app SET name='changed' WHERE clientId='admin-spa'")
            with self.assertRaisesRegex(StackError, 'changed or lost'):
                lifecycle.prove_rows(self.settings, expected)
        with self.assertRaisesRegex(StackError, 'changed since original'):
            portal.expected_rows_after_cutover(self.settings, before, self.query)


def patch_query(db):
    from unittest.mock import patch
    return patch.object(lifecycle, 'query', side_effect=lambda _s, sql, params=None:
                        [dict(row) for row in db.execute(sql, params or [])])
