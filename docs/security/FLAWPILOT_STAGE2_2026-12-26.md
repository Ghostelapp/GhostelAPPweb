# Ghostel website — FlawPilot stage 2

Scope: `Ghostelapp/GhostelAPPweb` at `4373710bcd79a88d0e603273fbf46b1a0095bb51`,
follow-up to [FlawPilot ZZD2FQ](https://flawpilot.com/report/ZZD2FQ) and
[app-Gostel PR #7](https://github.com/Ghostelapp/app-Gostel/pull/7). This PR is
independent and does not deploy. The scan covers `ghostel.app`, not a full pentest.

## Findings and changes

| Finding | Evidence and correction |
|---|---|
| Insufficient initial content | CRA template contained an empty React root. Build now generates meaningful public HTML and route-specific title, description, canonical and robots for eight existing routes. No JS or API is needed to read the public summary. Existing React router still loads and retrieves live data. This is static summary generation, not full SSR of each interactive page. |
| No JSON-LD | Added one shared SoftwareApplication description on home; private routes have no schema and no initial canonical to the homepage. No invented reviews, price or version. |
| Images without dimensions | Added intrinsic aspect ratio to logo, comparison logos and tester instructions. |
| Missing security.txt | Added well-known file using existing published support contact; owner must confirm monitoring and refresh expiry before production. |
| Missing headers or exposed Nginx version | Website integration snippet uses PR #7 headers, preserves TLS and applies website-only CSP Report-Only (no external reporting). Actual Nginx config needs inspection and validation; no hard enforcement of script/media sources. |
| No detected rate limits | Panel API already has counters and HTTP 429; fixed direct reuse of untrusted forwarded headers in the loopback fallback and documented trusted Uvicorn/proxy setup. |
| Additional: CSV formula injection | Admin exports contained user-controlled strings without spreadsheet-specific sanitization. All export types now use one safe writer while preserving standard CSV quoting and numeric cells. Existing admin authentication retained. |
| Admin session review | `require_admin` relies on credential/version checks and the exact encrypted upstream browser session when configured; upstream role is refreshed. No changes to session format or native call protocols. |
| Auth pages/SEO | Public build has dedicated static files; private and unknown paths use the noindex SPA fallback before JavaScript. Requires Nginx routing from this PR. |
| OVH relay, DNS, MTA-STS, DKIM, DMARC, CAA, IPv6, HTTP/2, WAF/CDN | Not owned by this source tree; no configuration changed. See PR #7 report for verification and safe rollout requirements. |

## Validation and release gate

- 4 backend offline security tests and 7 frontend Node tests (including existing
  release selection) pass; static output tested using both the real HTML template
  and a synthetic minified build with hashed scripts. Python syntax checked.
- GitHub Actions added for tests and production frontend build, no deployment.
- Physical-device, live VPS/Nginx, actual email/DNS and admin/browser integration
  tests remain required. PR #7 GitHub Actions reported failure; logs for its Nginx
  job were unavailable, so the cause has not been established.
- Before production, run full CRA build, check generated HTML and routes in staging,
  verify CSP Report-Only in browser, verify the support mailbox, inspect and back
  up Nginx and systemd configuration, test login/password reset and all admin CSV
  exports, verify current release metadata, and repeat FlawPilot after approval.
- No changes to real DNS, OVH, VPS, mobile app, WebRTC, E2EE, WS, PushKit or CallKit.

## Handoff validation on the owner's Mac/VPS

The production CRA build and all seven frontend tests passed locally after
handoff. Four offline backend checks and the separate eleven browser-session
checks passed in an isolated Python environment on the VPS. Real Nginx header
tests for the shared snippet passed on loopback HTTP/HTTPS, including errors
and immutable assets. This is staging validation, not a production deployment.

The owner selected `adminghostel@proton.me` as the monitored security contact;
security.txt now uses that address. The support address in ordinary product
pages remains a separate contact. The new security/infrastructure-only
FlawPilot baseline is https://flawpilot.com/report/T7HPZW (26 December).
Scan scores do not establish native-call or MLS production readiness.
