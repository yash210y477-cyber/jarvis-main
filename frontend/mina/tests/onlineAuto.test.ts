import test from 'node:test';
import assert from 'node:assert/strict';

import {
  detectOnlineTask, isProviderDownStatus, isRetiredStatus, needsWebResearch, nextAutoCandidate, planOnlineAuto, planOnlineAutoCandidates,
} from '../src/lib/onlineAuto.ts';

test('web research: only for live facts and research requests', () => {
  assert.equal(needsWebResearch('latest news about ISRO'), true);
  assert.equal(needsWebResearch('search the web for the new iPhone price'), true);
  assert.equal(needsWebResearch('aaj ka mausam kaisa hai'), false);
  assert.equal(needsWebResearch('Write a Python function to reverse a string'), false);
  assert.equal(needsWebResearch('Hello, how are you?'), false);
});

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

const allProviders = [
  { provider: 'groq' as const, models: groq },
  { provider: 'gemini' as const, models: gemini },
  { provider: 'openrouter' as const, models: openrouter },
];

test('task detection: chat, coding and reasoning', () => {
  assert.equal(detectOnlineTask('Hello, how are you?'), 'chat');
  assert.equal(detectOnlineTask('Write a Python function to reverse a string'), 'code');
  assert.equal(detectOnlineTask('What is 17 * 24?'), 'reason');
  assert.equal(detectOnlineTask('Explain why the sky is blue'), 'reason');
});

test('auto chat picks OpenRouter first when all three keys work', () => {
  const pick = planOnlineAuto('chat', allProviders);
  assert.equal(pick?.provider, 'openrouter');
  assert.equal(pick?.model, 'openrouter/free');
});

test('auto coding picks OpenRouter first when all three keys work', () => {
  const pick = planOnlineAuto('code', allProviders);
  assert.equal(pick?.provider, 'openrouter');
  assert.equal(pick?.model, 'openrouter/free');
});

test('auto reasoning picks OpenRouter first when all three keys work', () => {
  const pick = planOnlineAuto('reason', allProviders);
  assert.equal(pick?.provider, 'openrouter');
  assert.equal(pick?.model, 'openrouter/free');
});

test('auto image picks OpenRouter first when all three keys work', () => {
  const pick = planOnlineAuto('image', allProviders);
  assert.equal(pick?.provider, 'openrouter');
  assert.equal(pick?.model, 'google/gemini-2.5-flash-image');
});

test('auto ranks OpenRouter first, then Groq, then Gemini so a 404 can try the next pick', () => {
  const ranked = planOnlineAutoCandidates('chat', allProviders);
  assert.equal(ranked[0].provider, 'openrouter');
  assert.equal(ranked[0].model, 'openrouter/free');
  const groqAt = ranked.findIndex((pick) => pick.provider === 'groq');
  const geminiAt = ranked.findIndex((pick) => pick.provider === 'gemini');
  assert.ok(groqAt > 0);
  assert.ok(geminiAt > groqAt);
  assert.equal(ranked[groqAt].model, 'openai/gpt-oss-20b');
  assert.equal(ranked[geminiAt].model, 'gemini-2.5-flash');
  assert.ok(ranked.length > 3);
});

test('only HTTP 404 is treated as a retired model', () => {
  assert.equal(isRetiredStatus(404), true);
  assert.equal(isRetiredStatus(429), false);
  assert.equal(isRetiredStatus(402), false);
  assert.equal(isRetiredStatus(undefined), false);
});

test('provider down covers bad key, no credit, rate limit, server and network errors', () => {
  for (const status of [0, 401, 402, 403, 429, 500, 503]) assert.equal(isProviderDownStatus(status), true);
  for (const status of [404, 400, 422, undefined]) assert.equal(isProviderDownStatus(status), false);
});

test('auto switches from Groq to Gemini when the Groq model fails (rate limit, quota, bad key, server)', () => {
  const ranked = planOnlineAutoCandidates('chat', allProviders);
  const groqAt = ranked.findIndex((pick) => pick.provider === 'groq');
  const geminiAt = ranked.findIndex((pick) => pick.provider === 'gemini');
  assert.ok(groqAt > 0 && geminiAt > groqAt);
  for (const status of [401, 402, 403, 429, 500, 0]) {
    assert.equal(nextAutoCandidate(ranked, groqAt, status), geminiAt, `status ${status}`);
  }
});

test('auto tries the next model on 404 and stops when no provider is left', () => {
  const ranked = planOnlineAutoCandidates('chat', allProviders);
  assert.equal(nextAutoCandidate(ranked, 0, 404), 1);
  assert.equal(nextAutoCandidate(ranked, ranked.length - 1, 404), -1);
  const lastGemini = ranked.map((pick) => pick.provider).lastIndexOf('gemini');
  assert.equal(nextAutoCandidate(ranked, lastGemini, 429), -1);
  assert.equal(nextAutoCandidate(ranked, 0, 400), -1);
});

test('auto fallback candidates keep every usable provider after a missing first model', () => {
  const noOpenRouterFree = allProviders.map((item) => item.provider === 'openrouter'
    ? { provider: item.provider, models: item.models.filter((m) => m.id !== 'openrouter/free') }
    : item);
  const ranked = planOnlineAutoCandidates('code', noOpenRouterFree);
  assert.equal(ranked[0].provider, 'openrouter');
  assert.equal(ranked[0].model, 'z-ai/glm-5.3:free');
  assert.ok(ranked.some((pick) => pick.provider === 'groq'));
  assert.ok(ranked.some((pick) => pick.provider === 'gemini'));
});

test('auto falls back to Groq when OpenRouter has no key', () => {
  const pick = planOnlineAuto('chat', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: gemini },
  ]);
  assert.equal(pick?.provider, 'groq');
  assert.equal(pick?.model, 'openai/gpt-oss-20b');
});

test('auto falls back to Gemini when only Gemini has a key', () => {
  const chat = planOnlineAuto('chat', [{ provider: 'gemini', models: gemini }]);
  assert.equal(chat?.provider, 'gemini');
  assert.equal(chat?.model, 'gemini-2.5-flash');
  const image = planOnlineAuto('image', [{ provider: 'gemini', models: gemini }]);
  assert.equal(image?.provider, 'gemini');
  assert.equal(image?.model, 'gemini-2.5-flash-image');
});

test('auto image candidates include every saved provider with an image model', () => {
  const ranked = planOnlineAutoCandidates('image', allProviders);
  assert.equal(ranked[0].provider, 'openrouter');
  assert.ok(ranked.some((pick) => pick.provider === 'gemini' && pick.model === 'gemini-2.5-flash-image'));
  assert.ok(ranked.every((pick) => pick.provider !== 'groq'));
});

test('auto image returns null when saved keys have no image model', () => {
  const pick = planOnlineAuto('image', [
    { provider: 'groq', models: groq },
    { provider: 'gemini', models: [{ id: 'gemini-2.5-flash', label: 'Flash' }] },
  ]);
  assert.equal(pick, null);
});

test('auto uses OpenRouter alone when only that key exists', () => {
  const onlyOpenRouter = planOnlineAuto('chat', [{ provider: 'openrouter', models: openrouter }]);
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
