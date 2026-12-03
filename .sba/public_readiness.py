"""Anonymous acceptance probes for the two public origins. Never follow a redirect."""
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from portal import CLIENT_ID
from stack import StackError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def probe(url, method='GET'):
    request = Request(url, method=method, headers={'User-Agent': 'NAccount-SBA/3.5'})
    try:
        response = build_opener(NoRedirect()).open(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        # A denial / redirect body is not needed and may be a provider login page.
        raw = response.read(65537) if response.status == 200 and method == 'GET' else b''
        if len(raw) > 65536:
            raise StackError('Public identity response exceeds size limit')
        return response.status, response.headers, raw


def require(condition, label):
    if not condition:
        raise StackError('Public identity check failed: ' + label)


def document(url):
    status, headers, raw = probe(url)
    require(status == 200 and headers.get('Content-Type', '').split(';')[0].strip() == 'application/json', 'JSON response')
    value = json.loads(raw)
    require(isinstance(value, dict), 'JSON document')
    return value


ENDPOINTS = {'authorization_endpoint': '/oauth2/v1/authorize', 'token_endpoint': '/oauth2/v1/token',
             'userinfo_endpoint': '/oauth2/v1/userinfo', 'revocation_endpoint': '/oauth2/v1/revoke',
             'end_session_endpoint': '/oauth2/v1/logout', 'jwks_uri': '/.well-known/jwks.json'}


def check_public(settings):
    issuer, entry = settings['server']['url'], settings['server']['accountUrl']
    config = document(issuer + '/.well-known/openid-configuration')
    require(config.get('issuer') == issuer and all(config.get(key) == issuer + path for key, path in ENDPOINTS.items()), 'issuer or endpoint')
    require(all(isinstance(config.get(key), list) and value in config[key] for key, value in (
        ('code_challenge_methods_supported', 'S256'), ('token_endpoint_auth_methods_supported', 'none'),
        ('id_token_signing_alg_values_supported', 'RS256'))), 'public client capabilities')
    keys = document(issuer + ENDPOINTS['jwks_uri']).get('keys')
    require(isinstance(keys, list) and 0 < len(keys) <= 8 and
            all(isinstance(k, dict) and k.get('kty') == 'RSA' and k.get('alg') == 'RS256' and k.get('use') == 'sig'
                and all(isinstance(k.get(p), str) and k[p] for p in ('kid', 'n', 'e'))
                and not (set(k) & {'d', 'p', 'q', 'dp', 'dq', 'qi', 'oth', 'k'}) for k in keys)
            and len({k['kid'] for k in keys}) == len(keys), 'public signing keys')
    portal = document(issuer + '/account/config')
    require((portal.get('clientId'), portal.get('serverUri'), portal.get('redirectUri')) ==
            (CLIENT_ID, issuer, issuer + '/account'), 'portal callback')
    status, headers, _ = probe(issuer + '/account', 'HEAD')
    require(status == 200 and headers.get('Content-Type', '').startswith('text/html'), 'portal HTML')
    status, headers, _ = probe(issuer + '/client.js', 'HEAD')
    require(status == 200 and re.search(r'(?:java|ecma)script', headers.get('Content-Type', ''), re.I), 'portal JS')
    for method in ('GET', 'HEAD'):
        status, headers, _ = probe(entry + '/?state=probe&return_to=unused', method)
        require(status == 302 and headers.get('Location') == issuer + '/account#' and not headers.get('Set-Cookie')
                and headers.get('Referrer-Policy') == 'no-referrer', 'account redirect')
    for path in ('/.well-known/openid-configuration', '/client.js'):
        status, headers, _ = probe(entry + path, 'HEAD')
        require(status == 404 and not headers.get('Location'), 'account origin isolation')
    return [{'id': key, 'passed': True} for key in ('oidc-discovery', 'jwks-ready', 'portal-ready', 'account-entry-isolated')]


def wait_public(settings):
    # Only observations may be retried while DNS/TLS propagates. No provider writes here.
    deadline = time.monotonic() + 240
    while True:
        try:
            return check_public(settings)
        except (StackError, URLError, TimeoutError, ValueError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(8)


def check_admin(settings):
    # A shell, an Access challenge, and authorization to read user data are separate observations.
    origin = settings['admin']['url']
    first_check = 'admin-http-ready'
    status, headers, _ = probe(origin, 'HEAD')
    if status in (301, 302, 303, 307, 308):
        location = headers.get('Location')
        target = urlsplit(location or '')
        if (origin == 'https://naccount-admin.yamiyu.com' and status == 302 and target.scheme == 'https'
                and target.netloc == 'aiaimimi.cloudflareaccess.com' and not target.fragment
                and target.path == '/cdn-cgi/access/login/naccount-admin.yamiyu.com'):
            first_check = 'admin-access-gated'  # Do not follow the login page or claim an admin session.
        else:
            require(location in {f'/{lang}' for lang in settings['vars'].get('SUPPORTED_LOCALES', ['en', 'fr'])},
                    'unexpected admin landing redirect')
            status, _, _ = probe(origin + location, 'HEAD')
    if first_check == 'admin-http-ready':
        require(status == 200, 'admin landing')
    status, _, _ = probe(settings['server']['url'] + '/api/v1/users', 'HEAD')
    require(status in (401, 403), 'anonymous admin API must be denied')
    return [{'id': key, 'passed': True} for key in (first_check, 'anonymous-admin-api-denied')]
