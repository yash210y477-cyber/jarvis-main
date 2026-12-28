import { API, TOKEN } from '../config';

export type Stats = { cpu: number; memory: number; storage: number };

// The local API only accepts state-changing calls that carry this token.
const auth = (): Record<string, string> => (TOKEN ? { 'X-Jarvis-Token': TOKEN } : {});

const post = async (path: string, body: unknown) => {
  const r = await fetch(`${API}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...auth() }, body: JSON.stringify(body) });
  if (r.status === 401) { window.location.replace(`${API}/login`); return { error: 'Please log in again.' }; }
  return r.json();
};

// ---- login: who is asking ----
export type Me = { username: string; name: string; authed: boolean; owner: boolean };

export async function getMe(): Promise<Me | null> {
  try {
    const r = await fetch(`${API}/auth/me`);
    if (r.status === 401) { window.location.replace(`${API}/login`); return null; }
    const d = await r.json();
    return { username: d.username ?? '', name: d.name ?? '', authed: !!d.authed, owner: !!d.owner };
  } catch { return null; }
}

export async function logoutJarvis(): Promise<void> {
  try { await fetch(`${API}/auth/logout`, { method: 'POST' }); } catch { /* go to the login page anyway */ }
  window.location.replace(`${API}/login`);
}

/** Is the JARVIS server awake? Free hosts sleep when idle. */
export async function pingServer(timeoutMs = 15000): Promise<boolean> {
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(`${API}/health`, { signal: ctrl.signal, cache: 'no-store' });
    return r.ok;
  } catch { return false; } finally { window.clearTimeout(timer); }
}

/** Keep the account's chat history and memory up to date for browser-side AI. */
export async function appendChat(messages: { role: string; text: string }[]): Promise<void> {
  try {
    await post('/chats/append', { messages });
  } catch { /* history is best effort; the chat itself already worked */ }
}

export async function changePassword(current: string, next: string) {
  try { return await post('/auth/password', { current, new: next }); }
  catch { return { success: false, error: 'Backend is not running.' }; }
}

// Main account and local use can speak through the server/PC speaker; member
// accounts use browser audio, so they never call the owner-only /voice/say.
let serverVoice = true;
export function setServerVoice(on: boolean) { serverVoice = on; }

// ---- generated pictures: shown in the chat, saved only when asked ----
export const imageSrc = (url: string) => (/^(https?:|data:|blob:)/i.test(url) ? url : `${API}${url}`);

/** Draw one keyless picture through the server. No AI key is used or sent. */
export async function drawPicture(prompt: string, signal?: AbortSignal): Promise<{ url?: string; error?: string }> {
  try {
    const r = await fetch(`${API}/images/draw`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...auth() },
      body: JSON.stringify({ prompt }),
      signal,
    });
    const d = await r.json().catch(() => ({}));
    const url = Array.isArray(d.images) ? d.images[0] : '';
    const detail = typeof d.detail === 'string' ? d.detail : typeof d.error === 'string' ? d.error : '';
    if (!r.ok || !d.success || !url) return { error: detail || 'Could not draw the picture.' };
    return { url };
  } catch (error: any) {
    if (error?.name === 'AbortError') throw error;
    return { error: 'Cannot reach the server to draw. Check your connection.' };
  }
}

// The Download button must not leave a second copy. It used to copy the file
// into Downloads/Jarvis through the API, so the same click made one file in the
// browser's Downloads and another one in Downloads/Jarvis. The button now hands
// the file to the browser, so there is exactly one copy, in Downloads.
function browserSave(href: string, name: string): string {
  const link = document.createElement('a');
  link.href = href;
  link.download = name || 'download';
  document.body.appendChild(link);
  link.click();
  link.remove();
  return 'Saved to your Downloads folder';
}

export async function saveImage(nameOrUrl: string): Promise<string> {
  // A picture may be a local file (/images/x.png), a data URL from an image
  // model, or a full URL; only a local cache name needs the backend.
  if (/^data:/i.test(nameOrUrl)) {
    return browserSave(nameOrUrl, 'jarvis-picture.png');
  }
  if (/^https?:/i.test(nameOrUrl)) {
    const name = decodeURIComponent((nameOrUrl.split('?')[0].split('/').pop() || 'image.png'));
    try {
      const r = await fetch(nameOrUrl);
      if (!r.ok) return 'Could not download that picture.';
      const url = URL.createObjectURL(await r.blob());
      const note = browserSave(url, name);
      window.setTimeout(() => URL.revokeObjectURL(url), 30000);
      return note;
    } catch { return 'Could not download that picture.'; }
  }
  return browserSave(`${API}/images/${encodeURIComponent(nameOrUrl)}`, nameOrUrl);
}

// ---- generated files: same idea, saved only when the button is pressed ----
export const fileHref = (path: string) => (/^https?:/i.test(path) ? path : `${API}/files/${path}`);

export async function saveFile(path: string): Promise<string> {
  return browserSave(fileHref(path), decodeURIComponent(path.split('/').pop() || 'file'));
}

/** Save code written in the chat as a file in Downloads (browser only, no server copy). */
export function saveTextFile(name: string, content: string): string {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' }));
  const note = browserSave(url, name);
  window.setTimeout(() => URL.revokeObjectURL(url), 30000);
  return note;
}

/** Message text without the image, file or code markup, for speaking aloud. */
export const plainText = (text: string) => text
  .replace(/```[\s\S]*?```/g, ' Code file ready to download. ')
  .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
  .replace(/\[file\]\S+/g, '')
  .replace(/\[ask\]/g, '')
  .replace(/\n{3,}/g, '\n\n')
  .trim();

// ---- past conversations, listed in the Memory panel ----
export type ChatSummary = { id: number; title: string; date: string; updated: string; messages: number; preview: string };
export type ChatLine = { role: string; text: string; time: string };

export async function getChats(): Promise<ChatSummary[] | null> {
  try { const r = await fetch(`${API}/chats`); const d = await r.json(); return d.success ? (d.chats ?? []) : null; }
  catch { return null; }
}

export async function getChat(id: number): Promise<ChatLine[] | null> {
  try { const r = await fetch(`${API}/chats/${id}`); const d = await r.json(); return d.success ? (d.messages ?? []) : null; }
  catch { return null; }
}

export async function deleteChat(id: number): Promise<boolean> {
  try {
    const r = await fetch(`${API}/chats/${id}`, { method: 'DELETE', headers: auth() });
    const d = await r.json();
    return !!d.success;
  } catch { return false; }
}

// ---- reply language: english, hinglish, or auto (match the user) ----
export type LanguageOption = { id: string; label: string };

export async function getLanguage(): Promise<{ mode: string; options: LanguageOption[] } | null> {
  try { const r = await fetch(`${API}/language`); const d = await r.json(); return d.success ? { mode: d.mode, options: d.options ?? [] } : null; }
  catch { return null; }
}

export async function setLanguage(mode: string) {
  try { return await post('/language', { mode }); } catch { return { success: false, error: 'Backend is not running.' }; }
}

// ---- the six voices offered in Settings ----
export type Voice = { id: string; name: string; gender: string; accent: string };

// The voice this page last saw as chosen; the browser audio and the browser
// voice fallback both use it.
let activeVoice = '';

export async function getVoices(): Promise<{ voices: Voice[]; current: string } | null> {
  try {
    const r = await fetch(`${API}/voice/options`);
    const d = await r.json();
    if (!d.success) return null;
    if (d.current) activeVoice = d.current;
    return { voices: d.voices ?? [], current: d.current ?? '' };
  } catch { return null; }
}

export async function setJarvisVoice(voice: string) {
  try {
    const d = await post('/voice/voice', { voice });
    if (d?.success) activeVoice = d.current ?? voice;
    return d;
  } catch { return { success: false, error: 'Backend is not running.' }; }
}

export async function previewVoice(voice: string) {
  // The server makes the sample in the picked voice, so it works on any
  // device; the PC speaker path is only a fallback.
  if (await playVoiceAudio('Hello. I am Jarvis, your personal assistant. This is how I sound.', voice)) {
    return { success: true, voice };
  }
  try { return await post('/voice/preview', { voice }); } catch { return { success: false, error: 'Backend is not running.' }; }
}
export async function launchApp(app: string): Promise<string> {
  try { const d = await post('/launch', { app }); return d.reply ?? d.error ?? `Opening ${app}.`; }
  catch { return `Couldn't open ${app}: backend at ${API} isn't responding.`; }
}
export async function getStats(): Promise<Stats | null> {
  try {
    const r = await fetch(`${API}/stats`, { cache: 'no-store' });
    if (!r.ok) return null;
    const d = await r.json();
    return typeof d?.cpu === 'number' ? d : null;
  } catch { return null; }
}

// ---- live web research: sources and page text for the AI to answer with ----
export type ResearchSource = { id: number; title: string; url: string; snippet?: string };
export type ResearchResult = {
  success: boolean; query?: string; sources?: ResearchSource[]; context?: string; citations?: string; error?: string;
};

export async function webResearch(query: string, signal?: AbortSignal): Promise<ResearchResult | null> {
  try {
    const r = await fetch(`${API}/research`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...auth() },
      body: JSON.stringify({ query }),
      signal,
      cache: 'no-store',
    });
    if (!r.ok) {
      const d = await r.json().catch(() => null);
      const detail = typeof d?.detail === 'string' ? d.detail : typeof d?.error === 'string' ? d.error : '';
      return { success: false, error: detail || `Web search failed (${r.status}).` };
    }
    return await r.json();
  } catch (error: any) {
    if (error?.name === 'AbortError') throw error;
    return null;
  }
}

// Is this account's own PC connected through the device agent?
export type DeviceStatus = { online: boolean; paused?: boolean; device: { name?: string; platform?: string }; connected_at: number | null };
export async function getDeviceStatus(): Promise<DeviceStatus | null> {
  try {
    const r = await fetch(`${API}/device/status`, { cache: 'no-store' });
    if (!r.ok) return null;
    const d = await r.json();
    return { online: !!d.online, paused: !!d.paused, device: d.device ?? {}, connected_at: d.connected_at ?? null };
  } catch { return null; }
}

/** Pause or resume this account's PC agent from the website. */
export async function setDevicePaused(paused: boolean) {
  try { return await post('/device/pause', { paused }); }
  catch { return { success: false, error: 'Backend is not running.' }; }
}

// One-click Windows installer: asks for JARVIS login, then starts the agent
// now and with every Windows login.
export async function downloadDeviceSetup(): Promise<boolean> {
  try {
    const r = await fetch(`${API}/device/installer.exe`, { cache: 'no-store' });
    if (!r.ok) return false;
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'JARVIS-Setup.exe';
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    return true;
  } catch { return false; }
}

// App, website and search commands run on the connected PC without using an AI model.
// A normal question returns handled false, so the chat asks the AI model as usual.
export type CommandResult = { handled: boolean; reply?: string; error?: boolean };
export async function runCommand(message: string): Promise<CommandResult | null> {
  try {
    const r = await fetch(`${API}/command`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...auth() },
      body: JSON.stringify({ message }),
    });
    if (!r.ok) return null;
    const d = await r.json();
    return { handled: !!d.handled, reply: String(d.reply || d.response || ''), error: !!d.error };
  } catch { return null; }
}

// ---- speaking: drives Mina's mouth through the engine hook ----
const faceSpeak = (on: boolean) => (window as any).__faceSpeak?.(on);
let token = 0, timer = 0;
let currentAudio: HTMLAudioElement | null = null;
function silenceAudio() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null; }
}
export function stopSpeaking() {
  token++;
  window.clearTimeout(timer);
  silenceAudio();
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  stopBackendVoice();
  faceSpeak(false);
}

// The server speaks a line in the voice picked in Settings; the page plays
// that MP3, so a public site needs no device agent for the chosen voice.
// If the server cannot make audio (for example a local PC with no voice
// engine), skip it for two minutes and use the browser voice. After that,
// try the server voice again so one short failure does not last all day.
let voiceAudioOffUntil = 0;

// Long replies are spoken as short lines. The first line starts playing
// while the next one is still being made, so the server never gets one
// slow request for the whole answer.
function speechChunks(text: string, limit = 220): string[] {
  const words = (part: string): string[] => {
    const out: string[] = []; let line = '';
    for (const w of part.split(/\s+/)) {
      if (line && (line.length + 1 + w.length) > limit) { out.push(line); line = w; }
      else line = line ? `${line} ${w}` : w;
    }
    if (line) out.push(line);
    return out;
  };
  const parts = text.split(/(?<=[.!?।])\s+/).flatMap((s) => s.length > limit ? words(s) : [s]).filter(Boolean);
  const out: string[] = []; let cur = '';
  for (const p of parts) {
    if (cur && (cur.length + 1 + p.length) > limit) { out.push(cur); cur = p; }
    else cur = cur ? `${cur} ${p}` : p;
  }
  if (cur) out.push(cur);
  return out.length ? out : [text];
}

async function playVoiceAudio(text: string, voice: string, t = token, set?: (on: boolean) => void): Promise<boolean> {
  if (Date.now() < voiceAudioOffUntil) return false;
  const chunks = speechChunks(text);
  const fetchLine = async (chunk: string): Promise<string | null> => {
    try {
      const r = await fetch(`${API}/voice/audio`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...auth() }, body: JSON.stringify({ text: chunk, voice }) });
      if (!r.ok || !(r.headers.get('content-type') || '').includes('audio')) return null;
      return URL.createObjectURL(await r.blob());
    } catch { return null; }
  };
  const first = await fetchLine(chunks[0]);
  if (!first) { voiceAudioOffUntil = Date.now() + 120000; return false; }
  if (t !== token) { URL.revokeObjectURL(first); return true; }
  // Start making line 2 while line 1 plays.
  let nextLine: Promise<string | null> | null = chunks.length > 1 ? fetchLine(chunks[1]) : null;
  const playLine = (url: string, index: number) => {
    if (t !== token) { URL.revokeObjectURL(url); return; }
    const audio = new Audio(url);
    currentAudio = audio;
    const clean = () => { if (currentAudio === audio) currentAudio = null; URL.revokeObjectURL(url); };
    audio.onended = () => {
      clean();
      if (index + 1 >= chunks.length) { set?.(false); return; }
      const making = nextLine || fetchLine(chunks[index + 1]);
      nextLine = index + 2 < chunks.length ? fetchLine(chunks[index + 2]) : null;
      making.then((next) => {
        if (!next) { voiceAudioOffUntil = Date.now() + 120000; set?.(false); return; }
        playLine(next, index + 1);
      });
    };
    audio.onerror = () => { clean(); voiceAudioOffUntil = Date.now() + 120000; set?.(false); };
    audio.play().catch(() => { clean(); set?.(false); });
  };
  playLine(first, 0);
  return true;
}

// Last resort: the browser voice, pitched by the accent of the picked voice.
function browserVoice(id: string): SpeechSynthesisVoice | null {
  if (!('speechSynthesis' in window)) return null;
  const list = speechSynthesis.getVoices();
  const lang = id === 'default' || !id ? 'en-US' : id.split('-').slice(0, 2).join('-');
  return list.find((v) => v.lang.toLowerCase() === lang.toLowerCase())
    ?? list.find((v) => v.lang.toLowerCase().startsWith('en'))
    ?? null;
}

export function say(text: string, voice: boolean, cb: (on: boolean) => void = () => {}) {
  const t = ++token; window.clearTimeout(timer);
  const set = (on: boolean) => { if (t !== token) return; faceSpeak(on); cb(on); };
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  silenceAudio();
  const line = text.replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, '').trim();
  if (!voice || !line) { set(true); timer = window.setTimeout(() => set(false), Math.min(8000, 800 + text.length * 50)); return; }
  // The confirmed voice lives in the backend engine; the browser audio and
  // the browser voice are fallbacks for when the PC speaker is not connected.
  set(true);
  (serverVoice ? sayOnBackend(line) : Promise.resolve(false)).then(async (ok) => {
    if (t !== token) return;
    if (ok) { set(false); return; }
    if (await playVoiceAudio(line, activeVoice, t, set)) return;
    if (t !== token) return;
    if ('speechSynthesis' in window) {
      const u = new SpeechSynthesisUtterance(line);
      const pick = browserVoice(activeVoice);
      if (pick) u.voice = pick;
      u.onend = () => set(false); u.onerror = () => set(false);
      speechSynthesis.speak(u);
    } else set(false);
  });
}

async function sayOnBackend(text: string): Promise<boolean> {
  try { const r = await fetch(`${API}/voice/say`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...auth() }, body: JSON.stringify({ text }) }); return r.ok; }
  catch { return false; }
}

function stopBackendVoice() {
  if (!serverVoice) return;
  fetch(`${API}/voice/stop`, { method: 'POST', headers: auth() }).catch(() => {});
}

// ---- memory: stored on the backend, shared with chat ----
export type MemoryFact = { key: string; value: string };
export type MemoryData = { notes: string[]; facts: MemoryFact[]; profile: Record<string, string> };

export async function getMemory(): Promise<MemoryData | null> {
  try {
    const r = await fetch(`${API}/memory`);
    const d = await r.json();
    return { notes: d.notes ?? [], facts: d.facts ?? [], profile: d.profile ?? {} };
  } catch { return null; }
}

export async function addMemoryNote(text: string): Promise<string[] | null> {
  try {
    const r = await fetch(`${API}/memory`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...auth() }, body: JSON.stringify({ text }) });
    const d = await r.json();
    return d.notes ?? null;
  } catch { return null; }
}

export async function deleteMemoryNote(index: number): Promise<string[] | null> {
  try {
    const r = await fetch(`${API}/memory/note/${index}`, { method: 'DELETE', headers: auth() });
    const d = await r.json();
    return d.notes ?? null;
  } catch { return null; }
}

export async function deleteMemoryFact(key: string): Promise<MemoryFact[] | null> {
  try {
    const r = await fetch(`${API}/memory/fact/${encodeURIComponent(key)}`, { method: 'DELETE', headers: auth() });
    const d = await r.json();
    return d.facts ?? null;
  } catch { return null; }
}
