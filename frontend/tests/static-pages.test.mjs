import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile, writeFile, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { renderPage, renderBuild } from '../scripts/render-static-pages.mjs';

const template = await readFile(new URL('../public/index.html', import.meta.url), 'utf8');
const minified = '<!doctype html><html lang=en><head><title>Old</title><meta name=robots content="index, follow"><meta content=old name=description><link rel=canonical href=https://ghostel.app><script defer src=/static/js/main.123.js></script></head><body><div id=root></div></body></html>';

test('homepage provides visible content and a real download anchor before JS', () => {
  const html = renderPage(template, '/');
  assert.match(html, /<main data-static-page><h1>ghostel\.app/);
  assert.match(html, /<section id="download">/);
  const data = JSON.parse(html.match(/<script type="application\/ld\+json" id="ghostel-app-schema">(.*?)<\/script>/)[1]);
  assert.equal(data['@type'], 'SoftwareApplication');
  assert.equal(data.url, 'https://ghostel.app/');
  assert.doesNotMatch(html, /aggregateRating|"offers"/);
});

test('public pages have unique metadata with exactly one canonical and robots tag', () => {
  for (const page of ['/contact','/status','/privacy','/terms','/updates','/delete-account','/testers']) {
    const html = renderPage(template, page);
    assert.match(html, new RegExp(`rel="canonical" href="https://ghostel.app${page}"`));
    assert.equal((html.match(/rel="canonical"/g) || []).length, 1);
    assert.equal((html.match(/name="robots"/g) || []).length, 1);
    assert.doesNotMatch(html, /application\/ld\+json/);
  }
});

test('private shell is unindexed before its React router mounts, with no canonical or marketing schema', () => {
  for (const path of ['/admin','/reset-password','/account','/login','/unknown']) {
    const html = renderPage(template, path);
    assert.match(html, /name="robots" content="noindex, nofollow"/);
    assert.doesNotMatch(html, /rel="canonical"|application\/ld\+json|id="download"/);
    assert.match(html, /Enable JavaScript to continue to the requested page/);
  }
});

test('postbuild supports minified CRA tags and keeps hashed bundles', async () => {
  const root = await mkdtemp(join(tmpdir(), 'ghostel-static-'));
  try {
    await writeFile(join(root,'index.html'),minified);
    await renderBuild(root);
    const home = await readFile(join(root,'index.html'),'utf8');
    const fallback = await readFile(join(root,'spa.html'),'utf8');
    const testers = await readFile(join(root,'testers.html'),'utf8');
    for (const html of [home,fallback,testers]) {
      assert.match(html, /src=\/static\/js\/main\.123\.js/);
      assert.equal((html.match(/id="root"/g) || []).length, 1);
      assert.equal((html.match(/name="description"/g) || []).length, 1);
      assert.doesNotMatch(html,/content=old|name=robots/);
    }
    assert.match(fallback,/noindex, nofollow/);
    assert.match(testers,/https:\/\/ghostel.app\/testers/);
    const disclosure = await readFile(join(root,'.well-known/security.txt'),'utf8');
    assert.match(disclosure,/Contact: mailto:adminghostel@proton\.me/);
    assert.match(disclosure,/Canonical: https:\/\/ghostel.app\/\.well-known\/security.txt/);
  } finally { await rm(root,{recursive:true,force:true}); }
});
