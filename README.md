# Ghostel Website

Production website and admin panel for `ghostel.app`.

## VPS Deployment

On the VPS the React build is not served directly from the repository. Nginx
serves `ghostel.app` from `/var/www/ghostel`, so every deployment must copy the
fresh `frontend/build` output there after the build completes.

Run this on the VPS:

```bash
cd ~/apps/GhostelAPPweb
bash scripts/deploy-vps-website.sh
```

The script does the full website deploy:

- pulls `origin/GhostelWebApp` with `--ff-only`;
- validates the backend Python files;
- restarts `ghostel-web-api`;
- installs frontend dependencies and runs the production build;
- copies `frontend/build` into `/var/www/ghostel`;
- validates and reloads nginx.

If nginx still shows an older frontend, verify that `/var/www/ghostel/index.html`
references the same `main.<hash>.js` file as `frontend/build/index.html`.

## Stage 2 — static HTML and proxy security rollout

The production build now writes public route HTML files (`index.html`,
`contact.html`, `status.html`, `updates.html`, `privacy.html`, `terms.html`,
`delete-account.html`, `testers.html`) and a `spa.html` fallback with noindex.
This is a build-time public summary, not dynamic SSR; the same React application
mounts in the existing root and live release data comes from the existing API.

Before deploying, review the actual VPS config and back it up. Install the
header snippet/map from app-Gostel PR #7, then merge `deploy/ghostel-static-routes.nginx`
into the existing TLS virtual host (do not duplicate location blocks or remove
TLS/ACME configuration). The root must point to the deployed build. Existing
special download locations must be preserved. Confirm `support@ghostel.app` is
monitored for vulnerability reports and renew `security.txt` before expiry.
For the panel API on direct loopback Nginx, set `X-Forwarded-For $remote_addr`
and use Uvicorn `--proxy-headers --forwarded-allow-ips=127.0.0.1`; if a CDN is
upstream use its verified real-IP configuration and restrict direct origin access.
Never trust forwarded headers directly from internet clients.

After an approved staging rollout, verify with GET (without executing JS):

- `/`, `/testers`, `/privacy` return route-specific HTML, metadata and public links;
- `/admin/users`, `/account`, `/reset-password` return the SPA shell with noindex;
- `/.well-known/security.txt` is plain text, not the SPA fallback;
- `/#download`, release selection, login, reset, admin navigation and CSV exports
  work with JavaScript; check the CSP Report-Only console and all assets;
- validate Nginx using `nginx -t`, check headers, then run FlawPilot again only
  after approved production deployment. Preserve backup and rollback path.

Offline checks (no database or live service):

```bash
python -m unittest discover -s backend/tests -p 'test_security_offline_unit.py' -v
node --test frontend/tests/*.mjs
```
