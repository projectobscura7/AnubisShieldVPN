/* AnubisShield landing page runtime configuration.
 *
 * With `serve.py` (local dev) the page is same-origin with the proxy:
 *   /api/*  -> FastAPI backend
 *   /cp/*   -> control-plane
 *
 * When deploying the static page without the proxy (e.g. Hostinger), replace
 * these with the full public URLs and enable CORS on the backend, e.g.:
 *   apiBase: 'https://api.anubisshield.vpn',
 *   controlPlaneBase: 'https://cp.anubisshield.vpn',
 */
window.ANUBIS_CONFIG = {
    apiBase: '/api',
    controlPlaneBase: '/cp',
    refreshMs: 30000,
};
