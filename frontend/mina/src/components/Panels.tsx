import { useEffect, useState, type ReactNode } from 'react';
import { usePolling } from '../lib/usePolling';
import { Brain, Trash2, Check } from 'lucide-react';
import { FadeIn } from './ui';
import { useJarvis } from '../state';
import AIPanel from './AIPanel';

import { API } from '../config';
import { getMemory, addMemoryNote, deleteMemoryNote, deleteMemoryFact, getVoices, getLanguage, getChats, getChat, deleteChat, setJarvisVoice, setLanguage, previewVoice, changePassword, getDeviceStatus, setDevicePaused, downloadDeviceSetup, type ChatSummary, type LanguageOption, type MemoryFact, type Voice, type DeviceStatus } from '../lib/jarvis';

const Head = ({ children }: { children: ReactNode }) => (
  <FadeIn><h2 className="hero-heading font-black uppercase leading-none tracking-tight text-center mb-10 sm:mb-14" style={{ fontSize: 'clamp(3rem, 12vw, 160px)' }}>{children}</h2></FadeIn>
);
const box = 'max-w-3xl mx-auto rounded-[32px] sm:rounded-[40px] border-2 border-[#D7E2EA]/40 p-5 sm:p-6 text-[#D7E2EA]';
const ghost = 'rounded-full border-2 border-[#D7E2EA] text-[#D7E2EA] font-medium uppercase tracking-widest px-6 py-2 text-sm hover:bg-[#D7E2EA]/10 transition-colors bg-transparent cursor-pointer';

function Memory() {
  const [notes, setNotes] = useState<string[]>([]);
  const [facts, setFacts] = useState<MemoryFact[]>([]);
  const [profile, setProfile] = useState<Record<string, string>>({});
  const [offline, setOffline] = useState(false);
  const [t, setT] = useState('');
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [openingChat, setOpeningChat] = useState(0);
  const [shownChat, setShownChat] = useState(0);
  const [chatNote, setChatNote] = useState('');
  const { openConversation, streaming } = useJarvis();

  const load = async () => {
    const m = await getMemory();
    const c = await getChats();
    if (c) setChats(c);
    if (!m) { setOffline(true); return; }
    setOffline(false); setNotes(m.notes); setFacts(m.facts); setProfile(m.profile ?? {});
  };
  usePolling(load);

  // Old conversations open in the main chat box above, not as a plain text list.
  const open = async (id: number) => {
    if (openingChat) return;
    if (streaming) { setChatNote('Wait for the current reply to finish, then open the chat.'); return; }
    setOpeningChat(id);
    setChatNote('');
    const messages = await getChat(id);
    setOpeningChat(0);
    if (!messages || !messages.length) { setChatNote('Could not load this chat. Try again.'); return; }
    openConversation(messages);
    setShownChat(id);
    window.requestAnimationFrame(() => document.getElementById('chat')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  const add = async () => {
    const text = t.trim(); if (!text) return;
    setT('');
    const next = await addMemoryNote(text);
    if (next) { setNotes(next); setOffline(false); } else setOffline(true);
  };
  // Deleting a saved conversation removes it from the list for good.
  const forgetChat = async (id: number) => {
    const gone = await deleteChat(id);
    if (!gone) return;
    setChats((current) => current.filter((c) => c.id !== id));
    if (shownChat === id) setShownChat(0);
    if (openingChat === id) setOpeningChat(0);
  };
  const forgetNote = async (i: number) => { const next = await deleteMemoryNote(i); if (next) setNotes(next); else load(); };
  const forgetFact = async (key: string) => { const next = await deleteMemoryFact(key); if (next) setFacts(next); else load(); };

  return (
    <div id="memory" className="mb-24 sm:mb-32">
      <Head>Memory</Head>
      <div className={box}>
        <div className="flex gap-3 mb-4">
          <input value={t} aria-label="New memory note" onChange={(e) => setT(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') add(); }} placeholder="Tell Jarvis something to remember, then press Enter..." className="flex-1 min-w-0 bg-[#D7E2EA]/10 rounded-full px-5 py-3 outline-none placeholder:text-[#D7E2EA]/70" />
          <button type="button" onClick={() => { void load(); }} className="rounded-full border-2 border-[#D7E2EA]/60 px-4 py-2 text-[11px] uppercase tracking-widest bg-transparent cursor-pointer hover:bg-[#D7E2EA]/10">Refresh</button>
        </div>

        {offline && <p className="font-light opacity-70 mb-3">Backend not reachable — memory needs it running.</p>}

        {Object.values(profile).some((value) => String(value || '').trim()) && (
          <p className="font-medium uppercase tracking-widest text-xs opacity-70 mb-2">Saved profile</p>
        )}
        {Object.entries(profile).filter(([, value]) => String(value || '').trim()).map(([key, value]) => (
          <div key={key} className="flex justify-between items-center gap-3 py-3 border-t border-[#D7E2EA]/15 font-light">
            <span><span className="opacity-60">{key.replace(/_/g, ' ')}:</span> {value}</span>
            <button aria-label={`Forget ${key}`} onClick={() => forgetFact(key)} className="inline-flex items-center justify-center min-w-[44px] min-h-[44px] p-2 bg-transparent border-0 text-[#D7E2EA] cursor-pointer hover:opacity-70"><Trash2 size={16} /></button>
          </div>
        ))}
        {facts.length > 0 && (
          <p className="font-medium uppercase tracking-widest text-xs opacity-70 mb-2">Learned in chat</p>
        )}
        {facts.map((f) => (
          <div key={f.key} className="flex justify-between items-center gap-3 py-3 border-t border-[#D7E2EA]/15 font-light">
            <span><span className="opacity-60">{f.key.replace(/_/g, ' ')}:</span> {f.value}</span>
            <button aria-label={`Forget ${f.key}`} onClick={() => forgetFact(f.key)} className="inline-flex items-center justify-center min-w-[44px] min-h-[44px] p-2 bg-transparent border-0 text-[#D7E2EA] cursor-pointer hover:opacity-70"><Trash2 size={16} /></button>
          </div>
        ))}

        {notes.length === 0 && facts.length === 0 && !Object.values(profile).some((value) => String(value || '').trim()) && <p className="font-light opacity-60 flex items-center gap-2"><Brain size={16} /> Nothing remembered yet.</p>}
        {notes.map((n, i) => (
          <div key={i} className="flex justify-between items-center gap-3 py-3 border-t border-[#D7E2EA]/15 font-light">
            <span>{n}</span><button aria-label="Forget" onClick={() => forgetNote(i)} className="inline-flex items-center justify-center min-w-[44px] min-h-[44px] p-2 bg-transparent border-0 text-[#D7E2EA] cursor-pointer hover:opacity-70"><Trash2 size={16} /></button>
          </div>
        ))}

        <div className="mt-6">
          <p className="font-medium uppercase tracking-widest text-xs opacity-70 mb-1">Past chats</p>
          <p className="text-[11px] opacity-60 font-light mb-2">Click a chat to open it in the chat box above.</p>
          {chatNote && <p role="status" className="text-[11px] opacity-80 mb-2">{chatNote}</p>}
          {chats.length === 0 && <p className="font-light opacity-60">No earlier conversations yet.</p>}
          {chats.map((c) => (
            <div key={c.id} className="border-t border-[#D7E2EA]/15">
              <div className="flex items-center gap-2">
                <button onClick={() => void open(c.id)} aria-label={`Open chat ${c.title}`} className={`flex-1 min-w-0 flex justify-between items-center gap-3 py-3 bg-transparent border-0 text-left font-light cursor-pointer hover:opacity-70 ${shownChat === c.id ? 'text-[#D9963A]' : ''}`}>
                  <span className="break-words"><span className="opacity-60">{c.date} — </span>{c.title}</span>
                  <span className="text-xs opacity-50 shrink-0">{openingChat === c.id ? 'Opening…' : `${c.messages} msgs`}</span>
                </button>
                <button aria-label={`Delete chat ${c.title}`} onClick={() => void forgetChat(c.id)} className="inline-flex items-center justify-center min-w-[44px] min-h-[44px] p-2 bg-transparent border-0 text-[#D7E2EA] cursor-pointer hover:opacity-70 shrink-0"><Trash2 size={16} /></button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function Models() {
  const { model } = useJarvis();
  return (
    <div id="models" className="mb-24 sm:mb-32">
      <Head>Models</Head>
      <div className={box + ' flex flex-col gap-4'}>
        <div className="flex flex-col gap-2 text-center">
          <p className="font-light"><Check size={14} className="inline mr-2" />Current: <b>{model}</b></p>
          <p className="font-light opacity-75 text-sm leading-relaxed">
            Pick <b>Local (Ollama)</b> to run a model on your own computer, or <b>Online (my API key)</b> to use your own
            Gemini, Groq or OpenRouter key. Change it here. JARVIS never switches on its own.
          </p>
        </div>
        <AIPanel />
      </div>
    </div>
  );
}

const REPLY_LANGUAGES: LanguageOption[] = [
  { id: 'auto', label: "Auto (match the user's language)" },
  { id: 'english', label: 'English' },
  { id: 'hinglish', label: 'Hinglish' },
];

function DeviceAgent() {
  const { username } = useJarvis();
  const [status, setStatus] = useState<DeviceStatus | null>(null);
  const [copied, setCopied] = useState(false);
  const [setupNote, setSetupNote] = useState('');
  const [pauseBusy, setPauseBusy] = useState(false);
  const [pauseNote, setPauseNote] = useState('');
  const load = async () => setStatus(await getDeviceStatus());
  const togglePause = async () => {
    if (pauseBusy) return;
    setPauseBusy(true);
    const next = !status?.paused;
    const d = await setDevicePaused(next);
    setPauseBusy(false);
    setPauseNote(d?.success
      ? (next ? 'Agent paused. It will stay paused until you resume it here.' : 'Agent resumed. It will reconnect in a few seconds.')
      : (d?.error || 'Could not change the agent state.'));
    if (d?.success) window.setTimeout(() => { void load(); }, 1500);
  };
  usePolling(load);
  useEffect(() => {
    if (status?.online) return;
    const timer = window.setInterval(() => { void load(); }, 8000);
    return () => window.clearInterval(timer);
  }, [status?.online]);
  const origin = (API || window.location.origin).replace(/\/$/, '');
  const user = username || '<your username>';
  const command = `.\\.venv\\Scripts\\python.exe device_agent.py --server ${origin} --username ${user} --password <your password>`;
  const copy = async () => {
    try { await navigator.clipboard.writeText(command); setCopied(true); window.setTimeout(() => setCopied(false), 2000); }
    catch { setCopied(false); }
  };
  const setup = async () => {
    const ok = await downloadDeviceSetup();
    setSetupNote(ok
      ? 'Installer downloaded. Open JARVIS-Setup.exe on this Windows PC, press Yes on the Windows prompt, and enter this server URL, your username and password. It starts the agent now and with every Windows login.'
      : 'Could not make the setup file. Use the command below.');
  };
  const online = !!status?.online;
  const paused = !!status?.paused;
  return (
    <div className="flex flex-col gap-2 font-medium uppercase tracking-widest text-sm sm:text-base border-t border-[#D7E2EA]/15 pt-4">
      Connect your PC
      <span className="text-[11px] normal-case tracking-normal opacity-75">
        Apps and PC stats run on your own Windows PC. Start the device agent on your PC to connect it.
        The Device Agent works on Windows only. macOS and Linux are not supported yet.
      </span>
      {/Android|iPhone|iPad|iPod|Mobile/i.test(typeof navigator === 'undefined' ? '' : navigator.userAgent) && (
        <span className="text-[11px] normal-case tracking-normal rounded-2xl border border-[#D9963A]/40 bg-[#D9963A]/10 p-3 opacity-90">
          On this phone or tablet, PC features (opening or closing apps, PC stats, volume, screen and PC speaker) do not work. Chat, web search, memory and pictures work here. Use a Windows PC for PC control.
        </span>
      )}
      <span className="text-[11px] normal-case tracking-normal flex items-center gap-2">
        <span className="inline-block w-2 h-2 rounded-full" style={{ background: online ? '#4ADE80' : paused ? '#FBBF24' : '#F87171' }} />
        {status === null ? 'Checking device status…' : online ? `Device online${status.device?.name ? `: ${status.device.name}` : ''}` : paused ? 'Agent paused' : 'Device offline'}
      </span>
      <div className="flex flex-wrap gap-3 items-center">
        <button type="button" className={ghost + ' !border-[#A8651F]'} onClick={() => { void setup(); }}>Allow and set up this PC</button>
        {(online || paused) && (
          <button type="button" className={ghost} disabled={pauseBusy} onClick={() => { void togglePause(); }}>
            {paused ? 'Resume agent' : 'Pause agent'}
          </button>
        )}
      </div>
      {pauseNote && <span className="text-[11px] normal-case tracking-normal opacity-75">{pauseNote}</span>}
      {setupNote && <span className="text-[11px] normal-case tracking-normal opacity-75">{setupNote}</span>}
      <div className="flex flex-wrap gap-3 items-center">
        <code className="flex-1 min-w-0 break-all bg-[#D7E2EA]/10 rounded-2xl px-4 py-2 text-[11px] normal-case tracking-normal">{command}</code>
        <button type="button" className={ghost} onClick={copy}>{copied ? 'Copied' : 'Copy command'}</button>
      </div>
      <span className="text-[11px] normal-case tracking-normal opacity-60">
        Run this in the backend folder (JARVIS venv) and keep the window open. The main account can also use the server JARVIS_PASSWORD.
      </span>
    </div>
  );
}

function SettingsPanel() {
  const { voiceReplies, setVoiceReplies, authed, owner, replyLanguage, chooseReplyLanguage } = useJarvis();
  const [curPass, setCurPass] = useState('');
  const [newPass, setNewPass] = useState('');
  const [passNote, setPassNote] = useState('');
  const [passBusy, setPassBusy] = useState(false);
  const savePassword = async () => {
    if (passBusy) return;
    setPassBusy(true);
    const d = await changePassword(curPass, newPass);
    setPassBusy(false);
    if (d?.success) { setCurPass(''); setNewPass(''); setPassNote('Password changed. Other devices are signed out.'); }
    else setPassNote(d?.error || 'Could not change the password.');
  };
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voice, setVoice] = useState('');
  const [inUse, setInUse] = useState('');
  const [note, setNote] = useState('');
  const [languages, setLanguages] = useState<LanguageOption[]>(REPLY_LANGUAGES);
  const [mode, setMode] = useState(replyLanguage);
  const [langNote, setLangNote] = useState('');

  useEffect(() => {
    getVoices().then((d) => { if (d) { setVoices(d.voices); setVoice(d.current); setInUse(d.current); } });
    getLanguage().then((d) => {
      if (!d || !d.options.length) return;
      const saved: 'auto' | 'english' | 'hinglish' = d.mode === 'english' || d.mode === 'hinglish' ? d.mode : 'auto';
      setLanguages(d.options);
      setMode(saved);
      chooseReplyLanguage(saved);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chooseLanguage = async (id: string) => {
    const next: 'auto' | 'english' | 'hinglish' = id === 'english' ? 'english' : id === 'hinglish' ? 'hinglish' : 'auto';
    // Browser chat reads this right away; the server copy is for the server brain.
    chooseReplyLanguage(next);
    setMode(next);
    const label = languages.find((l) => l.id === next)?.label ?? next;
    const d = await setLanguage(next);
    setLangNote(d?.success
      ? `Replies will be in ${label}.`
      : `Saved in this browser. ${d?.error ?? 'The server copy could not be saved.'}`);
  };

  const label = (id: string) => {
    const v = voices.find((item) => item.id === id);
    if (!v) return id;
    return v.gender ? `${v.name} (${v.gender}, ${v.accent})` : `${v.name} (${v.accent})`;
  };

  // Choosing is free; Confirm is what the assistant actually uses.
  const pick = (id: string) => {
    setVoice(id);
    setNote(id === inUse ? 'Already in use.' : 'Selected — press Confirm to use this voice.');
  };

  const confirm = async () => {
    const d = await setJarvisVoice(voice);

    if (d?.success) {
      setInUse(d.current ?? voice);
      setNote(`Voice confirmed: ${label(d.current ?? voice)}`);
    } else {
      setNote(d?.error ?? 'Could not switch the voice.');
    }
  };

  const preview = async () => {
    setNote('Playing…');
    const d = await previewVoice(voice);
    setNote(d?.success ? 'That was the selected voice. Press Confirm to keep it.' : d?.error ?? 'Preview failed.');
  };

  return (
    <div id="settings">
      <Head>Settings</Head>
      <div className={box + ' flex flex-col gap-4'}>
        <label className="flex flex-col gap-2 font-medium uppercase tracking-widest text-sm sm:text-base">
          Reply language
          <div className="flex flex-wrap gap-3 items-center">
            <select value={mode} onChange={(e) => chooseLanguage(e.target.value)} className="bg-[#0C0C0C] border border-[#D7E2EA]/40 rounded-full px-4 py-2 text-sm cursor-pointer">
              {languages.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
            {langNote && <span className="text-[11px] normal-case tracking-normal opacity-70">{langNote}</span>}
          </div>
        </label>
        <label className="flex justify-between items-center gap-4 cursor-pointer font-medium uppercase tracking-widest text-sm sm:text-base">
          Spoken replies
          <input type="checkbox" checked={voiceReplies} onChange={(e) => setVoiceReplies(e.target.checked)} className="w-5 h-5 accent-[#A8651F]" />
        </label>
        {voices.length > 0 && (
          <label className="flex flex-col gap-2 font-medium uppercase tracking-widest text-sm sm:text-base">
            Voice
            <div className="flex flex-wrap gap-3 items-center">
              <select value={voice} onChange={(e) => pick(e.target.value)} className="bg-[#0C0C0C] border border-[#D7E2EA]/40 rounded-full px-4 py-2 text-sm cursor-pointer">
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>{v.gender ? `${v.name} — ${v.gender}, ${v.accent}` : `${v.name} — ${v.accent}`}</option>
                ))}
              </select>
              <button className={ghost} onClick={preview}>Preview voice</button>
              <button className={ghost + ' !border-[#A8651F]'} onClick={confirm}>Confirm</button>
            </div>
            {inUse && <span className="text-[11px] normal-case tracking-normal opacity-60">In use: {label(inUse)}</span>}
            {note && <span className="text-[11px] normal-case tracking-normal opacity-70">{note}</span>}
          </label>
        )}
        {authed && <DeviceAgent />}
        {authed && !owner && (
          <div className="flex flex-col gap-2 font-medium uppercase tracking-widest text-sm sm:text-base border-t border-[#D7E2EA]/15 pt-4">
            Change password
            <div className="flex flex-wrap gap-3 items-center">
              <input type="password" autoComplete="current-password" value={curPass} onChange={(e) => setCurPass(e.target.value)} placeholder="Current password" aria-label="Current password" className="bg-[#D7E2EA]/10 rounded-full px-4 py-2 text-sm normal-case tracking-normal outline-none placeholder:text-[#D7E2EA]/60" />
              <input type="password" autoComplete="new-password" value={newPass} onChange={(e) => setNewPass(e.target.value)} placeholder="New password (6+ characters)" aria-label="New password" className="bg-[#D7E2EA]/10 rounded-full px-4 py-2 text-sm normal-case tracking-normal outline-none placeholder:text-[#D7E2EA]/60" />
              <button type="button" className={ghost} onClick={savePassword} disabled={passBusy || !curPass || !newPass}>Change password</button>
            </div>
            {passNote && <span className="text-[11px] normal-case tracking-normal opacity-75">{passNote}</span>}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Panels() {
  return (
    <section className="relative z-10 -mt-10 sm:-mt-12 md:-mt-14 rounded-t-[40px] sm:rounded-t-[50px] md:rounded-t-[60px] px-5 sm:px-8 md:px-10 pt-20 sm:pt-24 md:pt-32 pb-24" style={{ background: '#0C0C0C' }}>
      <Memory /><Models /><SettingsPanel />
    </section>
  );
}
