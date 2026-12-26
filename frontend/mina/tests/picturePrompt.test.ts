import test from 'node:test';
import assert from 'node:assert/strict';

import { picturePrompt } from '../src/lib/picturePrompt.ts';

test('draw with an object starts picture generation', () => {
  assert.equal(picturePrompt('Draw a simple red apple on a white background.'), 'simple red apple on a white background');
  assert.equal(picturePrompt('Can you draw a dragon?'), 'dragon');
  assert.equal(picturePrompt('Please sketch a mountain lake'), 'mountain lake');
});

test('picture words still work with make, create and show', () => {
  assert.equal(picturePrompt('Draw a picture of a cat'), 'cat');
  assert.equal(picturePrompt('Show me a picture of a dog'), 'dog');
  assert.equal(picturePrompt('generate an image of a cat on the moon'), 'cat on the moon');
});

test('normal coding and planning requests stay chat', () => {
  assert.equal(picturePrompt('Create a function in Python'), '');
  assert.equal(picturePrompt('Show me code for a loop'), '');
  assert.equal(picturePrompt('Make a plan for tomorrow'), '');
  assert.equal(picturePrompt('What is the capital of Japan?'), '');
});
