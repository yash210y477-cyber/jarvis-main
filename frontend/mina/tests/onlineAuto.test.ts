import test from 'node:test';
import assert from 'node:assert/strict';

import { detectOnlineTask, planOnlineAuto } from '../src/lib/onlineAuto.ts';

const groq = [
  { id: 'allam-2-7b', label: 'allam-2-7b' },
  { id: 'qwen/qwen3.8-27b', label: 'qwen/qwen3.8-27b' },
  { id: 'openai/gpt-oss-20b', label: 'openai/gpt-20b' },
  { id: 'openai/gpt-oss-120b', label: 'gpt-oss-120b' },
];

const gemini = [
  { id: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash' },
  { id: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro' },
  { id: 'gemini-flash-latest', label: 'Gemini Flash Latest' },
  { id: 'gemini-2.5-flash-preview-tts', label: 'TTS' },
  { id: 'gemini-2.5-flash-image', label: 'Gemini 2.5 Flash Image', image: true },
  { id: 'gemini-3.1-flash-image', label: 'Gemini 3.1 Flash Image', image: true },
];

const openrouter = [
  { id: 'openrouter/free', label: 'Free', free: true },
  { id: 'z-ai/glm-5.3:free', label: 'GLM free', free: true },
  { id: 'google/gemini-2.5-flash-image', label: 'Image', image: true },
];

test('task detection: chat, coding and reasoning', () => {
  assert.equal(detectOnlineTask('Hello, how are you?'), 'chat');
  assert.equal(detectOnlineTask('Write a Python function to reverse a string'), 'code');
  assert.equal(detectOnlineTask('What is 17 * 24?'), 'reason');
  assert.equal(detectOnlineTask('Explain why the sky is blue'), 'reason');
});

test('auto chat picks Groq fast model when Groq key works', () => {
  const pick = planOnlineAuto('chat', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: gemini },
    { provider: 'openrouter', models: openrouter },
  ]);
  assert.equal(pick?.provider, 'groq');
  assert.equal(pick?.model, 'openai/gpt-oss-20b');
});

test('auto coding picks a coding model on Groq', () => {
  const pick = planOnlineAuto('code', [{ provider: 'groq', models: groq }]);
  assert.equal(pick?.provider, 'groq');
  assert.equal(pick?.model, 'openai/gpt-oss-120b');
});

test('auto reasoning picks a Gemini chat model that still works', () => {
  const pick = planOnlineAuto('reason', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: gemini },
    { provider: 'openrouter', models: openrouter },
  ]);
  assert.equal(pick?.provider, 'gemini');
  assert.equal(pick?.model, 'gemini-2.5-flash');
});

test('auto image picks a Gemini image model, never a TTS or chat model', () => {
  const pick = planOnlineAuto('image', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: gemini },
    { provider: 'openrouter', models: openrouter },
  ]);
  assert.equal(pick?.provider, 'gemini');
  assert.equal(pick?.model, 'gemini-2.5-flash-image');
});

test('auto image uses OpenRouter when no Gemini key or image model exists', () => {
  const pick = planOnlineAuto('image', [{ provider: 'openrouter', models: openrouter }]);
  assert.equal(pick?.provider, 'openrouter');
  assert.equal(pick?.model, 'google/gemini-2.5-flash-image');
});

test('auto image returns null when saved keys have no image model', () => {
  const pick = planOnlineAuto('image', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: [{ id: 'gemini-2.5-flash', label: 'Flash' }] },
  ]);
  assert.equal(pick, null);
});

test('auto uses another provider when the first one has no models or key', () => {
  const onlyOpenRouter = planOnlineAuto('chat', [
    { provider: 'openrouter', models: openrouter },
  ]);
  assert.equal(onlyOpenRouter?.provider, 'openrouter');
  assert.equal(onlyOpenRouter?.model, 'openrouter/free');
  assert.equal(onlyOpenRouter?.why, 'free model');
});

test('auto chat never picks TTS, guard or image models', () => {
  const pick = planOnlineAuto('chat', [{
    provider: 'gemini',
    models: [
      { id: 'gemini-2.5-flash-preview-tts', label: 'TTS' },
      { id: 'gemini-2.5-flash-image', label: 'Image', image: true },
      { id: 'gemini-2.5-flash', label: 'Flash' },
    ],
  }]);
  assert.equal(pick?.model, 'gemini-2.5-flash');
});
