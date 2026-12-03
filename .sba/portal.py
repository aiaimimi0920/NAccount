"""Owned public portal client. No administrator secrets or roles are copied."""
from stack import StackError

CLIENT_ID = 'naccount-user-portal'
CLIENT_NAME = 'NAccount User Portal (SPA)'
SCOPES = {'openid', 'profile', 'offline_access'}


def expected_rows_after_cutover(settings, witness, query):
    """Keep the original witness, except for the one authorized redirectUris cell in the portal row."""
    from lifecycle import row_digest, sql_name
    app = witness.get('app', {})
    columns = app.get('columns', [])
    if 'redirectUris' not in columns:
        raise StackError('Portal table missing from original witness')
    original = query(settings, 'SELECT ' + ','.join(map(sql_name, columns)) +
                     ' FROM app WHERE name=? AND clientId=? AND type=? AND isActive=1 AND deletedAt IS NULL',
                     [CLIENT_NAME, CLIENT_ID, 'spa'])
    if len(original) != 1:
        raise StackError('Active portal row not found in current database')
    old = row_digest([original[0][col] for col in columns])
    rows = list(app['rows'])
    if rows.count(old) != 1:
        raise StackError('Portal row changed since original backup')
    after = {**original[0], 'redirectUris': settings['server']['url'] + '/account'}
    rows[rows.index(old)] = row_digest([after[col] for col in columns])
    return {**witness, 'app': {**app, 'rows': rows}}


def configure(settings, query, *, preview=False, read_only=False, previous_redirect=None):
    rows = query(settings, 'SELECT id,name,type,clientId,redirectUris,isActive,deletedAt FROM app WHERE name=? OR clientId=?', [CLIENT_NAME, CLIENT_ID])
    if len(rows) != 1 or any(rows[0].get(k) != v for k, v in {'name': CLIENT_NAME, 'type': 'spa', 'clientId': CLIENT_ID, 'deletedAt': None}.items()):
        raise StackError('Unique migrated portal client required')
    row = rows[0]
    if row['isActive'] != 1 and not preview:
        raise StackError('Portal client is disabled; refusing to reactivate')
    if previous_redirect is not None and row['redirectUris'] != previous_redirect:
        raise StackError('Original portal callback changed before cutover')
    grants = query(settings, 'SELECT scope.name,scope.type FROM scope JOIN app_scope ON scope.id=app_scope.scopeId WHERE app_scope.appId=? AND app_scope.deletedAt IS NULL AND scope.deletedAt IS NULL', [row['id']])
    if len(grants) != 3 or {(g['name'], g['type']) for g in grants} != {(name, 'spa') for name in SCOPES}:
        raise StackError('Portal must have exactly the three ordinary-user scopes')
    expected = settings['server']['url'] + '/account'
    if row['redirectUris'] != expected or row['isActive'] != 1:
        if read_only:
            raise StackError('Existing exact portal callback required; no repair writes allowed')
        query(settings, 'UPDATE app SET redirectUris=?,isActive=1 WHERE id=? AND redirectUris=? AND isActive=? AND deletedAt IS NULL',
              [expected, row['id'], row['redirectUris'], row['isActive']])
    check = query(settings, 'SELECT clientId,redirectUris,isActive FROM app WHERE id=? AND deletedAt IS NULL', [row['id']])
    if check != [{'clientId': CLIENT_ID, 'redirectUris': expected, 'isActive': 1}]:
        raise StackError('Portal callback configuration uncertain')
