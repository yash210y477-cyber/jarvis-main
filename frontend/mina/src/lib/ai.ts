import { validModelName } from './localDownload';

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

export const OLLAMA = 'http://localhost:11434';
export const OLLAMA_KEEP_ALIVE = '5m';
// One model in memory, a small context and a few threads keep the PC cool.
// num_predict caps a long or runaway reply, so one answer cannot hang the PC.
export const OLLAMA_OPTIONS = { num_ctx: 4096, num_thread: 4, num_predict: 512 };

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
  constructor(message: string, hint = '') {
    super(message);
    this.name = 'AIError';
    this.hint = hint;
  }
}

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

export type AIModel = { id: string; label: string; free?: boolean };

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
  if (r.status === 401 || r.status === 403 || /API_KEY_INVALID|API key not valid/i.test(detail + code)) {
    return new AIError(`Invalid API key for ${name}.`, 'Check that you pasted the full key and that it is still active on the provider site.');
  }
  if (r.status === 402) {
    return new AIError(`${name} says this key has no credits or quota left.`, 'Check billing or quota on the provider site, or use another provider.');
  }
  if (r.status === 429) {
    return new AIError(`${name} rate limit or quota reached.`, 'Wait a minute and try again, or check your plan limits. There is no automatic retry.');
  }
  if (r.status === 404) {
    return new AIError(`That model is not available for your ${name} key.`, 'Pick another model from the list, or press "Test key" to reload the models.');
  }
  if (r.status >= 500) {
    return new AIError(`${name} server error (${r.status}).`, 'The provider is having trouble. Try again later.');
  }
  return new AIError(`${name} refused the request (${r.status}). ${detail}`.trim());
}

function networkError(provider: ProviderId): AIError {
  return new AIError(
    `Network error: could not reach ${providerInfo(provider).name}.`,
    'Check your internet connection and whether a firewall or extension blocks the provider. Nothing was retried.',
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
    return ((d.models || []) as any[])
      .filter((m) => (m.supportedGenerationMethods || []).includes('generateContent'))
      .map((m) => ({ id: String(m.name || '').replace(/^models\//, ''), label: String(m.displayName || m.name || '').replace(/^models\//, '') }))
      .filter((m) => m.id)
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
      return (!Array.isArray(out) || out.includes('text')) && !/embed/i.test(String(m.id || ''));
    })
    .map((m) => {
      const p = m.pricing || {};
      const free = Number(p.prompt) === 0 && Number(p.completion) === 0;
      return { id: String(m.id || ''), label: String(m.name || m.id || ''), free };
    })
    .filter((m) => m.id)
    .sort((a, b) => Number(!!b.free) - Number(!!a.free) || a.id.localeCompare(b.id));
}

export async function testKey(provider: ProviderId, key: string): Promise<number> {
  const models = await listModels(provider, key);
  if (!models.length) throw new AIError(`${providerInfo(provider).name} accepted the key but returned no models.`);
  return models.length;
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
      generationConfig: { maxOutputTokens: 2048 },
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
    max_tokens: 2048,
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
    const piece = obj?.choices?.[0]?.delta?.content;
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
