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

for (const name of readdirSync(join(SRC, 'features'))) {
  const folder = join(SRC, 'features', name);
  if (!statSync(folder).isDirectory()) {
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

  if (/^features\/[^/]+\/index\.js$/.test(here)) {
    const code = text.replace(/\/\/.*$/gm, '').trim();
    if (!code.split(/;\s*/).filter(Boolean).every((s) => /^export\s[\s\S]*\sfrom\s'[^']+'$/.test(s.trim()))) {
      problems.push(`${here}: an index.js only re-exports`);
    }
  }

  if (isTest) continue;
  if (text.includes('import.meta.env') && !EXCEPTIONS.env.has(here)) {
    problems.push(`${here}: reads import.meta.env (only config/env.js does)`);
  }
  if (/\bfetch\(|new WebSocket\(/.test(text) && !here.startsWith('shared/api/') && !EXCEPTIONS.network.has(here)) {
    problems.push(`${here}: calls fetch or opens a WebSocket (only shared/api does)`);
  }
}

for (const problem of problems) console.log(problem);
console.log(`frontend structure: ${problems.length ? `${problems.length} problem(s)` : 'OK'}`);
process.exit(problems.length ? 1 : 0);
