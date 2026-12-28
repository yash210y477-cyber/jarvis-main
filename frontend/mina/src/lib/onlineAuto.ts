import type { AIModel, ProviderId } from './ai';

/** The "Auto" choice in Online mode: JARVIS picks the provider and model. */
export const AUTO_MODEL = '__auto__';

export type OnlineTask = 'image' | 'code' | 'reason' | 'chat';

export const TASK_LABELS: Record<OnlineTask, string> = {
  image: 'picture',
  code: 'coding',
  reason: 'reasoning',
  chat: 'chat',
};

export type AutoPick = { provider: ProviderId; model: string; task: OnlineTask; why: string };

/** HTTP 404 means the model is retired or not found, so Auto can try the next pick. */
export const isRetiredStatus = (status?: number): boolean => status === 404;

/**
 * Provider problems where Auto should switch to the next saved provider:
 * bad key (401/403), no credit (402), rate limit (429), server error (5xx) or network error (0).
 */
export const isProviderDownStatus = (status?: number): boolean =>
  status === 0 || status === 401 || status === 402 || status === 403 || status === 429 || (typeof status === 'number' && status >= 500);

/**
 * Pick the next Auto candidate after a failure.
 * A retired model (404) moves to the next model. A provider problem moves to the next provider.
 * Returns -1 when there is no useful next pick.
 */
export function nextAutoCandidate(
  candidates: Array<{ provider: ProviderId }>,
  index: number,
  status?: number,
): number {
  if (status === 404) return index + 1 < candidates.length ? index + 1 : -1;
  if (isProviderDownStatus(status)) {
    const provider = candidates[index]?.provider;
    for (let i = index + 1; i < candidates.length; i += 1) {
      if (candidates[i].provider !== provider) return i;
    }
  }
  return -1;
}
export type ProviderCatalog = { provider: ProviderId; models: AIModel[] };

// Models that never answer normal chat (speech, embeddings, guards, images...).
const NOT_CHAT = /embed|image|imagen|nano-banana|tts|transcrib|lyria|audio|speech|whisper|guard|moderation|robotic|computer-use|deep-research/i;

// Provider priority for Auto: OpenRouter first, then Groq, then Google Gemini.
// If a provider has no saved key, the next one in this order is used.
const PROVIDER_ORDER: Record<OnlineTask, ProviderId[]> = {
  chat: ['openrouter', 'groq', 'gemini'],
  code: ['openrouter', 'groq', 'gemini'],
  reason: ['openrouter', 'groq', 'gemini'],
  image: ['openrouter', 'groq', 'gemini'],
};

// The provider base is high enough to keep the priority order above model bonuses.
const PROVIDER_BASE: Record<OnlineTask, Record<ProviderId, number>> = {
  chat: { openrouter: 40, groq: 30, gemini: 26 },
  code: { openrouter: 40, groq: 28, gemini: 24 },
  reason: { openrouter: 40, groq: 28, gemini: 24 },
  image: { openrouter: 40, groq: 0, gemini: 30 },
};

// Known good models, best first. A model that exists in the provider list wins.
const PREFERRED: Record<ProviderId, Partial<Record<OnlineTask, string[]>>> = {
  groq: {
    chat: ['openai/gpt-oss-20b', 'llama-3.1-8b-instant', 'llama-3.3-70b-versatile'],
    code: ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b', 'openai/gpt-oss-20b', 'llama-3.3-70b-versatile'],
    reason: ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b', 'llama-3.3-70b-versatile'],
  },
  gemini: {
    // Gemini lists some retired models (for example gemini-2.5-pro) that return 404
    // for new keys, so prefer models that still answer normal chat.
    chat: ['gemini-2.5-flash', 'gemini-3.5-flash', 'gemini-flash-latest', 'gemini-flash-lite-latest'],
    code: ['gemini-2.5-flash', 'gemini-3.5-flash', 'gemini-flash-latest'],
    reason: ['gemini-2.5-flash', 'gemini-3.5-flash', 'gemini-flash-latest'],
    image: ['gemini-2.5-flash-image', 'gemini-3.1-flash-image', 'gemini-3-pro-image', 'gemini-3.1-flash-lite-image', 'gemini-2.5-flash-image-preview'],
  },
  openrouter: {
    chat: ['openrouter/free', 'google/gemma-4-31b-it:free', 'z-ai/glm-5.3:free'],
    code: ['openrouter/free', 'z-ai/glm-5.3:free', 'google/gemma-4-31b-it:free'],
    reason: ['openrouter/free', 'z-ai/glm-5.3:free'],
    image: ['google/gemini-2.5-flash-image', 'google/gemini-3.1-flash-image', 'google/gemini-nano-banana-3', 'google/gemini-3-pro-image'],
  },
};

/** Guess the kind of task from the user's words. Pictures are handled before this. */
export function detectOnlineTask(text: string): Exclude<OnlineTask, 'image'> {
  const t = (text || '').toLowerCase();
  if (/\b(code|coding|program|script|function|debug|bug|error|python|javascript|typescript|react|sql|html|css|api|algorithm|regex|compile|class|leetcode|refactor|component|backend|frontend|game|website|webpage|py|js)\b/.test(t)) {
    return 'code';
  }
  if (/\d+\s*[+\-*/^%]\s*\d+|\b(calculate|solve|equation|math|derivative|integral|probability|logic|reason|proof|explain|essay|compare|plan|why|how many|sum of|average|difference between)\b/.test(t)) {
    return 'reason';
  }
  return 'chat';
}

function taskScore(task: OnlineTask, provider: ProviderId, model: AIModel): number {
  const id = model.id;
  const low = id.toLowerCase();
  let score = PROVIDER_BASE[task][provider];

  const prefs = PREFERRED[provider]?.[task] || [];
  const at = prefs.indexOf(id);
  if (at >= 0) score += 100 - at * 2;

  if (task === 'image') {
    if (/flash-image|flash-lite-image/i.test(id)) score += 10;
    if (/preview/i.test(id)) score -= 2;
    return score;
  }

  if (model.free) score += 8;
  if (/preview/i.test(id)) score -= 2;
  if (task === 'chat' && /(flash|instant|8b|7b|20b|mini|small|lite|air)/i.test(low)) score += 5;
  if (task === 'code' && /(coder|code|deepseek|qwen|gpt-oss|kimi|devstral|70b|120b|sonnet)/i.test(low)) score += 8;
  if (task === 'reason' && /(pro|reason|r1|thinking|o3|o4|120b|70b|deepseek|max|sonnet|opus|ultra|qwen3)/i.test(low)) score += 8;
  return score;
}

function why(task: OnlineTask, model: AIModel): string {
  if (task === 'image') return 'image model';
  if (model.free) return 'free model';
  if (task === 'code') return 'coding';
  if (task === 'reason') return 'reasoning';
  return 'fast chat';
}

/**
 * Rank every usable provider and model for the task, best first.
 * Auto tries the first pick, and moves to the next one if a model is retired (404)
 * or its provider fails (bad key, no credit, rate limit, server or network error).
 */
export function planOnlineAutoCandidates(task: OnlineTask, catalogs: ProviderCatalog[]): AutoPick[] {
  const ranked: Array<{ pick: AutoPick; score: number; order: number }> = [];
  const providers = PROVIDER_ORDER[task];

  for (let order = 0; order < providers.length; order += 1) {
    const provider = providers[order];
    const catalog = catalogs.find((item) => item.provider === provider);
    if (!catalog) continue;

    for (const model of catalog.models) {
      const id = model.id;
      if (!id) continue;
      if (task === 'image') {
        if (!model.image || /:batch/i.test(id)) continue;
      } else {
        if (model.image || NOT_CHAT.test(id)) continue;
      }

      ranked.push({
        pick: { provider, model: id, task, why: why(task, model) },
        score: taskScore(task, provider, model),
        order,
      });
    }
  }

  ranked.sort((a, b) => b.score - a.score || a.order - b.order || a.pick.model.localeCompare(b.pick.model));
  return ranked.map((item) => item.pick);
}

/**
 * Pick one provider and model for the task from the providers with a saved key.
 * Returns null when no usable model exists (the app then falls back clearly).
 */
export function planOnlineAuto(task: OnlineTask, catalogs: ProviderCatalog[]): AutoPick | null {
  return planOnlineAutoCandidates(task, catalogs)[0] ?? null;
}

// Words that ask for facts from the live web, so the server searches first.
const WEB_ASK = /\b(search the web|web search|google it|look up|find out|research on|research about|do research|search karo|dhundo|khoj|latest news|current status|what is happening|what's happening|batao detail|detail me batao|ke baare me batao|ke bare me batao|with sources)\b/i;
const WEB_FRESH = /\b(latest|news|today|tonight|yesterday|current|currently|recent|recently|this (week|month|year)|20(2[4-9]|3\d)|price|prices|cost|how much|who won|score|weather|forecast|trending|update|updates|release date|launch date|stock price|result|results|compare|comparison|versus|vs|trend|statistics)\b/i;

/** True when the message asks for current facts from the web. */
export function needsWebResearch(text: string): boolean {
  const t = (text || '').trim();
  if (t.length < 3) return false;
  if (WEB_ASK.test(t)) return true;
  return WEB_FRESH.test(t) && t.split(/\s+/).length >= 3;
}
