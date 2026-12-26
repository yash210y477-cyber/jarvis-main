// Split a reply into normal text, pictures, generated files, guarded actions
// and downloadable code files (fenced code blocks).
export type CodeFile = { name: string; language: string; code: string };
export type ReplyPart = {
  text?: string;
  image?: string;
  file?: string;
  ask?: boolean;
  code?: CodeFile;
};

const IMAGE_OR_FILE = /!\[[^\]]*\]\(([^)]+)\)|\[file\](\S+)|\[ask\]/g;
const FENCE = /```([^\n`]*)\r?\n([\s\S]*?)```/g;

const LANGUAGE_ALIASES: Record<string, string> = {
  py: 'python', python: 'python', python3: 'python',
  js: 'javascript', javascript: 'javascript', node: 'javascript', nodejs: 'javascript',
  ts: 'typescript', typescript: 'typescript', jsx: 'jsx', tsx: 'tsx',
  html: 'html', htm: 'html', xml: 'xml', css: 'css', scss: 'scss',
  json: 'json', yaml: 'yaml', yml: 'yaml', md: 'markdown', markdown: 'markdown',
  c: 'c', h: 'c', cpp: 'cpp', 'c++': 'cpp', cxx: 'cpp', hpp: 'cpp',
  cs: 'csharp', csharp: 'csharp', 'c#': 'csharp',
  java: 'java', kotlin: 'kotlin', kt: 'kotlin', swift: 'swift', go: 'go', golang: 'go',
  rust: 'rust', rs: 'rust', rb: 'ruby', ruby: 'ruby', php: 'php', sql: 'sql',
  sh: 'bash', bash: 'bash', shell: 'bash', zsh: 'bash', powershell: 'powershell', ps1: 'powershell',
  dart: 'dart', lua: 'lua', r: 'r', text: 'text', txt: 'text', plaintext: 'text',
};

const EXTENSIONS: Record<string, string> = {
  python: 'py', javascript: 'js', typescript: 'ts', jsx: 'jsx', tsx: 'tsx',
  html: 'html', xml: 'xml', css: 'css', scss: 'scss', json: 'json', yaml: 'yaml',
  markdown: 'md', c: 'c', cpp: 'cpp', csharp: 'cs', java: 'java', kotlin: 'kt',
  swift: 'swift', go: 'go', rust: 'rs', ruby: 'rb', php: 'php', sql: 'sql',
  bash: 'sh', powershell: 'ps1', dart: 'dart', lua: 'lua', r: 'r', text: 'txt',
};

const LANGUAGE_LABELS: Record<string, string> = {
  python: 'Python', javascript: 'JavaScript', typescript: 'TypeScript', jsx: 'JSX', tsx: 'TSX',
  html: 'HTML', xml: 'XML', css: 'CSS', scss: 'SCSS', json: 'JSON', yaml: 'YAML',
  markdown: 'Markdown', c: 'C', cpp: 'C++', csharp: 'C#', java: 'Java', kotlin: 'Kotlin',
  swift: 'Swift', go: 'Go', rust: 'Rust', ruby: 'Ruby', php: 'PHP', sql: 'SQL',
  bash: 'Bash', powershell: 'PowerShell', dart: 'Dart', lua: 'Lua', r: 'R', text: 'Text',
};

function safeDecode(value: string): string {
  try { return decodeURIComponent(value); } catch { return value; }
}

function sanitizeName(raw: string): string {
  if (!raw) return '';
  const base = safeDecode(raw).replace(/\\/g, '/').split('/').pop() || '';
  const clean = base.replace(/[^A-Za-z0-9._-]+/g, '_').replace(/^\.+/, '').replace(/_+/g, '_').replace(/^_|_$/g, '');
  if (clean.length <= 60) return clean;
  const dot = clean.lastIndexOf('.');
  const ext = dot > 0 ? clean.slice(dot, dot + 10) : '';
  return `${clean.slice(0, 60 - ext.length)}${ext}`;
}

function inferLanguage(code: string): string {
  const text = code || '';
  if (/<!doctype html|<html[\s>]/i.test(text)) return 'html';
  if (/^\s*#include\s*[<"]/m.test(text)) return /\bstd::|iostream|using\s+namespace/.test(text) ? 'cpp' : 'c';
  if (/\bpublic\s+static\s+void\s+main\b/.test(text)) return 'java';
  if (/^\s*(?:def|class)\s+\w+.*:\s*$/m.test(text) || /^\s*from\s+\w+\s+import\s/m.test(text)) return 'python';
  if (/\b(?:const|let|var)\s+\w+\s*=|=>|console\.log|document\.querySelector/.test(text)) return 'javascript';
  if (/^\s*(?:SELECT|INSERT\s+INTO|CREATE\s+TABLE|UPDATE\s+\w+\s+SET)\b/im.test(text)) return 'sql';
  if (/<\?php/i.test(text)) return 'php';
  if (/^\s*package\s+main\b|^func\s+\w+\s*\(/m.test(text)) return 'go';
  if (/\bfn\s+\w+\s*\(|let\s+mut\s+/.test(text)) return 'rust';
  if (/^\s*[.#]?[\w-]+\s*\{[^}]*:[^}]*\}/m.test(text)) return 'css';
  if (/^\s*[{[][\s\S]*[}\]]\s*$/.test(text) && /"[^"]+"\s*:/.test(text)) return 'json';
  return 'text';
}

function guessBase(prompt: string): string {
  const p = (prompt || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ');
  const ask = p.match(/\b(?:write|create|make|build|code|develop|program)\b(?:\s+(?:me|us|a|an|the|simple|full|complete|small|basic|working|new|mini))*\s+([a-z][a-z0-9_]{1,20})/);
  const word = ask ? ask[1] : '';
  const stop = new Set([
    'python', 'javascript', 'typescript', 'java', 'code', 'program', 'script', 'file', 'function',
    'app', 'application', 'website', 'webpage', 'in', 'using', 'with', 'for', 'that', 'which', 'to',
  ]);
  let base = '';
  if (word && !stop.has(word)) {
    base = word;
    const tail = p.slice((ask?.index ?? 0) + (ask?.[0].length ?? 0));
    if (/\bgame\b/.test(tail) && word !== 'game') base = `${word}_game`;
  } else if (/\bgame\b/.test(p)) base = 'game';
  else if (/\bcalculator\b/.test(p)) base = 'calculator';
  else if (/\btodo\b|\bto do\b/.test(p)) base = 'todo';
  else if (/\bwebsite\b|\bwebpage\b|\bpage\b/.test(p)) base = 'index';
  else base = 'main';
  return base.replace(/[^a-z0-9_-]/g, '') || 'main';
}

function makeCodeFile(info: string, code: string, prompt: string): CodeFile {
  let rest = (info || '').trim();
  let rawName = '';
  const explicit = rest.match(/(?:filename|file|title|name)\s*=\s*["']?([^\s"']+)["']?/i);
  if (explicit) {
    rawName = explicit[1];
    rest = rest.replace(explicit[0], ' ').trim();
  }
  if (!rawName) {
    const named = rest.match(/(?:^|\s)([^\s"']*\.[A-Za-z0-9]{1,8})(?=\s|$)/);
    if (named) {
      rawName = named[1];
      const at = named.index ?? 0;
      rest = `${rest.slice(0, at)} ${rest.slice(at + named[0].length)}`.trim();
    }
  }
  const rawLang = (rest.split(/\s+/)[0] || '').replace(/^language-/i, '').replace(/^lang-/i, '').toLowerCase();
  const langId = LANGUAGE_ALIASES[rawLang] || inferLanguage(code);
  const ext = EXTENSIONS[langId] || 'txt';
  let name = sanitizeName(rawName);
  if (!name) name = `${guessBase(prompt)}.${ext}`;
  else if (!/\.[A-Za-z0-9]{1,8}$/.test(name)) name = `${name}.${ext}`;
  return { name, language: LANGUAGE_LABELS[langId] || 'Text', code };
}

function pushPlain(text: string, out: ReplyPart[]) {
  if (!text) return;
  const re = new RegExp(IMAGE_OR_FILE.source, 'g');
  let last = 0;
  let found: RegExpExecArray | null;
  while ((found = re.exec(text))) {
    if (found.index > last) out.push({ text: text.slice(last, found.index) });
    if (found[1]) out.push({ image: found[1] });
    else if (found[2]) out.push({ file: found[2] });
    else out.push({ ask: true });
    last = found.index + found[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
}

export function replyParts(text: string, prompt = ''): ReplyPart[] {
  const out: ReplyPart[] = [];
  const re = new RegExp(FENCE.source, 'g');
  let last = 0;
  let found: RegExpExecArray | null;
  while ((found = re.exec(text))) {
    if (found.index > last) pushPlain(text.slice(last, found.index), out);
    const body = found[2].replace(/\r\n/g, '\n').replace(/\n$/, '');
    if (body.trim()) out.push({ code: makeCodeFile(found[1], body, prompt) });
    last = found.index + found[0].length;
  }
  if (last < text.length) pushPlain(text.slice(last), out);
  if (!out.length && text) out.push({ text });
  return out;
}

export const codeFileSizeKb = (code: string) => Math.max(1, Math.round(new Blob([code]).size / 102.4) / 10);
