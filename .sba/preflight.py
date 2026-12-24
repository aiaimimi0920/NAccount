"""Secret-free immutable SpringBok preflight for the pinned NAccount source."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

import auth_artifact as artifact
import cloudflare as deploy
import promotion
from stack import ROOT, Stack, StackError, clean, git, read_json, run, sha


def fixture():
    return {'accountId': '1' * 32, 'kvId': '2' * 32,
            'database': {'id': '11111111-2222-3333-4444-555555555555', 'name': 'na-db'},
            'server': {'name': 'na-auth', 'url': 'https://auth.example.test',
                       'accountUrl': 'https://account.example.test', 'secretNames': []},
            'admin': {'name': 'na-admin', 'url': 'https://admin.example.test',
                      'spaClientId': 'na-spa', 's2sClientId': 'na-s2s'},
            'vars': {'SUPPORTED_LOCALES': ['en', 'zh']}}


def pipeline(root):
    def files(*names):
        return sha(artifact.canonical({n: sha((root / n).read_bytes().replace(b'\r\n', b'\n')) for n in names}))
    # The verified generation pins the entire source tree, including both npm lockfiles.
    return {'lockDigest': read_json(root / 'customizations/current.json')['generation'],
            'toolchainDigest': files('.github/workflows/sba-preflight.yml', 'scripts/stack.py', '.sba/cloudflare.py'),
            'argumentsDigest': sha(artifact.canonical([fixture(), files('.sba/preflight.py', '.sba/promotion.py')])),
            'architecture': 'win32-x64',
            'modules': [{'id': artifact.MODULE, 'kind': 'runtime', 'version': '1', 'dependsOn': [],
                         'compatibility': files('.sba/account_entry.mjs', '.sba/auth_artifact.py')}]}


def verify_pipeline(root):
    if pipeline(root) != read_json(root / '.sba/manifest.json').get('pipeline'):
        raise StackError('Stale pipeline contract; review preflight.py --describe')


def build_candidate(root):
    settings = fixture()
    release = deploy.build(root, settings, 'all')
    payload = artifact.from_release(release)
    item = {'id': artifact.MODULE, 'size': len(payload), 'sha256': sha(payload)}
    staged = promotion.stage_module(root, settings, artifact.unpack(payload, item))
    deploy.app_command(staged / 'source', 'server',
                       ['node', str(root / '.sba/tests/public_bundle_smoke.mjs'), str(staged)], settings)
    print(json.dumps(item))
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--describe', action='store_true')
    parser.add_argument('--source-sha')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.describe:
        print(json.dumps(pipeline(ROOT), indent=2))
        return
    if (not args.output or not re.fullmatch('[0-9a-f]{40}', args.source_sha or '') or
            git(ROOT, 'rev-parse', 'HEAD') != args.source_sha or
            any(os.environ.get(key) for key in ('CLOUDFLARE_API_TOKEN', 'ADMIN_BOOTSTRAP_PASSWORD', 'SERVER_CLIENT_SECRET'))):
        raise StackError('Expected exact secret-free checkout and explicit output')
    if (sys.platform != 'win32' or sys.version_info[:3] != (3, 12, 10) or
            run(['node', '-p', 'process.version+":"+process.arch'], ROOT).stdout.strip() != b'v22.22.2:x64'):
        raise StackError('Unexpected preflight toolchain')
    clean(ROOT)
    verify_pipeline(ROOT)
    Stack(ROOT).initialize()
    payload = build_candidate(ROOT)
    clean(ROOT)
    with args.output.open('xb') as out:
        out.write(payload)


if __name__ == '__main__':
    main()
