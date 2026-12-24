"""Offline contract, artifact, drift, and checkpoint boundary tests."""
from contextlib import ExitStack
from copy import deepcopy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auth_artifact as artifact
import checkpoints
import preflight
import promotion
import springbok
from stack import ROOT, StackError, read_json, scratch, sha, write_json


def sample():
    assets = {'client.css': b'body{}', 'client.js': b'void 0', 'chunks/sub.js': b'void 1'}
    script = b'export default {};\r\n' + artifact.MARK + artifact.canonical(sorted(assets)) + b'\n'
    return script, assets


def plan(payload):
    return {'buildKey': 'a' * 64, 'runId': 11, 'skip': [], 'observationDigest': None,
            'artifacts': [{'id': 'auth-worker', 'size': len(payload), 'sha256': sha(payload)}]}


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.body = artifact.pack(*sample())
        self.plan = plan(self.body)
        self.item = self.plan['artifacts'][0]
        self.settings = preflight.fixture()
        self.temp = scratch('naccount-pipeline-test-')
        self.st = ExitStack()
        self.addCleanup(self.st.close)
        self.st.enter_context(patch.dict(os.environ, {'SBA_BUILD_DIR': str(self.temp),
                                                   'SBA_CHECKPOINT_DIR': str(self.temp)}))

    def test_manifest_and_plan_are_pinned(self):
        preflight.verify_pipeline(ROOT)
        artifact.validate_plan(self.plan, 'deploy')
        for extra in ({'skip': ['auth-worker']}, {'skip': ['admin'], 'observationDigest': 'a' * 64},
                      {'runId': True}, {'runId': 2**53}, {'buildKey': 'A' * 64}, {'artifacts': []},
                      {'artifacts': [dict(self.item, size=True)]}, {'artifacts': [dict(self.item, size=artifact.LIMIT+1)]},
                      {'artifacts': [dict(self.item, path='../other')]}, {'extra': 1}):
            with self.subTest(extra=extra), self.assertRaises(StackError):
                artifact.validate_plan(self.plan | extra, 'update')
        self.plan.update(skip=['auth-worker'], observationDigest='a' * 64)
        artifact.validate_plan(self.plan, 'update')
        with self.assertRaises(StackError):
            artifact.validate_plan(self.plan, 'deploy')
        with self.assertRaises(StackError):
            springbok.validated_request({'action': 'update'}, ROOT)

    def test_round_trip_and_fail_closed_files(self):
        file = self.temp / 'module-auth-worker'
        file.write_bytes(self.body)
        self.assertEqual(artifact.read_module(self.item), sample())
        server = self.temp / 'server'
        server.mkdir()
        write_json(server / 'wrangler.json', {'assets': {'directory': './dist/static'}})
        artifact.install(server, sample())
        self.assertTrue(read_json(server / 'wrangler.json')['no_bundle'])
        self.assertEqual((server / artifact.MAIN).read_bytes(), sample()[0])
        self.assertEqual((server / 'dist/static/chunks/sub.js').read_bytes(), b'void 1')
        for raw in (self.body[:-1], self.body + b' ', b'!' + self.body[1:]):
            file.write_bytes(raw)
            with self.assertRaises(StackError):
                artifact.read_module(self.item)
        file.write_bytes(self.body)
        os.link(file, self.temp / 'other')
        with self.assertRaises(StackError):
            artifact.read_module(self.item)

    def test_reject_noncanonical_or_escaping_artifacts(self):
        for name in ('../client.js', 'assets/NUL.js', 'chunks/foo.js:bar', 'config.json', 'assets/x/secret.js',
                     'chunks/Sub.js', 'chunks/other\\file.js'):
            assets = sample()[1] | {name: b'x'}
            script = b'js' + artifact.MARK + artifact.canonical(sorted(assets)) + b'\n'
            with self.subTest(name=name), self.assertRaises(StackError):
                artifact.pack(script, assets)
        for raw in (self.body + b' ', b'{"private":"AA==",' + self.body[1:]):
            with self.assertRaises(StackError):
                artifact.unpack(raw, plan(raw)['artifacts'][0])

    def test_live_exact_bytes_no_redirect_or_private_headers_to_public_assets(self):
        script, assets = sample()
        envelope = b'--abc\r\nContent-Disposition: form-data; name="naccount-auth.mjs"\r\n\r\n' + script + b'\r\n--abc--\r\n'
        for raw in (envelope + b'junk', envelope.replace(b'naccount-auth', b'other'), envelope + envelope):
            with self.assertRaises(StackError):
                artifact.single_script(raw)
        def fetch(url, maximum, *, private=False):
            if private:
                self.assertTrue(url.startswith('https://api.cloudflare.com/client/v4/accounts/'))
                return envelope
            self.assertTrue(url.startswith('https://auth.example.test/'))
            return assets[url.split('/', 3)[3]]
        with patch.object(artifact, 'bounded', side_effect=fetch):
            self.assertEqual(artifact.live_module(self.settings, self.item), sample())
            assets['client.js'] = b'changed'
            with self.assertRaises(StackError):
                artifact.live_module(self.settings, self.item)

    def test_skipped_input_never_reads_runner_or_rebuilds_and_drift_stops(self):
        self.plan.update(skip=['auth-worker'], observationDigest='a' * 64)
        job = promotion.Promotion({'action': 'update', 'executionPlan': self.plan}, self.settings)
        with patch.object(artifact, 'read_module') as read, patch.object(artifact, 'live_module', return_value=sample()), \
                patch.object(promotion.deploy, 'build') as build, patch.object(promotion, 'stage_module', return_value=self.temp), \
                patch.object(promotion, 'verify_bindings', return_value='version'), \
                patch.object(checkpoints, 'version', side_effect=['version', 'admin', 'drift']):
            self.assertEqual(job.prepare(ROOT), self.temp)
            with self.assertRaises(StackError):
                with job.writing('data-prepare', 'data'):
                    self.fail('drift cannot enter writer')
            read.assert_not_called(); build.assert_not_called()
        with patch.object(promotion, 'verify_bindings', return_value='version'), \
                patch.object(artifact, 'live_module', return_value=sample()), patch.object(checkpoints, 'version', return_value='drift'):
            with self.assertRaises(StackError):
                job.verify_auth(self.temp)

    def test_missing_bad_or_stale_ack_stops_before_write(self):
        mailbox = checkpoints.Mailbox()
        with patch.object(checkpoints.time, 'monotonic', side_effect=[0, 61]), self.assertRaises(StackError):
            mailbox.send('auth-publish', 'started', checkpoints.resources(self.settings, 'server', 'absent'))
        self.assertEqual(read_json(self.temp / 'checkpoint-1.json')['effects'], 'POSSIBLE')
        with self.assertRaises(StackError):
            checkpoints.Mailbox()
        (self.temp / 'checkpoint-2.ack').touch()
        with self.assertRaises(StackError):
            mailbox.send('auth-publish', 'succeeded', [])
        self.assertFalse((self.temp / 'checkpoint-2.json').exists())

    def test_writes_require_both_acknowledgements_and_do_not_replay(self):
        for stop, expected in [(1, []), (2, ['write']), (None, ['write'])]:
            folder = self.temp / str(stop)
            folder.mkdir()
            os.environ['SBA_CHECKPOINT_DIR'] = str(folder)
            job = promotion.Promotion({'action': 'deploy', 'executionPlan': self.plan}, self.settings)
            events = []
            def ack(path, event):
                write_json(path, event)
                path.with_suffix('.ack').write_bytes(b'bad' if stop == event['sequence'] else b'')
            def run():
                with job.writing('auth-publish', 'server'):
                    events.append('write')
            with patch.object(checkpoints, 'atomic_json', side_effect=ack), \
                    patch.object(checkpoints, 'version', side_effect=['absent', 'new']):
                if stop:
                    with self.assertRaises(StackError):
                        run()
                else:
                    run()
                    self.assertEqual(read_json(folder / 'checkpoint-2.json')['effects'], 'COMMITTED')
            self.assertEqual(events, expected)

    def test_worker_absence_must_be_explicit(self):
        for status, code in [(404, 10007), (404, None), (403, 10007)]:
            error = promotion.deploy.CloudApiError('fixture', provider_status=status, provider_code=code)
            with patch.object(promotion.deploy, 'cloud_api', side_effect=error):
                if (status, code) == (404, 10007):
                    self.assertEqual(checkpoints.version(self.settings, 'admin', creating=True), 'absent')
                else:
                    with self.assertRaises(StackError):
                        checkpoints.version(self.settings, 'admin', creating=True)
