"""仅公开固定命令/错误类别；不序列化子进程输出、参数或异常原文。"""
import re
from urllib.error import HTTPError
from stack import StackError


class DeploymentCommandError(StackError):
    def __init__(self, operation, reason):
        # 这里的两个字段均由本模块生成，不接受外部文本作为公开诊断。
        if operation not in {'COMMAND', 'WRANGLER_DEPLOY', 'WRANGLER_SECRET'}:
            operation = 'COMMAND'
        if not re.fullmatch(r'(?:EXIT_NONZERO|NETWORK|SPAWN_FAILED|CF_[1-9][0-9]{3,5})', reason):
            reason = 'EXIT_NONZERO'
        self.operation = operation
        self.reason = reason
        self.code = operation + '_' + reason
        self.provider_code = int(reason[3:]) if reason.startswith('CF_') else self.code
        super().__init__(self.code)


def command_operation(command):
    if len(command) >= 3 and str(command[1]).replace('\\', '/').endswith('/wrangler/bin/wrangler.js'):
        if command[2] == 'deploy':
            return 'WRANGLER_DEPLOY'
        if command[2:4] == ['secret', 'bulk']:
            return 'WRANGLER_SECRET'
    return 'COMMAND'


def command_failure(command, stdout, stderr, *, secret_input=False):
    operation = command_operation(command)
    # secret bulk 的输出可能回显 stdin；不检查、更不输出该内容。
    if secret_input:
        return DeploymentCommandError(operation, 'EXIT_NONZERO')
    text = (stderr[-65536:] + stdout[-65536:]).decode('utf-8', errors='replace')
    codes = set(re.findall(r'\[code: ([1-9][0-9]{3,5})\]', text))
    if len(codes) == 1:
        return DeploymentCommandError(operation, 'CF_' + next(iter(codes)))
    if re.search(r'\b(?:ECONNRESET|ETIMEDOUT|ENOTFOUND|EAI_AGAIN|fetch failed)\b', text):
        return DeploymentCommandError(operation, 'NETWORK')
    return DeploymentCommandError(operation, 'EXIT_NONZERO')


def result_error(stage_code, error):
    if isinstance(error, DeploymentCommandError):
        value = stage_code.removesuffix('_FAILED') + '_' + error.code
        if re.fullmatch(r'[A-Z][A-Z0-9_]{1,79}', value):
            return value
    return stage_code


def result_diagnostics(stage, error, duration_ms=None):
    diagnostics = {}
    if isinstance(stage, str) and re.fullmatch(r'[a-z][a-z0-9-]{1,62}', stage):
        diagnostics['failedStep'] = stage
    status = getattr(error, 'provider_status', None)
    if status is None and isinstance(error, HTTPError):
        status = error.code
    if status is None and isinstance(getattr(error, '__cause__', None), HTTPError):
        status = error.__cause__.code
    if type(status) is int and 100 <= status <= 599:
        diagnostics['providerStatus'] = status
    code = getattr(error, 'provider_code', None)
    if (type(code) is int and 0 <= code <= 999999999) or (
            isinstance(code, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{1,63}', code)):
        diagnostics['providerCode'] = code
    if type(duration_ms) is int:
        diagnostics['durationMs'] = min(max(0, duration_ms), 3600000)
    return diagnostics


class Timeline:
    """Bounded v3 stage observations, never exception text or configuration."""
    def __init__(self, started):
        self.started = started
        self.rows = []
        self.counts = {}

    def enter(self, name, now):
        offset = min(3600000, int((now - self.started) * 1000))
        if self.rows:
            self.rows[-1]['durationMs'] += offset
        count = self.counts[name] = self.counts.get(name, 0) + 1
        self.rows.append({'id': name if count == 1 else f'{name}-{count}', 'status': 'succeeded',
                          'effects': 'COMMITTED' if name in ('auth-publish', 'admin-publish', 'admin-bootstrap',
                                                             'server-publish') else 'NONE', 'durationMs': -offset})

    def finish(self, result, now):
        if not self.rows:
            self.enter('unconfirmed', self.started)
        elapsed = min(3600000, int((now - self.started) * 1000))
        last = self.rows[-1]
        last['durationMs'] += elapsed
        diag = result.setdefault('diagnostics', {})
        diag.update(durationMs=elapsed, stages=self.rows)
        if result['status'] in ('failed', 'unknown'):
            unknown = result['status'] == 'unknown'
            last.update(status=result['status'], effects='POSSIBLE' if unknown else 'NONE')
            category = 'WRITE_UNCONFIRMED' if unknown else 'EXECUTION_UNCONFIRMED'
            if last['id'] in ('server-build', 'admin-build'):
                category = 'BUILD_FAILURE'
            elif last['id'] in ('modules-verification', 'readiness', 'migration-verification', 'preservation'):
                category = 'VERIFICATION_FAILURE'
            diag.update(failedStep=last['id'], category=category, effects=last['effects'], retryable=False,
                        recovery='RECONCILE_REQUIRED' if unknown else 'MANUAL_REVIEW')
