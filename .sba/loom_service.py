"""Pin the first-party Loom installation consumer only on the canonical identity service."""
import secrets
from stack import StackError

LOOM = 'E2C4ea99CC5Fee924b9023D76986397f7593282D25AF979d727D26eaB09A0c10'
CLIENT = 'orchestrator-loom-service'
NAME = 'Orchestrator Loom (S2S)'
CALLBACK = 'http://127.0.0.1:8765/v1/naccount/callback'
ORIGIN = 'https://orch.yamiyu.com'
SCOPES = {'loom.enroll.consume', 'loom.binding.status'}


def require(ok):
    if not ok:
        raise StackError('Loom client identity or permission drift; manual review required')


def enabled(settings):
    return (settings['server']['url'] == 'https://auth.aiaimimi.com' and
            settings['server']['name'] == 'naccount-auth' and
            settings['server'].get('accountUrl') == 'https://account.aiaimimi.com' and
            settings['database']['name'] == 'naccount-db')


def bindings(settings, variables):
    if enabled(settings):
        for key, value in {'NACCOUNT_LOOM_CLIENT_ID': LOOM, 'NACCOUNT_ORCH_CLIENT_ID': CLIENT,
                           'NACCOUNT_ORCH_ORIGIN': ORIGIN}.items():
            require(variables.setdefault(key, value) == value)


def configure(settings, query, *, check_only=False):
    if not enabled(settings):
        return

    def rows(sql, *params):
        return query(settings, sql, list(params))

    def grants(app_id):
        result = rows('SELECT s.name,s.type,s.deletedAt,x.deletedAt AS removed FROM app_scope x '
                      'JOIN scope s ON s.id=x.scopeId WHERE x.appId=?', app_id)
        return result, {r['name'] for r in result if r['deletedAt'] is None and r['removed'] is None}

    loom = rows("SELECT id,redirectUris FROM app WHERE clientId=? AND type='spa' AND isActive=1 AND deletedAt IS NULL", LOOM)
    require(len(loom) == 1 and CALLBACK in loom[0]['redirectUris'].split(','))
    loom_id = loom[0]['id']
    clients = rows('SELECT id,name,type,clientId,isActive,deletedAt,length(secret) AS size FROM app WHERE clientId=? OR name=?', CLIENT, NAME)
    history, current = grants(loom_id)
    if clients or check_only:
        require(len(clients) == 1 and 'loom.bind' in current)
        app = clients[0]
        require(app['type'] == 's2s' and app['clientId'] == CLIENT and app['name'] == NAME and
                app['isActive'] == 1 and app['deletedAt'] is None and app['size'] == 64)
        records, active = grants(app['id'])
        require(active == SCOPES and len(records) == 2 and all(r['type'] == 's2s' for r in records))
        return
    # Never revive a removed client/grant. Only initial setup may add permissions.
    require(not any(r['name'] == 'loom.bind' and r['removed'] is not None for r in history))
    scopes = rows("SELECT id,name,type FROM scope WHERE deletedAt IS NULL AND name IN (?,?,?)", 'loom.bind', *sorted(SCOPES))
    require(len(scopes) == 3 and {(r['name'], r['type']) for r in scopes} ==
            {('loom.bind', 'spa'), ('loom.enroll.consume', 's2s'), ('loom.binding.status', 's2s')})
    created = rows("INSERT INTO app(name,type,clientId,secret) VALUES(?,'s2s',?,?) RETURNING id",
                   NAME, CLIENT, secrets.token_hex(32))
    require(len(created) == 1)
    pairs = [(loom_id if r['type'] == 'spa' else created[0]['id'], r['id']) for r in scopes if r['name'] not in current or r['type'] == 's2s']
    rows('INSERT INTO app_scope(appId,scopeId) VALUES ' + ','.join(['(?,?)'] * len(pairs)),
         *(x for pair in pairs for x in pair))
    configure(settings, query, check_only=True)
