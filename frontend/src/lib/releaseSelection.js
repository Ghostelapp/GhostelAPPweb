// Public API results are authoritative; bundled addresses only cover outages.
function httpsDownload(value, fallback) {
  try { return new URL(value).protocol === 'https:' ? value : fallback; }
  catch { return fallback; }
}

export function normalizeReleaseCenter(data, fallback) {
  const releases = data?.releases || {};
  const android = releases.android || {};
  const desktop = releases.desktop || {};
  const apkUrl = httpsDownload(android.download_url, fallback.apkUrl);
  return {
    version: android.version && apkUrl !== fallback.apkUrl
      ? `${android.version}${android.build_number ? ` (${android.build_number})` : ''}`
      : android.version || fallback.version,
    apkUrl,
    desktopUrl: httpsDownload(desktop.download_url, fallback.desktopUrl),
  };
}

export function normalizeGithubRelease(release, fallback) {
  const assets = Array.isArray(release?.assets) ? release.assets : [];
  const apk = assets.find(asset => asset?.name === 'Ghostel-Android.apk') ||
    assets.find(asset => /^Ghostel-Android-[\w.-]+\.apk$/.test(asset?.name || ''));
  const desktop = assets.find(asset => asset?.name === 'Ghostel-Desktop-Windows-Setup.exe');
  return {
    version: apk ? String(release.tag_name || release.name || fallback.version).replace(/^v/, '') : fallback.version,
    apkUrl: httpsDownload(apk?.browser_download_url, fallback.apkUrl),
    desktopUrl: httpsDownload(desktop?.browser_download_url, fallback.desktopUrl),
  };
}
