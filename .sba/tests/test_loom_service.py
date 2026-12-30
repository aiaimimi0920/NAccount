import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import loom_service as service
from stack import StackError


class LoomServiceTests(unittest.TestCase):
    def setUp(self):
        self.settings = {'server': {'name': 'naccount-auth', 'url': 'https://auth.aiaimimi.com',
                                    'accountUrl': 'https://account.aiaimimi.com'}, 'database': {'name': 'naccount-db'}}
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''CREATE TABLE app(id INTEGER PRIMARY KEY,name,type,clientId UNIQUE,secret,redirectUris,isActive DEFAULT 1,deletedAt);
            CREATE TABLE scope(id INTEGER PRIMARY KEY,name,type,deletedAt);
            CREATE TABLE app_scope(appId,scopeId,deletedAt,UNIQUE(appId,scopeId));
            INSERT INTO scope(name,type) VALUES ('loom.bind','spa'),('loom.enroll.consume','s2s'),('loom.binding.status','s2s');''')
        self.db.execute("INSERT INTO app(type,clientId,redirectUris) VALUES('spa',?,?)", (service.LOOM, service.CALLBACK))

    def run_config(self):
        service.configure(self.settings, lambda _, sql, args: self.db.execute(sql, args).fetchall())

    def test_permissions_once(self):
        self.run_config()
        self.assertEqual(self.db.execute('SELECT count(*) FROM app_scope').fetchone()[0], 3)
        changes = self.db.total_changes
        self.run_config()
        self.assertEqual(changes, self.db.total_changes)
        self.db.execute('UPDATE app_scope SET deletedAt=1 WHERE scopeId=2')
        with self.assertRaises(StackError):
            self.run_config()

    def test_preview_and_collision(self):
        self.settings['server']['url'] = 'https://preview.example.org'
        variables = {}
        service.bindings(self.settings, variables)
        self.run_config()
        self.assertFalse(variables)
        self.settings['server']['url'] = 'https://auth.aiaimimi.com'
        self.db.execute("INSERT INTO app(type,clientId) VALUES('spa',?)", (service.CLIENT,))
        with self.assertRaises(StackError):
            self.run_config()
        self.assertFalse(self.db.execute('SELECT 1 FROM app_scope').fetchall())
        with self.assertRaises(StackError):
            service.bindings(self.settings, {'NACCOUNT_ORCH_ORIGIN': 'https://other.example.org'})
