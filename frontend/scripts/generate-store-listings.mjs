// Reuse the published feature catalogue; never publish to a store from a build.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
const product = JSON.parse(await readFile(new URL('../src/content/product.json', import.meta.url), 'utf8'));
const destination = new URL('../../docs/product/store-listings/', import.meta.url);
await mkdir(destination, { recursive: true });
for (const [language, copy] of Object.entries(product)) {
  const description = ['ghostel.app', copy.subtitle,
    copy.features.map(([title, detail]) => `${title} — ${detail}`).join('\n'),
    `${copy.featuresNote}\n${copy.callsNote}`,
    copy.security.map(([title, detail]) => `${title} — ${detail}`).join('\n'),
    `${copy.securityNote}\n${copy.timers}`,
    'https://ghostel.app/privacy\nhttps://ghostel.app/delete-account\nhttps://ghostel.app/contact',
  ].join('\n\n');
  const listing = { name: 'ghostel.app', ...copy.store, description, promotionalText: copy.summary,
    supportUrl: 'https://ghostel.app/contact', marketingUrl: 'https://ghostel.app/' };
  assert.ok(listing.subtitle.length <= 30 && listing.shortDescription.length <= 80);
  assert.ok(listing.description.length <= 4000 && listing.promotionalText.length <= 170);
  await writeFile(new URL(`${language}.json`, destination), JSON.stringify(listing, null, 2) + '\n');
}
console.log(`Prepared ${Object.keys(product).length} store localizations; no store publication performed.`);
