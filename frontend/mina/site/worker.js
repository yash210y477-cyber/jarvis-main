// Sites worker: serves the built frontend (dist/) and lets the SPA handle routes.
export default {
  async fetch(request, env) {
    return env.ASSETS.fetch(request);
  },
};
