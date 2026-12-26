import test from 'node:test';
import assert from 'node:assert/strict';

import { keepHistory, linesToMessages } from '../src/lib/chatHistory.ts';

test('a very long old turn is clipped but the newest question stays whole', () => {
  const long = 'x'.repeat(3000);
  const history = [
    { role: 'user' as const, content: long },
    { role: 'assistant' as const, content: 'done' },
    { role: 'user' as const, content: 'What is 2+2?' },
  ];
  const kept = keepHistory(history);
  assert.equal(kept.length, 3);
  assert.equal(kept[0].content.length, 703);
  assert.equal(kept[2].content, 'What is 2+2?');
});

test('saved chat lines keep their order and become user and jarvis bubbles', () => {
  const lines = [
    { role: 'user', text: 'What is 2 + 2?', time: '' },
    { role: 'assistant', text: '4', time: '' },
    { role: 'assistant', text: '   ', time: '' },
    { role: 'user', text: '```python\ndef add(a, b):\n    return a + b\n```', time: '' },
  ];
  assert.deepEqual(linesToMessages(lines), [
    { role: 'user', text: 'What is 2 + 2?' },
    { role: 'jarvis', text: '4' },
    { role: 'user', text: '```python\ndef add(a, b):\n    return a + b\n```' },
  ]);
});

test('markup and pictures in old replies stay whole for the chat box', () => {
  const old = 'Here is your picture.\n\n![image](/images/20261226-204946-1.png)';
  assert.deepEqual(linesToMessages([{ role: 'assistant', text: old, time: '' }]), [
    { role: 'jarvis', text: old },
  ]);
});

test('only the last 8 turns are sent to the model', () => {
  const history = Array.from({ length: 12 }, (_, i) => ({
    role: (i % 2 ? 'assistant' : 'user') as 'assistant' | 'user',
    content: `turn ${i}`,
  }));
  const kept = keepHistory(history);
  assert.equal(kept.length, 8);
  assert.equal(kept[0].content, 'turn 4');
  assert.equal(kept[7].content, 'turn 11');
});
