"""Canonical ES module and its public Vite assets, never secrets, configuration or data."""
import base64
import json
import os
from pathlib import Path
import re
import stat
from urllib.request import Request, build_opener

import cloudflare as deploy
import repair
from stack import StackError, read_json, sha, write_json

MODULE = 'auth-worker'
MAIN = 'naccount-auth.mjs'
MARK = b'\n// naccount-assets-v1:'
LIMIT = 32 * 1024 * 1024
SCRIPT_LIMIT = 8 * 1024 * 1024
ASSET_LIMIT = 4 * 1024 * 1024


def require(ok):
    if not ok:
        raise StackError('Unverified NAccount auth module')


def digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)


def validate_plan(plan, action):
    require(isinstance(plan, dict) and set(plan) == {'buildKey', 'runId', 'skip', 'observationDigest', 'artifacts'})
    require(digest(plan['buildKey']) and type(plan['runId']) is int and 0 < plan['runId'] < 2**53)
    require((plan['skip'] == [] and plan['observationDigest'] is None) or
            (action == 'update' and plan['skip'] == [MODULE] and digest(plan['observationDigest'])))
    require(isinstance(plan['artifacts'], list) and len(plan['artifacts']) == 1)
    item = plan['artifacts'][0]
    require(isinstance(item, dict) and set(item) == {'id', 'size', 'sha256'} and item['id'] == MODULE
            and type(item['size']) is int and 0 < item['size'] <= LIMIT and digest(item['sha256']))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def asset_names(script):
    require(0 < len(script) <= SCRIPT_LIMIT and script.endswith(b'\n') and script.count(MARK) == 1)
    index = script.split(MARK)[1][:-1]
    require(len(index) <= 8192)
    names = json.loads(index)
    require(isinstance(names, list) and 2 <= len(names) <= 64 and index == canonical(names))
    require(all(isinstance(n, str) and re.fullmatch(
        r'client\.(?:js|css)|(?:chunks|assets)/[a-zA-Z0-9_-]{1,100}\.(?:js|css|svg|png|woff2)', n)
        and not re.match(r'^[^/]+/(?:con|prn|aux|nul|com\d|lpt\d)\.', n, re.I) for n in names))
    require(names == sorted(names) and len({n.lower() for n in names}) == len(names)
            and {'client.js', 'client.css'} <= set(names))
    return names


def pack(script, assets):
    require(asset_names(script) == sorted(assets) and all(0 < len(v) <= ASSET_LIMIT for v in assets.values()))
    payload = canonical({name: base64.b64encode(value).decode('ascii')
                         for name, value in {MAIN: script, **assets}.items()})
    require(len(payload) <= LIMIT)
    return payload


def from_release(release):
    folder = release / 'source/server/dist/static'
    assets = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}
    script = (release / 'dry-run/server/naccount-public-entry.js').read_bytes()
    script = script.removesuffix(b'//# sourceMappingURL=naccount-public-entry.js.map\n')
    return pack(script + MARK + canonical(sorted(assets)) + b'\n', assets)


def unpack(payload, item):
    require(len(payload) == item['size'] and sha(payload) == item['sha256'])
    entries = json.loads(payload)
    require(isinstance(entries, dict) and MAIN in entries and len(entries) <= 65)
    files = {k: base64.b64decode(v, validate=True) for k, v in entries.items()}
    script = files.pop(MAIN)
    require(pack(script, files) == payload)
    return script, files


def regular(path, directory=False):
    info = path.lstat()
    return (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1) and not (
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def read_module(item):
    directory = Path(os.environ.get('SBA_BUILD_DIR', ''))
    require(directory.is_absolute() and not str(directory).startswith('\\\\') and regular(directory, True)
            and directory.resolve(strict=True) == directory)
    path = directory / ('module-' + MODULE)
    require(regular(path))
    with path.open('rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size == item['size'] and info.st_nlink == 1
                and os.path.samestat(info, path.lstat()))
        return unpack(stream.read(item['size'] + 1), item)


def install(server, module):
    script, files = module
    cfg = read_json(server / 'wrangler.json')
    require('build' not in cfg and cfg['assets']['directory'] == './dist/static')
    cfg.update(main=MAIN, no_bundle=True, find_additional_modules=False)
    write_json(server / 'wrangler.json', cfg)
    with (server / MAIN).open('xb') as out:
        out.write(script)
    folder = server / 'dist/static'
    folder.mkdir(parents=True, exist_ok=False)
    for name, value in files.items():
        dest = folder / name
        dest.parent.mkdir(exist_ok=True)
        with dest.open('xb') as out:
            out.write(value)


def bounded(url, limit, *, private=False):
    headers = {'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache', 'User-Agent': 'NAccount-SBA/3.10'}
    if private:
        headers['Authorization'] = 'Bearer ' + os.environ['CLOUDFLARE_API_TOKEN']
    with build_opener(repair.NoRedirect()).open(Request(url, headers=headers), timeout=20) as response:
        raw = response.read(limit + 1)
        require(response.status == 200 and 0 < len(raw) <= limit)
        return raw


def single_script(raw):
    # Never normalize line endings or accept extra modules in a multipart response.
    match = re.match(rb'--([a-f0-9]{1,128})\r\n', raw)
    require(match)
    delim = b'--' + match[1]
    head = delim + b'\r\nContent-Disposition: form-data; name="' + MAIN.encode() + b'"\r\n\r\n'
    tail = b'\r\n' + delim + b'--\r\n'
    require(raw.startswith(head) and raw.endswith(tail) and raw.count(b'\r\n' + delim) == 1)
    return raw[len(head):-len(tail)]


def live_module(settings, item):
    url = ('https://api.cloudflare.com/client/v4/accounts/' + settings['accountId'] +
           '/workers/scripts/' + settings['server']['name'])
    script = single_script(bounded(url, SCRIPT_LIMIT + 8192, private=True))
    assets = {}
    remaining = item['size'] - len(script)
    for name in asset_names(script):
        require(remaining > 0)
        raw = bounded(settings['server']['url'] + '/' + name, min(remaining, ASSET_LIMIT))
        remaining -= len(raw)
        assets[name] = raw
    payload = pack(script, assets)
    require(len(payload) == item['size'] and sha(payload) == item['sha256'])
    return script, assets
