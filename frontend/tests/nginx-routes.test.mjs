// Real loopback Nginx routing test. No production requests or config changes.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { readFile, writeFile, mkdir, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { createServer } from 'node:net';
import { request } from 'node:https';
import { once } from 'node:events';
import { renderBuild } from '../scripts/render-static-pages.mjs';

const nginx = process.env.NGINX || 'nginx';
const available = spawnSync(nginx, ['-v']).status === 0;
const required = process.env.REQUIRE_NGINX === '1';
const coreDeploy = process.env.GHOSTEL_CORE_DEPLOY_DIR;
const config = new URL('../../deploy/ghostel-static-routes.nginx', import.meta.url);
const template = new URL('../public/index.html', import.meta.url);

async function port() {
  const server = createServer().listen(0, '127.0.0.1');
  await once(server, 'listening');
  const value = server.address().port;
  await new Promise((ok, reject) => server.close(err => err ? reject(err) : ok()));
  return value;
}
function get(port, ca, path) {
  return new Promise((ok, reject) => {
    const req = request({ host: '127.0.0.1', servername: 'localhost', port, path, ca,
      headers: { Host: 'ghostel.app' }, timeout: 3000 }, res => {
      const buffers = [];
      res.on('data', chunk => buffers.push(chunk));
      res.on('end', () => ok({ status: res.statusCode, headers: res.headers,
        body: Buffer.concat(buffers).toString('utf8') }));
      res.on('error', reject);
    });
    req.on('error', reject);
    req.on('timeout', () => req.destroy(new Error('request timeout')));
    req.end();
  });
}
function run(command, args) {
  const result = spawnSync(command, args, { encoding: 'utf8' });
  assert.equal(result.status, 0, `${command}: ${result.stderr || result.error}`);
}

// A supplied core checkout verifies the actual two-repository configuration.
// Without it (e.g. isolated website CI) use an empty include and test only
// website routing/CSP-Report-Only. Core response headers have their own CI.
test('website TLS routes, SEO, disclosure, cache misses and security headers',
  { skip: !available && !required ? 'nginx not installed' : false }, async () => {
  assert.ok(available, 'Nginx is required');
  const root = await mkdtemp(join(tmpdir(), 'ghostel-nginx-'));
  let processHandle;
  try {
    const www = join(root, 'www');
    await mkdir(join(www, 'static/js'), { recursive: true });
    await mkdir(join(www, 'tester-access/example'), { recursive: true });
    await writeFile(join(www, 'static/js/main.123.js'), '/* bundle */');
    await writeFile(join(www, 'tester-access/example/index.html'), 'legacy tester page');
    await writeFile(join(www, 'index.html'), await readFile(template, 'utf8'));
    await renderBuild(www);
    const snippet = join(root, 'headers.conf');
    let map = '';
    if (coreDeploy) {
      map = await readFile(resolve(coreDeploy, 'ghostel-hsts-map.conf'), 'utf8');
      await writeFile(snippet, await readFile(resolve(coreDeploy, 'snippets/ghostel-security-headers.conf')));
    } else await writeFile(snippet, '# Website routing-only fixture\n');
    const site = (await readFile(config, 'utf8')).replace('/etc/nginx/snippets/ghostel-security-headers.conf', snippet);
    const cert = join(root, 'cert.pem'), key = join(root, 'key.pem');
    run('openssl', ['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost',
      '-addext','subjectAltName=DNS:localhost','-keyout',key,'-out',cert]);
    const listen = await port();
    const conf = join(root, 'nginx.conf');
    await writeFile(conf, `pid ${root}/nginx.pid;\nerror_log stderr;\nevents {}\nhttp {\nabsolute_redirect off;\naccess_log off;\nclient_body_temp_path ${root}/body;\nproxy_temp_path ${root}/proxy;\nfastcgi_temp_path ${root}/fastcgi;\nuwsgi_temp_path ${root}/uwsgi;\nscgi_temp_path ${root}/scgi;\ntypes { text/html html; text/plain txt; application/javascript js; }\n${map}\nserver { listen 127.0.0.1:${listen} ssl; server_name ghostel.app; root ${www}; index index.html; ssl_certificate ${cert}; ssl_certificate_key ${key};\n${site}\n}\n}\n`);
    const args = ['-p', root, '-c', conf];
    run(nginx, [...args, '-t']);
    processHandle = spawn(nginx, [...args, '-g', 'daemon off;'], { stdio: ['ignore', 'ignore', 'ignore'] });
    const ca = await readFile(cert);
    let ready = false;
    for (let i = 0; i < 50; i++) {
      try { await get(listen, ca, '/'); ready = true; break; }
      catch { if (processHandle.exitCode !== null) break; await new Promise(ok => setTimeout(ok, 100)); }
    }
    assert.ok(ready, 'Nginx failed to start');
    const allHeaders = res => {
      assert.match(res.headers['content-security-policy-report-only'], /default-src 'self'/);
      if (coreDeploy) {
        assert.equal(res.headers['x-frame-options'], 'DENY');
        assert.equal(res.headers['x-content-type-options'], 'nosniff');
        assert.equal(res.headers['strict-transport-security'], 'max-age=31536000');
        assert.match(res.headers['content-security-policy'], /frame-ancestors 'none'/);
        assert.match(res.headers['permissions-policy'], /camera=\(self\), microphone=\(self\)/);
      }
      assert.equal(res.headers.server, 'nginx');
    };
    for (const route of ['/','/contact','/status','/updates','/privacy','/terms','/delete-account','/testers']) {
      const page = await get(listen, ca, route);
      assert.equal(page.status, 200, route);
      assert.ok(page.body.includes(`rel="canonical" href="https://ghostel.app${route}"`), route);
      assert.match(page.body, /name="robots" content="index, follow"/);
      allHeaders(page);
    }
    for (const route of ['/admin/users','/account','/reset-password?token=synthetic','/unknown']) {
      const page = await get(listen, ca, route);
      assert.equal(page.status, 200, route);
      assert.match(page.body, /name="robots" content="noindex, nofollow"/);
      assert.doesNotMatch(page.body, /rel="canonical"|id="ghostel-app-schema"/);
      allHeaders(page);
    }
    const redirect = await get(listen, ca, '/testers/?lang=pl');
    assert.equal(redirect.status, 301);
    assert.equal(redirect.headers.location, '/testers?lang=pl');
    allHeaders(redirect);
    const file = await get(listen, ca, '/.well-known/security.txt');
    assert.equal(file.status, 200);
    assert.match(file.headers['content-type'], /^text\/plain/);
    assert.match(file.body, /Contact: mailto:adminghostel@proton\.me/);
    allHeaders(file);
    await rm(join(www, '.well-known/security.txt'));
    const missingDisclosure = await get(listen, ca, '/.well-known/security.txt');
    assert.equal(missingDisclosure.status, 404);
    assert.doesNotMatch(missingDisclosure.body, /data-static-page/);
    allHeaders(missingDisclosure);
    const asset = await get(listen, ca, '/static/js/main.123.js');
    assert.equal(asset.status, 200);
    assert.equal(asset.body, '/* bundle */');
    allHeaders(asset);
    const missing = await get(listen, ca, '/static/js/missing.js');
    assert.equal(missing.status, 404);
    assert.doesNotMatch(missing.body, /data-static-page/);
    allHeaders(missing);
    const old = await get(listen, ca, '/tester-access/example/');
    assert.equal(old.status, 200);
    assert.equal(old.body, 'legacy tester page');
    allHeaders(old);
  } finally {
    if (processHandle && processHandle.exitCode === null) {
      const exited = once(processHandle, 'exit');
      processHandle.kill('SIGTERM');
      await exited;
    }
    await rm(root, { recursive: true, force: true });
  }
});
