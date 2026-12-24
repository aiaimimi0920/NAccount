"""Synchronous SpringBok mailbox: a missing acknowledgement always stops the writer."""
import os
from pathlib import Path
import re
import time

import auth_artifact as artifact
import cloudflare as deploy
import lifecycle
from stack import StackError, atomic_json, sha


def version(settings, role, *, creating=False):
    path = '/workers/scripts/' + settings[role]['name']
    if creating:
        try:
            deploy.cloud_api(settings, path + '/settings')
        except deploy.CloudApiError as error:
            if (error.provider_status, error.provider_code) == (404, 10007):
                return 'absent'
            raise
        raise StackError('Target Worker already exists')
    current = deploy.cloud_api(settings, path + '/deployments')['deployments'][0]
    versions = current['versions']
    artifact.require(len(versions) == 1 and versions[0]['percentage'] == 100)
    value = versions[0]['version_id']
    artifact.require(isinstance(value, str) and re.fullmatch(r'[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}', value))
    return value


def resources(settings, role, current=None):
    if role == 'data':
        history = []
        if lifecycle.query(settings, "SELECT name FROM sqlite_master WHERE type='table' AND name='d1_migrations'"):
            history = lifecycle.query(settings, 'SELECT name FROM d1_migrations ORDER BY id LIMIT 1001')
            artifact.require(len(history) <= 1000)
        values = {'resource-database': [settings['database']['id'], history],
                  'resource-session': [settings['kvId'], sorted(deploy.existing_keys(settings))]}
    else:
        key = {'server': 'target-0', 'admin': 'target-2'}[role]
        values = {key: [settings[role]['name'], current]}
    return [{'key': k, 'versionDigest': sha(artifact.canonical(v))} for k, v in values.items()]


class Mailbox:
    def __init__(self):
        self.path = Path(os.environ.get('SBA_CHECKPOINT_DIR', ''))
        artifact.require(self.path.is_absolute() and not str(self.path).startswith('\\\\')
                         and artifact.regular(self.path, True) and self.path.resolve(strict=True) == self.path
                         and not any(self.path.iterdir()))
        self.sequence = 0

    def send(self, stage, status, witnesses):
        self.sequence += 1
        event = {'sequence': self.sequence, 'id': stage, 'status': status, 'resources': witnesses,
                 'effects': 'COMMITTED' if status == 'succeeded' else 'POSSIBLE'}
        file = self.path / f'checkpoint-{self.sequence}.json'
        ack = file.with_suffix('.ack')
        if os.path.lexists(file) or os.path.lexists(ack):
            raise StackError('Stale checkpoint mailbox')
        atomic_json(file, event)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if os.path.lexists(ack):
                if not artifact.regular(ack) or ack.stat().st_size:
                    raise StackError('Invalid checkpoint acknowledgement')
                return
            time.sleep(0.1)
        raise StackError('Checkpoint unconfirmed; stop without replay')
