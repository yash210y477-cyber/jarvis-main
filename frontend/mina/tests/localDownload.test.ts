import test from 'node:test';
import assert from 'node:assert/strict';

import { canDownloadModel, downloadButtonHint } from '../src/lib/localDownload.ts';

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
