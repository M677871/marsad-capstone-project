// Check that the dashboard still follows docs/ARCHITECTURE_STANDARD.md §8.
//
//   node scripts/check-structure.mjs        (run from marsad/frontend)
//
// It reads the source only. Every breach is printed, and the exit code is 1 if there is any.
//
// 1. A feature folder holds index.js and layer folders only (pages, components, hooks, services,
//    ui, data, utils, styles).
// 2. A feature never imports another feature; shared/ and config/ never import a feature.
// 3. A feature's index.js only re-exports.
// 4. Only src/config/env.js reads import.meta.env.
// 5. Only src/shared/api/ calls fetch or opens a WebSocket.
//
// The named exceptions are recorded in ARCHITECTURE_STANDARD.md §7: the login handshake
// (features/auth, shared/auth/sisLogin.js), Vite's own base path in LoginLayout.jsx, the
// reports' file download (features/reporting/services/reporting.service.js), and the two
// characterization suites that span several features (src/features/*.characterization.test.jsx).

import console from 'node:console';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';

const SRC = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const LAYERS = new Set(['pages', 'components', 'hooks', 'services', 'ui', 'data', 'utils', 'styles']);
const HANDSHAKE = 'features/auth';
const EXCEPTIONS = {
  env: new Set(['config/env.js', 'shared/auth/sisLogin.js', 'shared/layout/LoginLayout.jsx']),
  network: new Set(['features/reporting/services/reporting.service.js']),
};
const IMPORT = /(?:import|export)\s[^;]*?from\s+'([^']+)'|import\s+'([^']+)'/g;

const problems = [];
const posix = (path) => relative(SRC, path).split('\\').join('/');

function files(folder) {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

// 1. the shape of each feature
for (const name of readdirSync(join(SRC, 'features'))) {
  const folder = join(SRC, 'features', name);
  if (!statSync(folder).isDirectory()) {
    // The two characterization suites that span several features live here (frontend/README.md).
    if (!/\.characterization\.test\.jsx$/.test(name)) problems.push(`features/${name}: a file outside any feature`);
    continue;
  }
  if (`features/${name}` === HANDSHAKE) continue;
  for (const entry of readdirSync(folder)) {
    const isDir = statSync(join(folder, entry)).isDirectory();
    if (isDir && !LAYERS.has(entry)) problems.push(`features/${name}/${entry}/: not a layer folder`);
    if (!isDir && entry !== 'index.js') problems.push(`features/${name}/${entry}: a loose file`);
  }
}

const featureOf = (path) => /^features\/([^/]+)/.exec(path)?.[1] ?? null;

for (const path of files(SRC).filter((p) => /\.(jsx?|css)$/.test(p))) {
  const here = posix(path);
  const text = readFileSync(path, 'utf8');
  const isTest = /\.test\.jsx?$/.test(here) || here.startsWith('test/');

  // 2. boundaries
  for (const match of text.matchAll(IMPORT)) {
    const spec = match[1] ?? match[2];
    if (!spec.startsWith('.')) continue;
    const target = posix(resolve(dirname(path), spec));
    if (!existsSync(resolve(dirname(path), spec))) problems.push(`${here}: imports a missing ${spec}`);
    const from = featureOf(here);
    const to = featureOf(target);
    if (to && from && from !== to) problems.push(`${here}: imports another feature (${target})`);
    if (to && !from && here !== 'App.jsx') problems.push(`${here}: imports a feature (${target})`);
  }

  // 3. index.js only re-exports
  if (/^features\/[^/]+\/index\.js$/.test(here)) {
    const code = text.replace(/\/\/.*$/gm, '').trim();
    if (!code.split(/;\s*/).filter(Boolean).every((s) => /^export\s[\s\S]*\sfrom\s'[^']+'$/.test(s.trim()))) {
      problems.push(`${here}: an index.js only re-exports`);
    }
  }

  if (isTest) continue;
  // 4. configuration is read in one place
  if (text.includes('import.meta.env') && !EXCEPTIONS.env.has(here)) {
    problems.push(`${here}: reads import.meta.env (only config/env.js does)`);
  }
  // 5. the network goes through shared/api
  if (/\bfetch\(|new WebSocket\(/.test(text) && !here.startsWith('shared/api/') && !EXCEPTIONS.network.has(here)) {
    problems.push(`${here}: calls fetch or opens a WebSocket (only shared/api does)`);
  }
}

for (const problem of problems) console.log(problem);
console.log(`frontend structure: ${problems.length ? `${problems.length} problem(s)` : 'OK'}`);
process.exit(problems.length ? 1 : 0);
