import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const source = fs.readFileSync(new URL('../src/lib/releaseSelection.js', import.meta.url), 'utf8');
const { normalizeReleaseCenter, normalizeGithubRelease } = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const fallback = {version:'1.4.56 beta (64)',apkUrl:'https://example.com/64.apk',desktopUrl:'https://example.com/desktop.exe'};
test('current Release Center APK wins, including rollback to an older version', () => {
  for (const build of [65,63]) {
    const result = normalizeReleaseCenter({releases:{android:{version:'1.4.57',build_number:String(build),download_url:`https://example.com/${build}.apk`}}},fallback);
    assert.equal(result.apkUrl,`https://example.com/${build}.apk`);
    assert.equal(result.version,`1.4.57 (${build})`);
  }
});
test('missing or unsafe downloads retain the known fallback', () => {
  assert.deepEqual(normalizeReleaseCenter({},fallback),fallback);
  assert.equal(normalizeReleaseCenter({releases:{android:{download_url:'javascript:alert(1)'}}},fallback).apkUrl,fallback.apkUrl);
});
test('GitHub APK fallback updates the asset and version together', () => {
  assert.deepEqual(normalizeGithubRelease({tag_name:'v1.4.57',assets:[{name:'Ghostel-Android-1.4.57-beta.65.apk',browser_download_url:'https://example.com/65.apk'}]},fallback),{...fallback,version:'1.4.57',apkUrl:'https://example.com/65.apk'});
  assert.deepEqual(normalizeGithubRelease({tag_name:'v9',assets:[]},fallback),fallback);
});
