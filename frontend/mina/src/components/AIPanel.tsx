import { useEffect, useState } from 'react';
import { Check, Copy, Download, ExternalLink, KeyRound, Laptop, Cloud, Trash2, RefreshCw, ChevronDown, ChevronUp, ShieldCheck } from 'lucide-react';
import { useJarvis } from '../state';
import { canDownloadModel, downloadButtonHint, planModelDownload } from '../lib/localDownload';
import { AUTO_MODEL } from '../lib/onlineAuto';
import {
  AIError, LOCAL_MODEL_HINT, PROVIDERS, listModels, loadKey, localModels, providerInfo, pullLocalModel, removeKey, saveKey,
  type AIModel, type ProviderId,
} from '../lib/ai';

const ghost = 'inline-flex items-center justify-center gap-2 min-h-[40px] rounded-full border-2 border-[#D7E2EA]/60 bg-transparent px-4 py-1.5 text-[11px] uppercase tracking-widest text-[#D7E2EA] cursor-pointer hover:bg-[#D7E2EA]/10 disabled:opacity-40 disabled:cursor-not-allowed';
const solid = 'inline-flex items-center justify-center gap-2 min-h-[40px] rounded-full px-4 py-1.5 text-[11px] uppercase tracking-widest text-white cursor-pointer border-0 disabled:opacity-40 disabled:cursor-not-allowed';
const GRAD = 'linear-gradient(123deg, #1B120A 7%, #6B3F1D 37%, #A8651F 72%, #D9963A 100%)';
const selectCls = 'bg-[#0C0C0C] border border-[#D7E2EA]/40 rounded-full px-4 py-2 text-sm cursor-pointer max-w-full';

function CopyRow({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(value); }
    catch {
      const area = document.createElement('textarea');
      area.value = value; area.style.position = 'fixed'; area.style.opacity = '0';
      document.body.appendChild(area); area.select();
      try { document.execCommand('copy'); } catch { /* ignore */ }
      area.remove();
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };
  return (
    <div className="flex items-start gap-2">
      <div className="flex-1 min-w-0">
        <div className="text-[10px] uppercase tracking-widest opacity-60 mb-1">{label}</div>
        <code className="block break-all text-[11px] leading-relaxed bg-black/50 border border-[#D7E2EA]/15 rounded-lg px-3 py-2 font-mono">{value}</code>
      </div>
      <button type="button" onClick={copy} className={ghost + ' shrink-0 !min-h-[36px] !px-3'} aria-label={`Copy ${label}`}>
        {copied ? <Check size={13} /> : <Copy size={13} />}{copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  );
}

function LocalSetup({ onClose }: { onClose: () => void }) {
  const origin = typeof window !== 'undefined' ? window.location.origin : 'https://jarvis-oc13.onrender.com';
  return (
    <div className="rounded-2xl border border-[#D7E2EA]/25 bg-black/30 p-4 sm:p-5 flex flex-col gap-3 text-[#D7E2EA]">
      <div className="flex items-center justify-between gap-3">
        <h3 className="font-semibold uppercase tracking-widest text-xs">Ollama setup guide</h3>
        <button type="button" onClick={onClose} className={ghost + ' !min-h-[36px]'}>Close</button>
      </div>
      <p className="text-xs opacity-75 font-light">
        Ollama runs only on your computer (localhost). This website never sends your local model to the server.
        Do these steps once, then press "Check connection".
      </p>
      <div className="text-[11px] uppercase tracking-widest opacity-70 pt-1">Windows one-click setup: installs Ollama, allows this site, restarts Ollama and downloads the model</div>
      <CopyRow label="Windows (PowerShell) — one command" value={`irm ${origin}/setup-ollama.ps1 | iex`} />
      <div className="text-[11px] leading-relaxed opacity-75 font-light">Or do the steps yourself (macOS, Linux, or manual Windows):</div>
      <CopyRow label="1. Windows (PowerShell)" value="irm https://ollama.com/install.ps1 | iex" />
      <CopyRow label="2. macOS / Linux" value="curl -fsSL https://ollama.com/install.sh | sh" />
      <CopyRow label="3. Check that Ollama is installed" value="ollama -v" />
      <CopyRow label="4. Download the model (or use Download model below after Ollama is running)" value={`ollama pull ${LOCAL_MODEL_HINT}`} />
      <div className="text-[11px] uppercase tracking-widest opacity-70 pt-1">5. Allow this website, then restart Ollama</div>
      <CopyRow label="Windows (PowerShell)" value={`setx OLLAMA_ORIGINS "${origin}"`} />
      <CopyRow label="macOS" value={`launchctl setenv OLLAMA_ORIGINS "${origin}"`} />
      <CopyRow label="Linux: run this, then add the line below under [Service]" value="sudo systemctl edit ollama" />
      <CopyRow label="Linux: add this line under [Service], then restart Ollama" value={`Environment="OLLAMA_ORIGINS=${origin}"`} />
      <div className="text-[11px] leading-relaxed opacity-75 font-light pt-1">
        <b>Restart Ollama</b> after step 5 (quit it from the tray icon and open it again, or restart the service).
      </div>
      <div className="text-[11px] leading-relaxed opacity-75 font-light">
        <b>Slow PC? These settings keep it light.</b> JARVIS already asks Ollama for one reply at a time, a small
        context (num_ctx 4096), 4 threads (num_thread 4) and keeps the model loaded for 5 minutes (keep_alive 5m).
        For a small GPU or CPU-only PC, set <code className="font-mono">OLLAMA_MAX_LOADED_MODELS=1</code> (one model in memory at a time)
        and <code className="font-mono">OLLAMA_NUM_PARALLEL=1</code> (one reply at a time) with the same steps as OLLAMA_ORIGINS above,
        then restart Ollama. Use the smallest model you like, for example <code className="font-mono">ollama pull llama3.2:3b</code>.
      </div>
      <div className="text-[11px] leading-relaxed opacity-75 font-light">
        <b>Browser local network permission:</b> if the browser asks to allow access to devices on your local
        network, choose Allow. If it was denied, open the site settings (lock icon) and turn "Local network
        access" on for this site, then reload.
      </div>
    </div>
  );
}

function LocalControls() {
  const { localModel, chooseLocalModel } = useJarvis();
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState<{ message: string; hint: string } | null>(null);
  const [guide, setGuide] = useState(false);
  const [connected, setConnected] = useState(false);
  const [pullName, setPullName] = useState(LOCAL_MODEL_HINT);
  const [pulling, setPulling] = useState(false);
  const [pullMsg, setPullMsg] = useState('');

  const download = async () => {
    const wanted = pullName.trim();
    if (!wanted || pulling) return;
    const plan = planModelDownload(models, wanted);
    if (plan.action === 'invalid') {
      setErr({ message: 'Enter a valid model name, like llama3.2:3b.', hint: 'Use letters, numbers, dot, colon, dash or slash only.' });
      setPullMsg('');
      return;
    }
    setPulling(true); setErr(null); setPullMsg(`Checking if ${wanted} is already installed...`);
    try {
      // Ask Ollama again, in case the model was installed after the last check.
      const installedNow = await localModels();
      setConnected(true);
      setModels(installedNow);
      const fresh = planModelDownload(installedNow, wanted);
      if (fresh.action === 'exists') {
        const name = fresh.installed || wanted;
        chooseLocalModel(name);
        setMsg(`Connected. ${installedNow.length} model(s) on this computer: ${installedNow.join(', ')}`);
        setPullMsg(`${name} is already installed. Selected as your local model. No download needed.`);
        return;
      }
      setPullMsg(`Starting download of ${wanted}...`);
      await pullLocalModel(wanted, (p) => {
        setPullMsg(p.percent !== undefined ? `Downloading ${wanted}: ${p.percent}%` : `Downloading ${wanted}: ${p.status}`);
      });
      const found = await localModels();
      setConnected(true);
      setModels(found);
      chooseLocalModel(wanted);
      setMsg(`Connected. ${found.length} model(s) on this computer: ${found.join(', ')}`);
      setPullMsg(`${wanted} is ready and selected as your local model.`);
    } catch (e: any) {
      const error = e instanceof AIError ? e : new AIError(String(e?.message || e || 'Download failed.'));
      setErr({ message: error.message, hint: error.hint });
      setPullMsg('');
    } finally { setPulling(false); }
  };

  const check = async () => {
    setBusy(true); setMsg('Checking Ollama...'); setErr(null);
    try {
      const found = await localModels();
      // Ollama answered: even with zero models installed, downloading is allowed.
      setConnected(true);
      setModels(found);
      if (!found.length) setMsg(`Ollama is running, but no model is installed. Use "Download model" below (for example ${LOCAL_MODEL_HINT}), or run: ollama pull ${LOCAL_MODEL_HINT}`);
      else if (localModel && !found.includes(localModel)) {
        setMsg(`Connected. ${found.length} model(s): ${found.join(', ')}. Your saved model "${localModel}" is missing, pick one below or run ollama pull ${localModel}.`);
      } else {
        setMsg(`Connected. ${found.length} model(s) on this computer: ${found.join(', ')}`);
        if (!localModel) chooseLocalModel(found[0]);
      }
    } catch (e: any) {
      const error = e instanceof AIError ? e : new AIError(String(e?.message || e || 'Ollama check failed.'));
      setConnected(false);
      setErr({ message: error.message, hint: error.hint });
      setMsg('');
      setGuide(true);
    } finally { setBusy(false); }
  };

  useEffect(() => { void check(); /* one silent check on open */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-[10px] uppercase tracking-widest opacity-80 flex-1 min-w-[200px]">
          Local model (on this PC)
          <select aria-label="Ollama model" value={localModel} onChange={(e) => chooseLocalModel(e.target.value)} className={selectCls} disabled={!models.length}>
            <option value="">{models.length ? 'Pick a model...' : 'No models loaded yet'}</option>
            {models.map((m) => <option key={m} value={m}>{m}</option>)}
            {localModel && !models.includes(localModel) && <option value={localModel}>{localModel} (saved)</option>}
          </select>
        </label>
        <button type="button" onClick={check} disabled={busy} className={solid} style={{ background: GRAD }}>
          <RefreshCw size={13} className={busy ? 'animate-spin' : ''} /> Check connection
        </button>
        <button type="button" onClick={() => setGuide((v) => !v)} className={ghost} aria-expanded={guide}>
          {guide ? <ChevronUp size={13} /> : <ChevronDown size={13} />} Setup guide
        </button>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-[10px] uppercase tracking-widest opacity-80 flex-1 min-w-[200px]">
          Download a model (saved on this PC)
          <input
            aria-label="Model to download"
            value={pullName}
            onChange={(e) => setPullName(e.target.value)}
            placeholder={LOCAL_MODEL_HINT}
            spellCheck={false}
            className={selectCls}
            disabled={pulling}
          />
        </label>
        <button type="button" onClick={download} disabled={!canDownloadModel({ connected, pulling, name: pullName })} className={ghost} title={downloadButtonHint(connected)}>
          {pulling ? <RefreshCw size={13} className="animate-spin" /> : <Download size={13} />} {pulling ? 'Downloading...' : 'Download model'}
        </button>
      </div>
      {pullMsg && <p role="status" className="text-xs opacity-80 font-light">{pullMsg}</p>}
      {msg && <p className="text-xs opacity-80 font-light">{msg}</p>}
      {err && (
        <div role="alert" className="rounded-2xl border border-red-400/50 bg-red-500/10 p-3 text-xs leading-relaxed">
          <div className="font-semibold">{err.message}</div>
          {err.hint && <div className="whitespace-pre-line opacity-85 mt-1 font-light">{err.hint}</div>}
        </div>
      )}
      {guide && <LocalSetup onClose={() => setGuide(false)} />}
      {!guide && <p className="text-[11px] opacity-60 font-light">Ollama runs only on localhost:11434. Your PC does the work, not the server.</p>}
    </div>
  );
}

function OnlineControls() {
  const { provider, chooseProvider, chooseOnlineModel, onlineModel } = useJarvis();
  const info = providerInfo(provider);
  const [key, setKey] = useState('');
  const [remember, setRemember] = useState(false);
  const [models, setModels] = useState<AIModel[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState<{ message: string; hint: string } | null>(null);
  const [steps, setSteps] = useState(false);

  const loadFor = (p: ProviderId) => {
    const saved = loadKey(p);
    setKey(saved.key);
    setRemember(saved.remember);
    setModels([]);
    setMsg('');
    setErr(null);
  };

  useEffect(() => { loadFor(provider); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider]);

  const runTest = async (useKey: string) => {
    setBusy(true); setMsg('Testing key...'); setErr(null);
    try {
      const found = await listModels(provider, useKey);
      // Save only after the key works, so a wrong key never replaces a good one.
      saveKey(provider, useKey, remember);
      setKey(useKey);
      setModels(found);
      setMsg(`Key works. ${found.length} model(s) loaded${found.some((m) => m.free) ? ' (free models marked with verified price 0)' : ''}. ` + (remember ? 'Key saved on this device.' : 'Key saved for this session only.'));
      // Keep a valid manual pick, but default to Auto and keep Auto when chosen.
      if (onlineModel === AUTO_MODEL || !onlineModel || !found.some((m) => m.id === onlineModel)) {
        chooseOnlineModel(AUTO_MODEL);
      }
    } catch (e: any) {
      const error = e instanceof AIError ? e : new AIError(String(e?.message || e || 'Test failed.'));
      setErr({ message: error.message, hint: error.hint });
      setMsg('');
      setModels([]);
    } finally { setBusy(false); }
  };

  const onSave = () => {
    const clean = key.trim();
    if (!clean) { setErr({ message: 'Paste your API key first.', hint: `Open ${info.keyUrl} to get a free key.` }); return; }
    saveKey(provider, clean, remember);
    setErr(null);
    setMsg(remember ? 'Key saved on this device (remembered after closing the browser).' : 'Key saved for this session only. It is deleted when the tab closes.');
    setKey(clean);
  };

  const onTest = () => {
    const clean = key.trim();
    if (!clean) { setErr({ message: 'Paste your API key first.', hint: `Open ${info.keyUrl} to get one.` }); return; }
    void runTest(clean);
  };

  const onDelete = () => {
    removeKey(provider);
    setKey(''); setModels([]); setErr(null); setMsg('Key deleted from this browser.');
  };

  // Auto works from any saved key on this device, not only the selected provider.
  const hasAnyKey = PROVIDERS.some((p) => !!loadKey(p.id).key) || !!key.trim();
  const chatModels = models.filter((m) => !m.image);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Online provider">
        {PROVIDERS.map((p) => (
          <button key={p.id} type="button" role="tab" aria-selected={provider === p.id} onClick={() => chooseProvider(p.id)}
            className={ghost + (provider === p.id ? ' !border-[#A8651F] bg-[#D7E2EA]/10' : '')}>
            {p.name}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[10px] uppercase tracking-widest opacity-80 flex-1 min-w-[220px]">
          {info.name} API key (your own key)
          <input type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)}
            placeholder="Paste your key here" aria-label={`${info.name} API key`}
            className="bg-[#0C0C0C] border border-[#D7E2EA]/40 rounded-full px-4 py-2 text-sm outline-none w-full" />
        </label>
        <label className="flex items-center gap-2 text-[11px] opacity-80 cursor-pointer min-h-[40px]">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="w-4 h-4 accent-[#A8651F]" />
          Remember on this device
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={onSave} className={ghost}><KeyRound size={13} /> Save</button>
        <button type="button" onClick={onTest} disabled={busy} className={solid} style={{ background: GRAD }}>
          <RefreshCw size={13} className={busy ? 'animate-spin' : ''} /> Test key
        </button>
        <button type="button" onClick={onDelete} className={ghost}><Trash2 size={13} /> Delete key</button>
        <a href={info.keyUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 min-h-[40px] px-2 text-[11px] uppercase tracking-widest text-[#D9963A] underline decoration-dotted">
          {info.keyLabel} <ExternalLink size={12} />
        </a>
        <button type="button" onClick={() => setSteps((v) => !v)} className={ghost} aria-expanded={steps}>
          {steps ? <ChevronUp size={13} /> : <ChevronDown size={13} />} Steps
        </button>
      </div>

      {steps && (
        <ol className="list-decimal pl-5 text-xs leading-relaxed opacity-85 font-light flex flex-col gap-1">
          {info.steps.map((step) => <li key={step}>{step}</li>)}
          <li>{info.freeNote}</li>
        </ol>
      )}

      {msg && <p className="text-xs opacity-80 font-light">{msg}</p>}
      {err && (
        <div role="alert" className="rounded-2xl border border-red-400/50 bg-red-500/10 p-3 text-xs leading-relaxed">
          <div className="font-semibold">{err.message}</div>
          {err.hint && <div className="opacity-85 mt-1 font-light">{err.hint}</div>}
        </div>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-[10px] uppercase tracking-widest opacity-80 flex-1 min-w-[220px]">
          Model from {info.name}
          <select aria-label={`${info.name} model`} value={onlineModel} disabled={!hasAnyKey} onChange={(e) => chooseOnlineModel(e.target.value)} className={selectCls}>
            <option value="">{models.length ? 'Pick a model...' : hasAnyKey ? 'Press "Test key" to load models, or use Auto' : 'Add your key to turn on Online models'}</option>
            <option value={AUTO_MODEL}>Auto — JARVIS picks the provider and model for each task</option>
            {chatModels.map((m) => (
              <option key={m.id} value={m.id}>{m.label}{m.free ? ' — FREE (verified)' : ''}</option>
            ))}
            {onlineModel && onlineModel !== AUTO_MODEL && !chatModels.some((m) => m.id === onlineModel) && <option value={onlineModel}>{onlineModel} (saved)</option>}
          </select>
        </label>
      </div>

      {onlineModel === AUTO_MODEL && (
        <p className="text-[11px] opacity-80 font-light rounded-2xl border border-[#D9963A]/40 bg-[#D9963A]/10 p-3">
          <b>Auto is on.</b> JARVIS tries OpenRouter first, then Groq, then Google Gemini and the best model for each task — normal chat, coding,
          reasoning and pictures — using only the keys saved on this device. For pictures, Auto sends the request to every saved image model first, best provider first.
          Built-in drawing runs only when all of them fail or no saved key has an image model. For chat, if a picked model is retired (404), Auto tries the next best model.
          If a provider fails (rate limit, quota, bad key or server error), Auto tries your next saved provider, for example Groq to Gemini.
        </p>
      )}

      <p className="text-[11px] opacity-70 font-light flex items-start gap-2">
        <ShieldCheck size={14} className="shrink-0 mt-0.5" />
        Your key stays in this browser and is sent only to the provider you picked (or the one Auto picks), never to the JARVIS server, logs or database.
        Your messages and saved memory notes are sent to that provider to get an answer; a copy of the chat is saved in your JARVIS account history.
        {!hasAnyKey && ' Online models stay off until you add your own key.'}
      </p>
    </div>
  );
}

export default function AIPanel() {
  const { source, chooseSource } = useJarvis();
  return (
    <div className="flex flex-col gap-4 text-[#D7E2EA]">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-[10px] uppercase tracking-widest opacity-70">Where your AI runs</span>
        <div className="flex flex-wrap gap-2" role="group" aria-label="AI source">
          <button type="button" onClick={() => chooseSource('local')} aria-pressed={source === 'local'}
            className={ghost + (source === 'local' ? ' !border-[#A8651F] bg-[#D7E2EA]/10' : '')}>
            <Laptop size={14} /> Local (Ollama)
          </button>
          <button type="button" onClick={() => chooseSource('online')} aria-pressed={source === 'online'}
            className={ghost + (source === 'online' ? ' !border-[#A8651F] bg-[#D7E2EA]/10' : '')}>
            <Cloud size={14} /> Online (my API key)
          </button>
        </div>
        {!source && <span className="text-[11px] opacity-70 font-light">Choose one. It never switches on its own.</span>}
      </div>
      {source === 'local' && <LocalControls />}
      {source === 'online' && <OnlineControls />}
    </div>
  );
}
