import { readFile, readdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const root = new URL('./', import.meta.url);
const pages = ['README.md', 'activity-diagrams/README.md'];
const fence = '```';
const marker = /^<!-- diagram: ([a-z0-9/-]+\.mmd) -->$/gm;
const preview = /^<!-- diagram: ([a-z0-9/-]+\.mmd) -->\n\n```mermaid\n[\s\S]*?^```$/gm;
const normalize = (text) => text.replaceAll('\r\n', '\n');

async function sync(check) {
  const entries = await readdir(fileURLToPath(root), { recursive: true });
  const sources = new Map(
    await Promise.all(entries.filter((name) => name.endsWith('.mmd')).map(async (name) => {
      const path = name.replaceAll('\\', '/');
      const source = normalize(await readFile(new URL(path, root), 'utf8'));
      return [path, source.replace(/\n$/, '')];
    })),
  );
  const seen = new Set();
  const changes = [];

  for (const page of pages) {
    const url = new URL(page, root);
    const original = await readFile(url, 'utf8');
    const current = normalize(original);
    const blocks = [...current.matchAll(preview)].length;
    if (blocks !== [...current.matchAll(marker)].length || blocks !== [...current.matchAll(/^```mermaid$/gm)].length) {
      throw new Error(`${page} has a Mermaid block without a valid source marker, or a marker without a block.`);
    }
    const next = current.replace(preview, (_block, source) => {
      if (!sources.has(source)) throw new Error(`${page} names an unknown diagram: ${source}`);
      if (seen.has(source)) throw new Error(`${source} has more than one preview.`);
      seen.add(source);
      return `<!-- diagram: ${source} -->\n\n${fence}mermaid\n${sources.get(source)}\n${fence}`;
    });
    if (next !== current) changes.push({ page, url, next, crlf: original.includes('\r\n') });
  }

  const missing = [...sources.keys()].filter((source) => !seen.has(source));
  if (missing.length) throw new Error(`Missing Mermaid previews: ${missing.join(', ')}`);
  if (check && changes.length) {
    throw new Error(`Outdated previews in ${changes.map(({ page }) => page).join(', ')}. Run node docs/design/sync-previews.mjs.`);
  }
  for (const { url, next, crlf } of changes) {
    await writeFile(url, crlf ? next.replaceAll('\n', '\r\n') : next);
  }
  console.log(`${sources.size} Mermaid previews synchronized across ${pages.length} pages.`);
}

try {
  const args = process.argv.slice(2);
  if (args.length && (args.length !== 1 || args[0] !== '--check')) {
    throw new Error('Usage: node docs/design/sync-previews.mjs [--check]');
  }
  await sync(args.length === 1);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
