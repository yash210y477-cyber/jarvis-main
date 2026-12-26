import test from 'node:test';
import assert from 'node:assert/strict';

import {
  canDownloadModel,
  downloadButtonHint,
  findInstalledModel,
  normalizeModelName,
  planModelDownload,
} from '../src/lib/localDownload.ts';

test('download button works when Ollama is connected with zero models installed', () => {
  assert.equal(canDownloadModel({ connected: true, pulling: false, name: 'llama3.2:3b' }), true);
});

test('download button stays disabled before Ollama answers', () => {
  assert.equal(canDownloadModel({ connected: false, pulling: false, name: 'llama3.2:3b' }), false);
  assert.equal(downloadButtonHint(false), 'Press "Check connection" first');
});

test('download button needs a model name and waits while pulling', () => {
  assert.equal(canDownloadModel({ connected: true, pulling: false, name: '   ' }), false);
  assert.equal(canDownloadModel({ connected: true, pulling: true, name: 'llama3.2:3b' }), false);
  assert.equal(canDownloadModel({ connected: true, pulling: false, name: '' }), false);
  assert.equal(downloadButtonHint(true), '');
});

test('installed model is found before download and no pull is planned', () => {
  const plan = planModelDownload(['qwen2.5:3b', 'llama3.2:latest'], 'qwen2.5:3b');
  assert.deepEqual(plan, { action: 'exists', installed: 'qwen2.5:3b' });
  assert.equal(findInstalledModel(['qwen2.5:3b'], 'Qwen2.5:3B'), 'qwen2.5:3b');
  // Ollama treats a missing tag as ":latest".
  assert.equal(findInstalledModel(['llama3.2:latest'], 'llama3.2'), 'llama3.2:latest');
  assert.equal(normalizeModelName('llama3.2'), 'llama3.2:latest');
});

test('model that is not installed is planned for pull', () => {
  const plan = planModelDownload(['qwen2.5:3b', 'llama3.2:latest'], 'llama3.2:3b');
  assert.deepEqual(plan, { action: 'pull' });
  assert.equal(findInstalledModel([], 'llama3.2:3b'), '');
});

test('bad model names are rejected before any Ollama call', () => {
  assert.deepEqual(planModelDownload(['qwen2.5:3b'], 'bad name!!'), { action: 'invalid' });
  assert.deepEqual(planModelDownload(['qwen2.5:3b'], '   '), { action: 'invalid' });
});
