# Ghostel: feature and listing inventory, 27 December 2026

The shared catalogue is `frontend/src/content/product.json` (Polish, English,
German, Spanish and French). Landing feature cards, security scope and platform
availability read it directly. Build-time HTML, JSON-LD, default/social metadata
and website manifest use the same English summary. `frontend/scripts/generate-store-listings.mjs`
creates reviewable App Store/Google Play copy without publishing it.

Descriptions cover 1:1/group chats, username invitations, reactions, image/file
attachments, recorded voice messages, internet voice calls and history, push
alerts, profile/status/language, blocking, 2FA, password change/reset, notification
devices, local PIN lock, account-data export and deletion. Source evidence:
app-Gostel `frontend/app/chat/[id].tsx`, `(tabs)/profile.tsx`, `settings/*`,
`src/e2ee.ts`, `src/mls/*`, and the corresponding backend routes.

Important scope: notification/lock-screen behavior depends on permissions and
battery settings; account exports are not key backups; a new device does not
automatically receive local history/keys; disappearing/view-once modes cannot
prevent screenshots or recipient copies. MLS remains staged, not globally enabled
in production. The website does not promise a completed desktop/browser product,
independent audit, certification, or message-history recovery by password reset.

Removed unsupported competitor ratings and invented customer quotations from
source. Customer-facing security text explains server metadata processing instead
of claiming the server knows nothing. App login captions are being changed from
"enterprise messaging" to a plain description in the app-Gostel source.

Store drafts are in `docs/product/store-listings/{pl,en,de,es,fr}.json`.
Their subtitle/short-description/full-description/promotional limits are checked.
They require an authenticated store session before external editing. The available
App Store Connect API key returned HTTP 401; no store publication is claimed.
No store release, binary review submission, key rotation or account change is
part of updating these text drafts.
