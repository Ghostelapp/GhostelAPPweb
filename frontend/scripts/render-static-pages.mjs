// Build-time public HTML, not a second application or a dynamic SSR service.
// Preserve CRA's hashed assets and boot the existing React router for every route.
import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const origin = 'https://ghostel.app';
const appSchema = JSON.parse(await readFile(new URL('../src/constants/seo-application.json', import.meta.url), 'utf8'));
const product = JSON.parse(await readFile(new URL('../src/content/product.json', import.meta.url), 'utf8'));
const pages = {
  '/': { title: 'ghostel.app | Private encrypted messaging', description: 'Private encrypted conversations, voice calls, push notifications and secure contact management in one app.', heading: 'ghostel.app — conversations under your control', body: 'Message, share attachments and make voice calls in an app designed around privacy. Ghostel offers account protection, message encryption and contact management.', extra: '<h2>Features</h2><ul><li>Private messages and group conversations with encryption on supported devices.</li><li>Voice calls, notifications and contact management.</li><li>Two-factor authentication and account privacy controls.</li></ul><section id="download"><h2>Download and public beta</h2><p>Android is available as a beta APK. Check the testing program for the current iOS TestFlight availability and installation instructions.</p><p><a href="/testers">Open the public testing program</a> · <a href="/updates">Release updates</a></p></section>' },
  '/contact': { title: 'Contact support | ghostel.app', description: 'Contact Ghostel support for account, technical, security or feedback issues.', heading: 'Contact Ghostel support', body: 'Contact support for account, privacy, security or technical questions: support@ghostel.app. Never send passwords, verification codes or private keys.' },
  '/status': { title: 'System status | ghostel.app', description: 'Live status for the Ghostel website, mobile API and panel API.', heading: 'Ghostel system status', body: 'View current service availability and incident updates for the website, mobile API and administration API. Enable JavaScript for live status.' },
  '/updates': { title: 'Build changelog | ghostel.app', description: 'Public changelog for Ghostel Android, iOS, website and admin panel builds.', heading: 'Release updates and changelog', body: 'Review Ghostel releases for Android, iOS, the website and backend. Enable JavaScript to retrieve the latest published release information.' },
  '/privacy': { title: 'Privacy policy | ghostel.app', description: 'How ghostel.app processes account, device, support and website analytics data.', heading: 'Privacy policy', body: 'Learn how Ghostel handles account, device, support and website analytics data. For privacy, security or account data matters, contact support@ghostel.app. Enable JavaScript to read the full policy.' },
  '/terms': { title: 'Terms | ghostel.app', description: 'Terms and service rules for ghostel.app.', heading: 'Terms of service', body: 'Review the service rules for Ghostel accounts and the use of the application. Enable JavaScript to read the full terms.' },
  '/delete-account': { title: 'Delete account | ghostel.app', description: 'Instructions for deleting your ghostel.app account and related private data.', heading: 'Delete your account', body: 'Find instructions for deleting your Ghostel account and related data. Enable JavaScript for the complete instructions, or contact support@ghostel.app.' },
  '/testers': { title: 'Ghostel public testing program | Android and iOS', description: 'Join Ghostel public testing on Android and iOS and report bugs.', heading: 'Ghostel public testing program', body: 'Test Ghostel on Android or iOS, review installation instructions and submit actionable bug reports through the public testing program. Enable JavaScript for current download links and the report form.' },
};
pages['/'].description = product.en.summary;
pages['/'].body = product.en.subtitle;
pages['/'].extra = '<h2>Features</h2><ul>' + product.en.features.map(([title, detail]) => `<li>${title}: ${detail}</li>`).join('') + '</ul><h2>Availability</h2><ul>' + product.en.availability.map(([platform, status]) => `<li>${platform}: ${status}</li>`).join('') + '</ul><p>' + product.en.securityNote + '</p><section id="download"><h2>Download and public beta</h2><a href="/testers">Open the testing program</a></section>';
const privatePage = { title: 'ghostel.app', description: 'Ghostel private area. Enable JavaScript to continue.', heading: 'ghostel.app', body: 'Enable JavaScript to continue to the requested page.' };
const links = Object.entries(pages).filter(([path]) => path !== '/').map(([path, page]) => `<a href="${path}">${page.heading}</a>`).join('');
const escape = text => String(text).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const matchAttribute = (name, value) => `\\b${name}\\s*=\\s*(?:"${value}"|'${value}'|${value}(?=\\s|/?>))`;
function replaceTag(html, tag, attr, value, replacement) {
  const pattern = new RegExp(`<${tag}\\b(?=[^>]*${matchAttribute(attr, value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))})[^>]*>`, 'gi');
  return html.replace(pattern, () => '').replace(/<\/head>/i, () => `${replacement}</head>`);
}
function meta(html, attribute, name, value) {
  return replaceTag(html, 'meta', attribute, name, `<meta ${attribute}="${name}" content="${escape(value)}">`);
}
export function renderPage(template, path) {
  const isPublic = Object.hasOwn(pages, path);
  const page = isPublic ? pages[path] : privatePage;
  const canonical = `${origin}${isPublic && path !== '/' ? path : '/'}`;
  let html = template.replace(/<title\b[^>]*>[\s\S]*?<\/title>/i, () => `<title>${escape(page.title)}</title>`);
  html = meta(html, 'name', 'description', page.description);
  html = meta(html, 'name', 'robots', isPublic ? 'index, follow' : 'noindex, nofollow');
  html = meta(html, 'property', 'og:title', page.title);
  html = meta(html, 'property', 'og:description', page.description);
  html = meta(html, 'property', 'og:url', canonical);
  html = meta(html, 'name', 'twitter:title', page.title);
  html = meta(html, 'name', 'twitter:description', page.description);
  html = replaceTag(html, 'link', 'rel', 'canonical', isPublic ? `<link rel="canonical" href="${canonical}">` : '');
  html = html.replace(/<\/head>/i, '<link rel="stylesheet" href="/static-page.css"></head>');
  if (path === '/') {
    html = html.replace(/<\/head>/i, () => `<script type="application/ld+json" id="ghostel-app-schema">${JSON.stringify(appSchema).replace(/</g,'\\u003c')}</script></head>`);
  }
  const body = `<main data-static-page><h1>${escape(page.heading)}</h1><p>${escape(page.body)}</p>${page.extra || ''}${isPublic ? `<nav aria-label="Explore Ghostel"><a href="/">Home</a>${links}</nav>` : ''}</main>`;
  const rootPattern = /<div\b(?=[^>]*\bid\s*=\s*(?:"root"|'root'|root(?=\s|>)))[^>]*>\s*<\/div>/i;
  if (!rootPattern.test(html)) throw new Error('Expected empty CRA React root not found');
  return html.replace(rootPattern, () => `<div id="root">${body}</div>`);
}
export async function renderBuild(buildDir) {
  const template = await readFile(resolve(buildDir, 'index.html'), 'utf8');
  for (const path of Object.keys(pages)) {
    const output = path === '/' ? 'index.html' : `${path.slice(1)}.html`;
    await writeFile(resolve(buildDir, output), renderPage(template, path));
  }
  await writeFile(resolve(buildDir, 'spa.html'), renderPage(template, '/private'));
  await mkdir(resolve(buildDir, '.well-known'), {recursive:true});
  await copyFile(fileURLToPath(new URL('../public/.well-known/security.txt', import.meta.url)), resolve(buildDir, '.well-known/security.txt'));
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await renderBuild(resolve(dirname(fileURLToPath(import.meta.url)), '../build'));
}
