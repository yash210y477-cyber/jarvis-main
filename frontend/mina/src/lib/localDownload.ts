/** Rules for the local "Download model" button in Models -> Local (Ollama). */

export type DownloadButtonState = {
  connected: boolean;
  pulling: boolean;
  name: string;
};

export type DownloadPlan = {
  action: 'invalid' | 'exists' | 'pull';
  installed?: string;
};

const MODEL_NAME = /^[A-Za-z0-9._:/-]+$/;

/**
 * True when Ollama answered and a model name is typed.
 * A fresh Ollama has zero models installed, so the button must still work then.
 */
export function canDownloadModel(state: DownloadButtonState): boolean {
  return state.connected && !state.pulling && state.name.trim().length > 0;
}

/** Tooltip for the disabled button. */
export function downloadButtonHint(connected: boolean): string {
  return connected ? '' : 'Press "Check connection" first';
}

/** Same rule Ollama uses: letters, numbers, dot, colon, dash or slash. */
export function validModelName(name: string): boolean {
  return MODEL_NAME.test((name || '').trim());
}

/** "llama3.2" and "llama3.2:latest" are the same model in Ollama. */
export function normalizeModelName(name: string): string {
  const clean = (name || '').trim().toLowerCase();
  if (!clean) return '';
  const tail = clean.split('/').pop() || '';
  return tail.includes(':') ? clean : `${clean}:latest`;
}

/** The installed name that matches, or '' when the model is not installed yet. */
export function findInstalledModel(models: string[], name: string): string {
  const wanted = normalizeModelName(name);
  if (!wanted) return '';
  return models.find((item) => normalizeModelName(item) === wanted) || '';
}

/** Decide what the Download button must do before any network call. */
export function planModelDownload(models: string[], name: string): DownloadPlan {
  if (!validModelName(name)) return { action: 'invalid' };
  const installed = findInstalledModel(models, name);
  if (installed) return { action: 'exists', installed };
  return { action: 'pull' };
}
