import { validModelName } from './localDownload';
import { isRetiredStatus, planOnlineAutoCandidates, type AutoPick, type OnlineTask, type ProviderCatalog } from './onlineAuto';

// AI sources that run from the browser:
//  - Local: Ollama on the user's own computer (http://localhost:11434)
//  - Online: the user's own API key for Gemini, Groq or OpenRouter
//
// A key is kept in sessionStorage by default, or localStorage when the user
// ticks "Remember on this device". It is sent only to the provider, never to
// the JARVIS server, and it is never put in a URL, a log or an error message.

export type Source = 'local' | 'online';
export type ProviderId = 'gemini' | 'groq' | 'openrouter';
export type ChatTurn = { role: 'user' | 'assistant'; content: string };

const OLLAMA = 'http://localhost:11434';
const OLLAMA_KEEP_ALIVE = '5m';
// One model in memory, a small context and a few threads keep the PC cool.
// num_predict caps a long or runaway reply, so one answer cannot hang the PC.
const OLLAMA_OPTIONS = { num_ctx: 4096, num_thread: 4, num_predict: 512 };

export const LOCAL_MODEL_HINT = 'llama3.2:3b';

export type ProviderInfo = {
  id: ProviderId;
  name: string;
  keyUrl: string;
  keyLabel: string;
  steps: string[];
  freeNote: string;
};

export const PROVIDERS: ProviderInfo[] = [
  {
    id: 'gemini',
    name: 'Google Gemini',
    keyUrl: 'https://aistudio.google.com/app/apikey',
    keyLabel: 'Get a Gemini API key (free tier)',
    steps: [
      'Open Google AI Studio with the link above and sign in.',
      'Click "Create API key" and copy the key.',
      'Paste it here and press "Test key".',
    ],
    freeNote: 'Google offers a free tier. The model list does not say which models are free, so no model is marked free.',
  },
  {
    id: 'groq',
    name: 'Groq',
    keyUrl: 'https://console.groq.com/keys',
    keyLabel: 'Get a Groq API key (free tier)',
    steps: [
      'Open the Groq console with the link above and sign in.',
      'Click "Create API Key", copy the key (it starts with gsk_).',
      'Paste it here and press "Test key".',
    ],
    freeNote: 'Groq offers a free tier with limits. The model list does not say which models are free, so no model is marked free.',
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    keyUrl: 'https://openrouter.ai/keys',
    keyLabel: 'Get an OpenRouter API key',
    steps: [
      'Open OpenRouter with the link above and sign in.',
      'Click "Create Key", copy the key (it starts with sk-or-).',
      'Paste it here and press "Test key".',
    ],
    freeNote: 'A model is marked free only when OpenRouter\'s model list shows price 0 for input and output.',
  },
];

export const providerInfo = (id: ProviderId) => PROVIDERS.find((p) => p.id === id) ?? PROVIDERS[0];

export class AIError extends Error {
  hint: string;
  status?: number;
  constructor(message: string, hint = '', status?: number) {
    super(message);
    this.name = 'AIError';
    this.hint = hint;
    this.status = status;
  }
}

/** True when a provider says the model is retired or not found (HTTP 404). */
export const isRetiredModelError = (error: unknown): boolean =>
  error instanceof AIError && isRetiredStatus(error.status);

const keySlot = (p: ProviderId) => `jarvis_key_${p}`;

export function loadKey(p: ProviderId): { key: string; remember: boolean } {
  try {
    const session = sessionStorage.getItem(keySlot(p));
    if (session) return { key: session, remember: false };
    const saved = localStorage.getItem(keySlot(p));
    if (saved) return { key: saved, remember: true };
  } catch { /* storage blocked */ }
  return { key: '', remember: false };
}

export function saveKey(p: ProviderId, key: string, remember: boolean): void {
  removeKey(p);
  try {
    if (remember) localStorage.setItem(keySlot(p), key);
    else sessionStorage.setItem(keySlot(p), key);
  } catch { /* storage blocked: the key stays in this page only */ }
}

export function removeKey(p: ProviderId): void {
  try { sessionStorage.removeItem(keySlot(p)); localStorage.removeItem(keySlot(p)); } catch { /* ignore */ }
}

// -----------------------------
// LOCAL: OLLAMA IN THE BROWSER
// -----------------------------

function localUnreachable(): AIError {
  return new AIError(
    'Cannot reach Ollama at http://localhost:11434.',
    'Check these in order:\n' +
      '1. Not installed or not running: install Ollama and open the Ollama app.\n' +
      '2. Website blocked: run the OLLAMA_ORIGINS command below, then restart Ollama.\n' +
      '3. Browser local-network permission denied: open the site settings in your browser, allow "Local network access" for this site, then reload.',
  );
}

export async function localModels(signal?: AbortSignal): Promise<string[]> {
  let r: Response;
  try {
    r = await fetch(`${OLLAMA}/api/tags`, { signal });
  } catch (e) {
    if ((e as any)?.name === 'AbortError') throw e;
    throw localUnreachable();
  }
  if (r.status === 403) {
    throw new AIError(
      'Ollama refused this website (OLLAMA_ORIGINS).',
      'Run the OLLAMA_ORIGINS command for your system from the setup guide, restart Ollama, then press "Check connection".',
    );
  }
  if (!r.ok) throw new AIError(`Ollama answered with error ${r.status}.`, 'Restart Ollama and press "Check connection".');
  const d = await r.json();
  return ((d.models || []) as Array<{ name?: string; model?: string }>)
    .map((m) => (m.name || m.model || '').trim())
    .filter(Boolean);
}

export type PullProgress = { status: string; percent?: number };

// Download a model into Ollama from the browser. No command line is needed.
export async function pullLocalModel(
  model: string,
  onProgress: (progress: PullProgress) => void,
  signal?: AbortSignal,
): Promise<void> {
  const name = (model || '').trim();
  if (!validModelName(name)) {
    throw new AIError('Enter a valid model name, like llama3.2:3b.', 'Use letters, numbers, dot, colon, dash or slash only.');
  }
  let r: Response;
  try {
    r = await fetch(`${OLLAMA}/api/pull`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: name, stream: true }),
      signal,
    });
  } catch (e) {
    if ((e as any)?.name === 'AbortError') throw e;
    throw localUnreachable();
  }
  if (r.status === 403) {
    throw new AIError(
      'Ollama refused this website (OLLAMA_ORIGINS).',
      'Run the OLLAMA_ORIGINS command for your system from the setup guide, restart Ollama, then try again.',
    );
  }
  if (!r.ok) {
    const detail = (await r.text().catch(() => '')).slice(0, 180);
    throw new AIError(
      `Ollama could not download the model (error ${r.status}). ${detail}`.trim(),
      'Check the model name and your internet connection.',
    );
  }
  let done = false;
  let failed: AIError | null = null;
  await readLines(r, (line) => {
    let obj: any;
    try { obj = JSON.parse(line); } catch { return; }
    if (obj?.error) {
      failed = new AIError(`Ollama error: ${obj.error}`, 'Check the model name and try again.');
      return;
    }
    const status = String(obj?.status || '');
    const total = Number(obj?.total || 0);
    const completed = Number(obj?.completed || 0);
    const percent = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : undefined;
    if (status) onProgress({ status, percent });
    if (status === 'success') done = true;
  });
  if (failed) throw failed;
  if (!done) {
    throw new AIError('The model download stopped before it finished.', 'Try the download again.');
  }
}

export async function streamLocal(opts: {
  model: string;
  messages: ChatTurn[];
  system?: string;
  onDelta: (text: string) => void;
  signal: AbortSignal;
}): Promise<void> {
  const body = {
    model: opts.model,
    messages: [
      ...(opts.system ? [{ role: 'system', content: opts.system }] : []),
      ...opts.messages,
    ],
    stream: true,
    keep_alive: OLLAMA_KEEP_ALIVE,
    options: OLLAMA_OPTIONS,
  };
  let r: Response;
  try {
    r = await fetch(`${OLLAMA}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: opts.signal,
    });
  } catch (e) {
    if ((e as any)?.name === 'AbortError') throw e;
    throw localUnreachable();
  }
  if (r.status === 403) {
    throw new AIError(
      'Ollama refused this website (OLLAMA_ORIGINS).',
      'Run the OLLAMA_ORIGINS command for your system from the setup guide, restart Ollama, then try again.',
    );
  }
  if (r.status === 404) {
    throw new AIError(
      `Model "${opts.model}" is not installed in Ollama.`,
      `Use "Download model" in Models → Local (Ollama), or run: ollama pull ${opts.model}`,
    );
  }
  if (!r.ok) {
    const detail = (await r.text().catch(() => '')).slice(0, 180);
    throw new AIError(`Ollama answered with error ${r.status}. ${detail}`.trim(), 'Check the Ollama window for the reason.');
  }
  await readLines(r, (line) => {
    let obj: any;
    try { obj = JSON.parse(line); } catch { return; }
    if (obj?.error) throw new AIError(`Ollama error: ${obj.error}`);
    const piece = obj?.message?.content;
    if (piece) opts.onDelta(piece);
  });
}

// -----------------------------
// ONLINE: USER'S OWN API KEY
// -----------------------------

export type AIModel = { id: string; label: string; free?: boolean; image?: boolean };

// A provider error must never print the user's key, even if the reply echoes it.
const hideKey = (text: string, key: string) => (key ? text.split(key).join('***') : text);

async function providerError(r: Response, provider: ProviderId, key = ''): Promise<AIError> {
  let detail = '';
  let code = '';
  try {
    const j = await r.json();
    detail = hideKey(String(j?.error?.message || j?.message || ''), key).slice(0, 200);
    code = String(j?.error?.status || j?.error?.type || j?.error?.code || '');
  } catch { /* no JSON body */ }
  const name = providerInfo(provider).name;
  const fail = (message: string, hint = '') => new AIError(message, hint, r.status);
  if (r.status === 401 || r.status === 403 || /API_KEY_INVALID|API key not valid/i.test(detail + code)) {
    return fail(`Invalid API key for ${name}.`, 'Check that you pasted the full key and that it is still active on the provider site.');
  }
  if (r.status === 402) {
    return fail(`${name} says this key has no credits or quota left.`, 'Check billing or quota on the provider site, or use another provider.');
  }
  if (r.status === 429) {
    return fail(`${name} rate limit or quota reached.`, 'Wait a minute and try again, or check your plan limits. In Auto mode, JARVIS tries your next saved provider.');
  }
  if (r.status === 404) {
    return fail(`That model is not available for your ${name} key.`, 'Pick another model from the list, or press "Test key" to reload the models.');
  }
  if (r.status >= 500) {
    return fail(`${name} server error (${r.status}).`, 'The provider is having trouble. Try again later.');
  }
  return fail(`${name} refused the request (${r.status}). ${detail}`.trim());
}

function networkError(provider: ProviderId): AIError {
  return new AIError(
    `Network error: could not reach ${providerInfo(provider).name}.`,
    'Check your internet connection and whether a firewall or extension blocks the provider.',
    0,
  );
}

const GEMINI_BASE = 'https://generativelanguage.googleapis.com/v1beta';
const GROQ_BASE = 'https://api.groq.com/openai/v1';
const OPENROUTER_BASE = 'https://openrouter.ai/api/v1';

export async function listModels(provider: ProviderId, key: string, signal?: AbortSignal): Promise<AIModel[]> {
  const clean = (key || '').trim();
  if (!clean) throw new AIError('Add your API key first.', 'Online models stay disabled without a key.');
  let r: Response;
  try {
    if (provider === 'gemini') {
      r = await fetch(`${GEMINI_BASE}/models?pageSize=200`, { headers: { 'x-goog-api-key': clean }, signal, cache: 'no-store' });
    } else if (provider === 'groq') {
      r = await fetch(`${GROQ_BASE}/models`, { headers: { Authorization: `Bearer ${clean}` }, signal, cache: 'no-store' });
    } else {
      r = await fetch(`${OPENROUTER_BASE}/models`, { headers: { Authorization: `Bearer ${clean}` }, signal, cache: 'no-store' });
    }
  } catch (e) {
    if ((e as any)?.name === 'AbortError') throw e;
    throw networkError(provider);
  }
  if (!r.ok) throw await providerError(r, provider, clean);
  const d = await r.json().catch(() => ({}) as any);
  if (provider === 'gemini') {
    // Keep chat and image models; speech and tool-only models are not for chat.
    return ((d.models || []) as any[])
      .filter((m) => (m.supportedGenerationMethods || []).includes('generateContent'))
      .map((m) => {
        const id = String(m.name || '').replace(/^models\//, '');
        const image = /image|imagen|nano-banana/i.test(id);
        return { id, label: String(m.displayName || m.name || '').replace(/^models\//, ''), image: image || undefined };
      })
      // Preview coding-agent models such as antigravity refuse normal multi-turn chat.
      .filter((m) => m.id && (m.image || !/tts|transcrib|lyria|robotic|computer-use|deep-research|embed|antigravity/i.test(m.id)))
      .sort((a, b) => a.id.localeCompare(b.id));
  }
  if (provider === 'groq') {
    // Groq also lists speech and moderation models; keep chat models only.
    return ((d.data || []) as any[])
      .map((m) => ({ id: String(m.id || ''), label: String(m.id || '') }))
      .filter((m) => m.id && !/whisper|prompt-guard|orpheus|tts|guard/i.test(m.id))
      .sort((a, b) => a.id.localeCompare(b.id));
  }
  // OpenRouter gives pricing per model, so "free" is verified, not guessed.
  return ((d.data || []) as any[])
    .filter((m) => {
      const out = m?.architecture?.output_modalities;
      const outputs = Array.isArray(out) ? out : ['text'];
      return (outputs.includes('text') || outputs.includes('image'))
        && !/embed|lyria|tts|whisper|transcrib|audio|speech|guard|moderation/i.test(String(m.id || ''));
    })
    .map((m) => {
      const p = m.pricing || {};
      const free = Number(p.prompt) === 0 && Number(p.completion) === 0;
      const out = m?.architecture?.output_modalities;
      const image = Array.isArray(out) && out.includes('image');
      return { id: String(m.id || ''), label: String(m.name || m.id || ''), free, image: image || undefined };
    })
    .filter((m) => m.id)
    .sort((a, b) => Number(!!b.free) - Number(!!a.free) || a.id.localeCompare(b.id));
}

// -----------------------------
// AUTO: PICK PROVIDER + MODEL
// -----------------------------

// Short cache so Auto does not reload model lists on every message. Memory only.
const autoCache = new Map<ProviderId, { keyRef: string; at: number; models: AIModel[] }>();
const AUTO_CACHE_MS = 5 * 60 * 1000;

async function autoModels(provider: ProviderId, key: string, signal?: AbortSignal): Promise<AIModel[]> {
  const hit = autoCache.get(provider);
  if (hit && hit.keyRef === key && Date.now() - hit.at < AUTO_CACHE_MS) return hit.models;
  const models = await listModels(provider, key, signal);
  autoCache.set(provider, { keyRef: key, at: Date.now(), models });
  return models;
}

export type AutoCandidate = AutoPick & { key: string };
export type AutoChoice = { pick: AutoPick | null; key: string; error?: string; candidates: AutoCandidate[] };

/** Rank the providers and models for this task using the keys saved on this device. */
export async function resolveAutoPick(task: OnlineTask, signal?: AbortSignal): Promise<AutoChoice> {
  const keys: Partial<Record<ProviderId, string>> = {};
  for (const p of PROVIDERS) {
    const found = loadKey(p.id).key.trim();
    if (found) keys[p.id] = found;
  }
  const ready = PROVIDERS.map((p) => p.id).filter((id) => keys[id]);
  if (!ready.length) {
    return { pick: null, key: '', candidates: [], error: 'Add your own Groq, Gemini or OpenRouter API key first. Online models stay off without your own key.' };
  }

  const catalogs: ProviderCatalog[] = [];
  const errors: AIError[] = [];
  await Promise.all(ready.map(async (id) => {
    try {
      catalogs.push({ provider: id, models: await autoModels(id, keys[id] as string, signal) });
    } catch (e: any) {
      if (e?.name === 'AbortError') throw e;
      errors.push(e instanceof AIError ? e : new AIError(`Could not load ${providerInfo(id).name} models.`));
    }
  }));

  const candidates: AutoCandidate[] = planOnlineAutoCandidates(task, catalogs)
    .map((item) => ({ ...item, key: keys[item.provider] as string }))
    .filter((item) => !!item.key);
  const pick = candidates[0] ?? null;
  if (pick) return { pick, key: pick.key, candidates };

  if (task === 'image') {
    return { pick: null, key: '', candidates: [], error: errors[0] ? `${errors[0].message} ${errors[0].hint}`.trim() : 'No saved key has an image model.' };
  }
  const first = errors[0];
  return {
    pick: null,
    key: '',
    candidates: [],
    error: first
      ? [first.message, first.hint].filter(Boolean).join(' ')
      : 'Auto found no chat model in your saved keys. Press "Test key" in Models → Online (my API key).',
  };
}

/** Make one picture with the user's own key (Gemini or OpenRouter image model). */
export async function generateImageOnline(opts: {
  provider: ProviderId;
  key: string;
  model: string;
  prompt: string;
  signal: AbortSignal;
}): Promise<{ url: string }> {
  const key = (opts.key || '').trim();
  if (!key) throw new AIError('Add your own API key first.', 'Online models stay off without your own key.');
  const prompt = (opts.prompt || '').trim();
  if (!prompt) throw new AIError('Tell me what to draw.');

  if (opts.provider === 'gemini') {
    let r: Response;
    try {
      r = await fetch(`${GEMINI_BASE}/models/${encodeURIComponent(opts.model)}:generateContent`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key },
        body: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }] }] }),
        signal: opts.signal,
        cache: 'no-store',
      });
    } catch (e) {
      if ((e as any)?.name === 'AbortError') throw e;
      throw networkError(opts.provider);
    }
    if (!r.ok) throw await providerError(r, opts.provider, key);
    const d = await r.json().catch(() => ({}) as any);
    const parts = d?.candidates?.[0]?.content?.parts || [];
    for (const part of parts) {
      const data = part?.inlineData?.data || part?.inline_data?.data;
      if (data) {
        const mime = part?.inlineData?.mimeType || part?.inline_data?.mime_type || 'image/png';
        return { url: `data:${mime};base64,${data}` };
      }
    }
    const blocked = d?.promptFeedback?.blockReason;
    if (blocked) throw new AIError(`Gemini blocked this prompt (${blocked}).`, 'Try a different picture description.');
    const said = parts.map((p: any) => p?.text || '').join(' ').trim().slice(0, 160);
    throw new AIError(`Gemini did not return an image${said ? `: ${hideKey(said, key)}` : '.'}`, 'Try a simpler picture description.');
  }

  if (opts.provider === 'openrouter') {
    let r: Response;
    try {
      r = await fetch(`${OPENROUTER_BASE}/chat/completions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${key}`,
          'HTTP-Referer': window.location.origin,
          'X-Title': 'JARVIS',
        },
        body: JSON.stringify({ model: opts.model, messages: [{ role: 'user', content: prompt }], modalities: ['image', 'text'] }),
        signal: opts.signal,
        cache: 'no-store',
      });
    } catch (e) {
      if ((e as any)?.name === 'AbortError') throw e;
      throw networkError(opts.provider);
    }
    if (!r.ok) throw await providerError(r, opts.provider, key);
    const d = await r.json().catch(() => ({}) as any);
    const msg = d?.choices?.[0]?.message || {};
    let url = '';
    if (Array.isArray(msg.images)) {
      const first = msg.images[0];
      url = first?.image_url?.url || first?.url || (typeof first === 'string' ? first : '');
    }
    if (!url && Array.isArray(msg.content)) {
      for (const part of msg.content) {
        const found = part?.image_url?.url || part?.url;
        if (found) { url = found; break; }
      }
    }
    if (!url) {
      const said = typeof msg.content === 'string' ? msg.content.trim().slice(0, 160) : '';
      throw new AIError(`OpenRouter did not return an image${said ? `: ${hideKey(said, key)}` : '.'}`, 'Try a simpler picture description.');
    }
    return { url };
  }

  throw new AIError(`${providerInfo(opts.provider).name} cannot make pictures.`, 'Auto uses a Gemini or OpenRouter image model, or the built-in drawing.');
}

export async function streamOnline(opts: {
  provider: ProviderId;
  key: string;
  model: string;
  messages: ChatTurn[];
  system?: string;
  onDelta: (text: string) => void;
  signal: AbortSignal;
}): Promise<void> {
  const key = (opts.key || '').trim();
  if (!key) throw new AIError('Add your API key first.', 'Online models stay disabled without a key.');
  const history = opts.messages.map((m) => ({ role: m.role === 'assistant' ? 'assistant' : 'user', content: m.content }));

  if (opts.provider === 'gemini') {
    const url = `${GEMINI_BASE}/models/${encodeURIComponent(opts.model)}:streamGenerateContent?alt=sse`;
    const body: any = {
      contents: history.map((m) => ({ role: m.role === 'assistant' ? 'model' : 'user', parts: [{ text: m.content }] })),
      generationConfig: { maxOutputTokens: 4096 },
    };
    if (opts.system) body.systemInstruction = { parts: [{ text: opts.system }] };
    let r: Response;
    try {
      r = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key },
        body: JSON.stringify(body),
        signal: opts.signal,
        cache: 'no-store',
      });
    } catch (e) {
      if ((e as any)?.name === 'AbortError') throw e;
      throw networkError(opts.provider);
    }
    if (!r.ok) throw await providerError(r, opts.provider, key);
    await readSSE(r, (data) => {
      let obj: any;
      try { obj = JSON.parse(data); } catch { return; }
      if (obj?.error) throw new AIError(`Gemini error: ${hideKey(String(obj.error.message || ''), key).slice(0, 160)}`);
      const parts = obj?.candidates?.[0]?.content?.parts;
      const text = Array.isArray(parts) ? parts.map((p: any) => p?.text || '').join('') : '';
      if (text) opts.onDelta(text);
      const blocked = obj?.promptFeedback?.blockReason;
      if (blocked) throw new AIError(`Gemini blocked this prompt (${blocked}).`, 'Try a different question.');
      const stop = obj?.candidates?.[0]?.finishReason;
      if (typeof stop === 'string' && /SAFETY|BLOCKLIST|PROHIBITED|RECITATION|SPII/i.test(stop)) {
        throw new AIError(`Gemini blocked this reply (${stop}).`, 'Try asking in a different way.');
      }
    });
    return;
  }

  // Groq and OpenRouter use the OpenAI-compatible streaming format.
  const base = opts.provider === 'groq' ? GROQ_BASE : OPENROUTER_BASE;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${key}`,
  };
  if (opts.provider === 'openrouter') {
    headers['HTTP-Referer'] = window.location.origin;
    headers['X-Title'] = 'JARVIS';
  }
  const body = {
    model: opts.model,
    messages: [
      ...(opts.system ? [{ role: 'system', content: opts.system }] : []),
      ...history,
    ],
    stream: true,
    max_tokens: 4096,
  };
  let r: Response;
  try {
    r = await fetch(`${base}/chat/completions`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: opts.signal,
      cache: 'no-store',
    });
  } catch (e) {
    if ((e as any)?.name === 'AbortError') throw e;
    throw networkError(opts.provider);
  }
  if (!r.ok) throw await providerError(r, opts.provider, key);
  await readSSE(r, (data) => {
    if (data === '[DONE]') return;
    let obj: any;
    try { obj = JSON.parse(data); } catch { return; }
    if (obj?.error) throw new AIError(`${providerInfo(opts.provider).name} error: ${hideKey(String(obj.error.message || ''), key).slice(0, 160)}`);
    const choice = obj?.choices?.[0];
    const stop = choice?.finish_reason;
    if (stop === 'content_filter') {
      throw new AIError(`${providerInfo(opts.provider).name} blocked this reply (content filter).`, 'Try asking in a different way.');
    }
    const piece = choice?.delta?.content;
    if (typeof piece === 'string' && piece) opts.onDelta(piece);
  });
}

// -----------------------------
// STREAM HELPERS
// -----------------------------

async function readLines(r: Response, onLine: (line: string) => void): Promise<void> {
  const reader = r.body?.getReader();
  if (!reader) throw new AIError('This browser cannot read streamed replies.', 'Use a current Chrome, Edge or Firefox.');
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let index;
    while ((index = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);
      if (line) onLine(line);
    }
  }
  const tail = buffer.trim();
  if (tail) onLine(tail);
}

async function readSSE(r: Response, onData: (data: string) => void): Promise<void> {
  await readLines(r, (line) => {
    if (line.startsWith(':')) return; // comment/keep-alive line
    if (!line.startsWith('data:')) return;
    const data = line.slice(5).trim();
    if (data) onData(data);
  });
}
