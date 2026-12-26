import type { ChatTurn } from './ai';

/**
 * Keep recent chat turns small before they go to the model.
 * The newest turn (the user's question) stays whole; older long turns are cut,
 * so one very long message does not slow down every later reply.
 */
export function keepHistory(turns: ChatTurn[], maxTurns = 8, maxCharsPerOldTurn = 700): ChatTurn[] {
  const recent = turns.slice(-maxTurns);
  return recent.map((turn, index) => {
    if (index === recent.length - 1) return turn;
    const text = turn.content || '';
    if (text.length <= maxCharsPerOldTurn) return turn;
    return { ...turn, content: `${text.slice(0, maxCharsPerOldTurn)}...` };
  });
}

/** Saved history lines use the server role names; the chat box uses user/jarvis. */
export function linesToMessages(lines: { role: string; text: string }[]): { role: 'user' | 'jarvis'; text: string }[] {
  return (lines || [])
    .filter((line) => line && String(line.text || '').trim())
    .map((line) => ({
      role: line.role === 'user' ? 'user' as const : 'jarvis' as const,
      text: String(line.text),
    }));
}
