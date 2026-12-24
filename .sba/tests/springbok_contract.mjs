// Optional integration gate: local trusted SpringBok checkout + local preflight artifact, no network.
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { readFile, mkdtemp } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';

const [, , platform, buildDir] = process.argv;
assert.ok(platform && buildDir, 'Expected <SpringBok checkout> <directory containing module-auth-worker>');
const sdk = file => import(pathToFileURL(resolve(platform, file)).href);
const { validateManifest, validateRequest, validateResult } = await sdk('src/sba/contract.mjs');
const { checkpointMailbox } = await sdk('src/sba/checkpoint-mailbox.mjs');
const { publishBuild, loadArtifact, readBuild } = await sdk('sdk/builds.mjs');
const manifest = validateManifest(JSON.parse(await readFile(new URL('../manifest.json', import.meta.url), 'utf8')));
const bytes = await readFile(join(buildDir, 'module-auth-worker'));
const identity = { repository: 'aiaimimi0920/NAccount', repositoryId: 1, sourceSha: 'a'.repeat(40),
  workflowId: 2, workflowBlobSha: 'b'.repeat(40), runId: 3, pipeline: manifest.pipeline };
const storage = new Map();
const bucket = {
  async put(key, body, options) {
    assert.equal(options.onlyIf.etagDoesNotMatch, '*');
    if (storage.has(key)) return null;
    const blob = new Blob([body]);
    storage.set(key, { size: blob.size, json: async () => JSON.parse(await blob.text()), arrayBuffer: () => blob.arrayBuffer() });
    return true;
  },
  async get(key) { return storage.get(key); },
};
const buildKey = await publishBuild(bucket, identity, { 'auth-worker': bytes });
assert.deepEqual(Buffer.from(await loadArtifact(bucket, identity, 'auth-worker')), bytes);
const executionPlan = { buildKey, runId: identity.runId, artifacts: await readBuild(bucket, identity), skip: [], observationDigest: null };
const request = validateRequest({ schemaVersion: 3, action: 'update', taskId: 'test-pipeline', sourceSha: identity.sourceSha,
  repository: identity.repository, environment: 'test', applicationId: manifest.id, applicationVersion: manifest.version,
  previous: { sourceSha: 'c'.repeat(40), applicationVersion: '3.9.0' }, configuration: {}, executionPlan }, manifest);
const directory = await mkdtemp(join(resolve(buildDir), 'test-mailbox-'));
const events = [];
const stop = checkpointMailbox(directory, async (file, limit) => {
  const data = await readFile(file);
  assert.ok(data.length <= limit);
  return data.toString();
}, async event => { events.push(event); return { sequence: event.sequence }; });
const probe = String.raw`
import json, sys
import auth_artifact as a, checkpoints
from diagnostics import Timeline
plan = json.loads(sys.argv[1])
a.validate_plan(plan, 'update')
a.read_module(plan['artifacts'][0])
mailbox = checkpoints.Mailbox()
for status, version in [('started','before'), ('succeeded','after')]:
    mailbox.send('auth-publish', status, checkpoints.resources({'server':{'name':'fixture'}}, 'server', version))
results = []
for status in ('deployed-unverified','failed','unknown'):
    result = {'status': status}
    timeline = Timeline(0)
    timeline.enter('configuration', 0)
    timeline.enter('configuration', 0.1)
    if status != 'failed':
        timeline.enter('auth-publish', 0.2)
        timeline.enter('modules-verification', 0.3)
    timeline.finish(result, 0.5)
    results.append(result)
print(json.dumps(results))
`;
let output;
try {
  output = await promisify(execFile)('python', ['-B', '-s', '-c', probe, JSON.stringify(executionPlan)], {
    cwd: fileURLToPath(new URL('../', import.meta.url)), windowsHide: true, timeout: 70000,
    env: { ...process.env, SBA_BUILD_DIR: resolve(buildDir), SBA_CHECKPOINT_DIR: directory },
  });
} finally {
  assert.equal(await stop(), true);
}
assert.deepEqual(events.map(e => e.status), ['started', 'succeeded']);
const { schemaVersion, taskId, action, sourceSha, applicationVersion } = request;
for (const observation of JSON.parse(output.stdout)) {
  const result = { schemaVersion, taskId, action, sourceSha, applicationVersion, ...observation, checks: [] };
  if (result.status === 'deployed-unverified') {
    assert.throws(() => validateResult(result, request));
    result.checks = ['plan-applied', 'modules-verified', 'backup-created', 'data-preserved'].map(id => ({ id, passed: true }));
  } else result.errorCode = 'NACCOUNT_TEST_FAILURE';
  validateResult(result, request);
}
console.log('PASS SpringBok: in-memory build store, exact raw artifact, execution plan, acknowledged mailbox, v3 results');
