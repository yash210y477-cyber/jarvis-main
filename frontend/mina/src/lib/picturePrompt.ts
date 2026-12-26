// "Draw a picture of a cat", "Draw a red apple" and similar phrases ask for a real picture.
// Verbs that always mean a picture need no extra word; "make/create/show" still need one
// so "create a function" or "show me code" stay normal chat.
const PICTURE_WORD = /\b(picture|image|photo|drawing|sketch|illustration|artwork|painting)\b/i;
const PICTURE_VERB = /^(?:please\s+|hey\s+jarvis\s+|jarvis\s+)*(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:draw|paint|sketch|illustrate)\b/i;
const PICTURE_START = /^(?:please\s+|hey\s+jarvis\s+|jarvis\s+)*(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:draw|paint|sketch|illustrate|make|create|generate|show)\b/i;
const PICTURE_STRIP = /^(?:please\s+|hey\s+jarvis\s+|jarvis\s+)*(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:draw|paint|sketch|illustrate|make|create|generate|show)\s+(?:me\s+)?(?:(?:a|an|the|some)\s+)?(?:picture|image|photo|drawing|sketch|illustration|artwork|painting)?\s*(?:of\s+|showing\s+)?(?:(?:a|an|the|some)\s+)?/i;

export function picturePrompt(text: string): string {
  const asksForPicture = PICTURE_VERB.test(text) || (PICTURE_START.test(text) && PICTURE_WORD.test(text));
  if (!asksForPicture) return '';
  const cleaned = text.replace(PICTURE_STRIP, '').replace(/[?.!]+$/, '').trim();
  return cleaned || '';
}
