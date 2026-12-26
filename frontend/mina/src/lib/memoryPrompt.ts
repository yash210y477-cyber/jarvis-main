/** Turn saved memory into a short system-prompt block for browser chat. */

export type MemoryLike = {
  profile?: Record<string, string>;
  facts?: Array<{ key: string; value: string }>;
  notes?: string[];
};

export function memoryPrompt(memory: MemoryLike | null | undefined): string {
  if (!memory) return '';

  const parts: string[] = [];
  const profile = Object.entries(memory.profile || {})
    .map(([key, value]) => [key, String(value ?? '').trim()] as const)
    .filter(([, value]) => value);

  if (profile.length) {
    parts.push(`Profile: ${profile.map(([key, value]) => `${key.replace(/_/g, ' ')}: ${value}`).join('; ')}`);
  }

  const facts = (memory.facts || [])
    .filter((item) => item && String(item.value ?? '').trim())
    .map((item) => `${String(item.key).replace(/_/g, ' ')}: ${String(item.value).trim()}`);

  if (facts.length) parts.push(`Saved facts: ${facts.join('; ')}`);

  const notes = (memory.notes || []).map((note) => String(note ?? '').trim()).filter(Boolean);
  if (notes.length) parts.push(`Notes: ${notes.join('; ')}`);

  if (!parts.length) return '';

  return `What you already remember about this user (use it when it helps, and never say you do not know these saved details): ${parts.join('. ')}.`;
}
