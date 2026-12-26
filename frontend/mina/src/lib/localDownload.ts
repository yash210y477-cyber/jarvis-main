/** Rules for the local "Download model" button in Models -> Local (Ollama). */

export type DownloadButtonState = {
  connected: boolean;
  pulling: boolean;
  name: string;
};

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
