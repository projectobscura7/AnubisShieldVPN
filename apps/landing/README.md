# Landing Page (Hostinger Ready)

One-page marketing site for AnubisShield VPN with a live, data-driven experience.

## Files

- `index.html` — page markup
- `styles.css` — gold design system, circular orbit motion, live-data components
- `app.js` — animation engine (particle network, orbit interactions) + live data loaders
- `config.js` — runtime API/control-plane base URLs
- `serve.py` — local dev server with `/api/*` and `/cp/*` reverse proxy

## Local Preview (live data)

The page loads live data from the FastAPI backend (port 8000) and the control plane
(port 8010). CORS is avoided by serving the page same-origin with a small proxy:

```powershell
# from the repository root (API + control plane must already be running)
.venv\Scripts\python.exe apps\landing\serve.py 8082
```

Open <http://127.0.0.1:8082/>.

Routes served by `serve.py`:

| Page path | Proxied to | Used for |
|-----------|-----------|----------|
| `/api/*` | `http://127.0.0.1:8000/*` | `/v1/status`, `/v1/billing/plans`, `/health/live` |
| `/cp/*` | `http://127.0.0.1:8010/*` | `/v1/nodes` (live regions, health, sessions) |

Override targets with `ANUBIS_API_BASE` / `ANUBIS_CP_BASE`, or the port with
`ANUBIS_LANDING_PORT`.

## Live Sections

- **Stats bar** — regions online, healthy nodes, active tunnels, measured API latency.
- **Live Network** — node cards from the control plane with region filter tabs,
  capacity bars, per-node health, and a Refresh button.
- **Service Health** — component status from `/v1/status`.
- **Connection Check** — client-side round-trip measurement to `/health/live`.
- **Plans & Pricing** — live cards from `/v1/billing/plans`.
- **CTA status panel** — live overall status + API round-trip.

All data refreshes every 30s (`config.js` → `refreshMs`) and pauses while the tab
is hidden. If a backend is unreachable the page degrades gracefully: the network
shows a retry state, plans fall back to standard tiers, and latency shows `—`.

## Before Publishing

1. Replace Android and iOS download links.
2. Replace support email.
3. Replace legal links (Privacy Policy, Terms of Service, Service Status).
4. Verify the click-tracking hook forwards `launch_cta_click` into your analytics stack.
5. Confirm the Android link uses the final public Play Store package URL.
6. Confirm the iOS link points to the final TestFlight / App Store path.
7. Update any campaign URLs or UTM parameters before sharing publicly.

## Launch Wiring

- The page already includes `data-analytics` attributes on the main CTAs.
- The page pushes CTA clicks into `window.dataLayer` when present.
- Support contact is `support@anubisshield.vpn`.
- Privacy, Terms, and Service Status remain the visible trust links.

## Hostinger Deploy (Shared Hosting — static)

1. In Hostinger hPanel, open **File Manager**.
2. Go to your domain `public_html` folder.
3. Upload `index.html`, `styles.css`, `app.js`, and `config.js`.
4. Edit `config.js`: set `apiBase` and `controlPlaneBase` to the public backend
   URLs (e.g. `https://api.anubisshield.vpn`, `https://cp.anubisshield.vpn`) and
   allow the landing origin in backend CORS.
5. If an old page exists, back it up and replace it.
6. Open your domain and hard refresh (Ctrl+F5).
7. Re-test download buttons, live nodes/pricing/status, support mailto link, and analytics.

Without a reachable backend, the page still renders and shows graceful fallbacks.

## Notes

- This page is static; only the local preview uses `serve.py` for the proxy.
- Keep VPN API and control-plane hosting separate from shared hosting.
- Use Hostinger only for the marketing/download site, not the VPN backend.
