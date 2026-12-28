import { useEffect, useRef, useState } from 'react';
import { Bot, Download, FileCode, Globe, Mic, Send, Square, User } from 'lucide-react';
import { FadeIn } from './ui';
import { useJarvis } from '../state';
import { fileHref, imageSrc, saveFile, saveImage, saveTextFile } from '../lib/jarvis';
import { codeFileSizeKb, replyParts, type CodeFile } from '../lib/replyParts';

const GRAD = 'linear-gradient(123deg, #1B120A 7%, #6B3F1D 37%, #A8651F 72%, #D9963A 100%)';

// A reply can carry pictures ("![image](/images/file.png)") and files
// ("[file]chess.py"). Both are shown in the chat, and the download button
// hands them to the browser, so one press leaves one copy in Downloads.
function Picture({ url }: { url: string }) {
  const [note, setNote] = useState('');
  const save = async () => { setNote('Saving…'); setNote(await saveImage(url)); };
  return (
    <div className="flex flex-col gap-2 my-1">
      <img src={imageSrc(url)} alt="Jarvis image" className="rounded-2xl max-h-72 max-w-full object-contain bg-black/20" />
      <button onClick={save} aria-label="Download image" className="self-start flex items-center gap-2 rounded-full border-2 border-[#D7E2EA]/60 px-4 py-1.5 text-[11px] uppercase tracking-widest bg-transparent cursor-pointer hover:bg-[#D7E2EA]/10">
        <Download size={13} /> Download
      </button>
      {note && <span className="text-[11px] opacity-70 break-all">{note}</span>}
    </div>
  );
}

// Coding replies arrive as a fenced code block. Show the code in the chat and
// give a Download button that saves the complete file from the browser.
function CodeFileCard({ file }: { file: CodeFile }) {
  const [note, setNote] = useState('');
  const save = () => { setNote(saveTextFile(file.name, file.code)); };
  return (
    <div className="flex flex-col gap-2 my-2">
      <div className="rounded-2xl border border-[#D7E2EA]/40 overflow-hidden bg-black/30">
        <div className="flex items-center gap-3 px-4 py-3 border-b border-[#D7E2EA]/20">
          <FileCode size={22} className="shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium break-all">{file.name}</div>
            <div className="text-[10px] uppercase tracking-widest opacity-70">{file.language} · {codeFileSizeKb(file.code)} KB</div>
          </div>
          <button onClick={save} aria-label={`Download ${file.name}`} className="shrink-0 flex items-center gap-2 rounded-full border-2 border-[#D7E2EA]/60 px-4 py-1.5 text-[11px] uppercase tracking-widest bg-transparent cursor-pointer hover:bg-[#D7E2EA]/10">
            <Download size={13} /> Download
          </button>
        </div>
        <pre className="p-4 text-[11px] leading-relaxed overflow-auto max-h-72 font-mono whitespace-pre"><code>{file.code}</code></pre>
      </div>
      {note && <span className="text-[11px] opacity-70 break-all">{note}</span>}
    </div>
  );
}

function FileCard({ path }: { path: string }) {
  const [note, setNote] = useState('');
  const name = decodeURIComponent(path.split('/').pop() || 'file');
  const save = async () => { setNote('Saving…'); setNote(await saveFile(path)); };
  return (
    <div className="flex flex-col gap-2 my-1">
      <div className="flex items-center gap-3 rounded-2xl border border-[#D7E2EA]/40 px-4 py-3">
        <FileCode size={22} />
        <a href={fileHref(path)} download={name} className="text-sm break-all underline decoration-dotted">{name}</a>
      </div>
      <button onClick={save} className="self-start flex items-center gap-2 rounded-full border-2 border-[#D7E2EA]/60 px-4 py-1.5 text-[11px] uppercase tracking-widest bg-transparent cursor-pointer hover:bg-[#D7E2EA]/10">
        <Download size={13} /> Download
      </button>
      {note && <span className="text-[11px] opacity-70 break-all">{note}</span>}
    </div>
  );
}

// Every reply says which model answered it, and how fast it was.
function Who({ provider, model, seconds, firstWord }: { provider: string; model?: string; seconds?: number; firstWord?: number }) {
  const label = provider === 'local' ? 'Ollama (local)' : provider;
  const partsText = [`via ${label}`, model, seconds !== undefined ? `${seconds}s total` : '', firstWord !== undefined ? `first word ${firstWord}s` : '']
    .filter(Boolean)
    .join(' · ');
  return <div className="mt-2 text-[10px] tracking-wide opacity-70">{partsText}</div>;
}

// A guarded action asks in plain words, and the answer is one click.
function AskCard({ onAnswer }: { onAnswer?: (text: string) => void }) {
  if (!onAnswer) return null;
  return (
    <div className="flex flex-wrap gap-2 my-2">
      <button onClick={() => onAnswer('yes')} className="rounded-full px-5 py-1.5 text-[11px] uppercase tracking-widest cursor-pointer text-white border-0" style={{ background: GRAD }}>Allow</button>
      <button onClick={() => onAnswer('no')} className="rounded-full border-2 border-[#D7E2EA]/60 px-5 py-1.5 text-[11px] uppercase tracking-widest bg-transparent cursor-pointer hover:bg-[#D7E2EA]/10">Cancel</button>
    </div>
  );
}

function Bubble({ text, prompt, onAnswer }: { text: string; prompt?: string; onAnswer?: (text: string) => void }) {
  return (
    <>
      {replyParts(text, prompt).map((part, i) => part.image
        ? <Picture key={i} url={part.image} />
        : part.file
          ? <FileCard key={i} path={part.file} />
          : part.ask
            ? <AskCard key={i} onAnswer={onAnswer} />
            : part.code
              ? <CodeFileCard key={i} file={part.code} />
              : <span key={i} className="whitespace-pre-wrap">{part.text}</span>)}
    </>
  );
}

export default function Chat() {
  const { messages, send, toggleMic, stop, status, streaming, model, webSearch, toggleWebSearch } = useJarvis();
  const [text, setText] = useState('');
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.parentElement?.scrollTo({ top: 1e6, behavior: 'smooth' }); }, [messages, status]);
  const busy = status === 'thinking' || streaming;
  const go = () => {
    // One question at a time: a double click or fast Enter sends once.
    if (busy || !text.trim()) return;
    void send(text);
    setText('');
  };
  return (
    <section id="chat" className="rounded-t-[40px] sm:rounded-t-[50px] md:rounded-t-[60px] px-5 sm:px-8 md:px-10 py-20 sm:py-24 md:py-32" style={{ background: '#FFFFFF' }}>
      <FadeIn><h2 className="font-black uppercase text-center mb-12 sm:mb-16" style={{ color: '#0C0C0C', fontSize: 'clamp(3rem, 12vw, 160px)' }}>AI Chat</h2></FadeIn>
      <FadeIn>
        <div className="max-w-3xl mx-auto rounded-[32px] sm:rounded-[40px] overflow-hidden text-[#D7E2EA]" style={{ background: '#0C0C0C' }}>
          <div className="flex items-center justify-between gap-3 p-5 border-b border-[#D7E2EA]/20">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl flex items-center justify-center text-white shrink-0" style={{ background: GRAD }}><Bot size={24} /></div>
              <div>
                <div className="font-bold uppercase tracking-widest text-xl">Jarvis</div>
                <div className="text-xs uppercase tracking-widest opacity-80">
                  {streaming ? 'Streaming…' : status === 'idle' ? 'AI Assistant Online' : status}
                </div>
              </div>
            </div>
            <div className="text-[10px] uppercase tracking-widest opacity-70 border border-[#D7E2EA]/30 rounded-full px-3 py-1 max-w-[45%] truncate" title={model}>{model}</div>
          </div>

          <div role="log" aria-live="polite" aria-label="Chat messages" className="h-[380px] overflow-y-auto p-5 flex flex-col gap-3">
            {messages.map((m, i) => (
              <div key={i} className={`flex items-end gap-2 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
                <div className="w-8 h-8 rounded-full border border-[#D7E2EA]/40 flex items-center justify-center shrink-0">{m.role === 'user' ? <User size={14} /> : <Bot size={14} />}</div>
                <div className={`rounded-3xl px-5 py-3 max-w-[80%] font-light leading-relaxed ${m.role === 'user' ? 'text-white' : 'bg-[#D7E2EA]/10'} ${m.error ? '!bg-red-500/15 border border-red-400/40' : ''}`} style={m.role === 'user' ? { background: GRAD } : undefined}>
                  <Bubble text={m.text} prompt={i > 0 && messages[i - 1].role === 'user' ? messages[i - 1].text : ''} onAnswer={m.role === 'user' ? undefined : (busy ? undefined : send)} />
                  {m.streaming && <span className="inline-block w-2 h-4 ml-1 align-middle bg-[#D9963A] animate-pulse" aria-hidden="true" />}
                  {m.role === 'jarvis' && m.provider && !m.streaming && !m.error && (
                    <Who provider={m.provider} model={m.model} seconds={m.seconds} firstWord={m.firstWord} />
                  )}
                </div>
              </div>
            ))}
            {status === 'thinking' && !streaming && <div className="opacity-60 text-sm animate-pulse pl-10">Jarvis is thinking…</div>}
            <div ref={end} />
          </div>
          <div className="flex items-center gap-3 p-4 border-t border-[#D7E2EA]/20">
            <button onClick={toggleWebSearch} aria-label="Search the web" aria-pressed={webSearch} title={webSearch ? 'Web search is on for every message' : 'Turn on web search for your next message'} className={`shrink-0 flex items-center gap-1.5 rounded-full border-2 px-3 h-10 text-[10px] uppercase tracking-widest cursor-pointer ${webSearch ? 'text-white border-transparent' : 'border-[#D7E2EA]/60 bg-transparent text-[#D7E2EA] hover:bg-[#D7E2EA]/10'}`} style={webSearch ? { background: GRAD } : undefined}><Globe size={14} /> Web</button>
            <input value={text} aria-label="Message Jarvis" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }} placeholder="Message Jarvis..." className="flex-1 min-w-0 bg-[#D7E2EA]/10 rounded-full px-5 py-3 outline-none placeholder:text-[#D7E2EA]/70" />
            <button onClick={toggleMic} aria-label="Microphone" aria-pressed={status === 'listening'} className={`w-12 h-12 rounded-full border-2 border-[#D7E2EA] flex items-center justify-center cursor-pointer bg-transparent text-[#D7E2EA] hover:bg-[#D7E2EA]/10 ${status === 'listening' ? 'animate-pulse' : ''}`}><Mic size={18} /></button>
            {streaming ? (
              <button onClick={stop} aria-label="Stop generating" className="w-12 h-12 rounded-full flex items-center justify-center text-white cursor-pointer border-0 bg-red-600 hover:bg-red-500"><Square size={16} /></button>
            ) : (
              <button onClick={go} aria-label="Send" disabled={busy || !text.trim()} className="w-12 h-12 rounded-full flex items-center justify-center text-white cursor-pointer border-0 disabled:opacity-50 disabled:cursor-not-allowed" style={{ background: GRAD }}><Send size={18} /></button>
            )}
          </div>
        </div>
      </FadeIn>
    </section>
  );
}
