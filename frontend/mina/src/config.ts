export const API = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8080';
export const TOKEN = import.meta.env.VITE_JARVIS_TOKEN ?? '';

// Fallback list; the backend /capabilities endpoint sends the real one.
export const MODELS = ['auto', 'zai', 'groq', 'openrouter'];
export const MODES = ['Assistant', 'Coder', 'Researcher', 'Friend'];
