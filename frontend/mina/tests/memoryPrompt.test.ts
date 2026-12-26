import test from 'node:test';
import assert from 'node:assert/strict';

import { memoryPrompt } from '../src/lib/memoryPrompt.ts';

test('saved memory becomes a system-prompt block for a new chat', () => {
  const text = memoryPrompt({
    profile: { name: 'Ravi', city: 'Jaipur', email: '' },
    facts: [{ key: 'favourite_colour', value: 'black' }],
    notes: ['buy milk'],
  });
  assert.match(text, /name: Ravi/);
  assert.match(text, /city: Jaipur/);
  assert.doesNotMatch(text, /email/);
  assert.match(text, /favourite colour: black/);
  assert.match(text, /Notes: buy milk/);
});

test('empty memory adds nothing to the system prompt', () => {
  assert.equal(memoryPrompt({ profile: { name: '' }, facts: [], notes: [] }), '');
  assert.equal(memoryPrompt(null), '');
});
