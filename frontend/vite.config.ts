import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, '..');
const DOCS_DIR = path.resolve(__dirname, '../docs');
const VIRTUAL_ID = 'virtual:local-docs';
const RESOLVED_VIRTUAL_ID = '\0' + VIRTUAL_ID;

interface LocalDocEntry {
  id: string;
  filename: string;
  title: string;
  category: string;
  summary: string;
  updated: string;
  content: string;
}

function parseFrontmatter(raw: string): { meta: Record<string, string>; body: string } {
  const m = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/);
  if (!m) return { meta: {}, body: raw };
  const meta: Record<string, string> = {};
  for (const line of m[1].split(/\r?\n/)) {
    const idx = line.indexOf(':');
    if (idx > 0) {
      const k = line.slice(0, idx).trim();
      const v = line.slice(idx + 1).trim().replace(/^["']|["']$/g, '');
      meta[k] = v;
    }
  }
  return { meta, body: m[2] };
}

function readLocalDocs(): LocalDocEntry[] {
  if (!fs.existsSync(DOCS_DIR)) return [];
  const files = fs
    .readdirSync(DOCS_DIR)
    .filter((f) => f.toLowerCase().endsWith('.md'))
    .sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'));

  return files.map((filename) => {
    const fullPath = path.join(DOCS_DIR, filename);
    const raw = fs.readFileSync(fullPath, 'utf-8');
    const { meta, body } = parseFrontmatter(raw);
    const h1 = body.match(/^#\s+(.+)$/m)?.[1]?.trim();
    const stat = fs.statSync(fullPath);
    const fallbackDate = stat.mtime.toISOString().slice(0, 10);
    return {
      id: filename.replace(/\.md$/i, ''),
      filename,
      title: meta.title || h1 || filename.replace(/\.md$/i, ''),
      category: meta.category || '攻略笔记',
      summary: meta.summary || '',
      updated: meta.updated || fallbackDate,
      content: body.trim(),
    };
  });
}

function localDocsPlugin(): Plugin {
  return {
    name: 'ck3-local-docs',
    resolveId(id) {
      if (id === VIRTUAL_ID) return RESOLVED_VIRTUAL_ID;
      return null;
    },
    load(id) {
      if (id === RESOLVED_VIRTUAL_ID) {
        const docs = readLocalDocs();
        return `export const localDocs = ${JSON.stringify(docs)};\nexport default localDocs;\n`;
      }
      return null;
    },
    configureServer(server) {
      if (fs.existsSync(DOCS_DIR)) {
        server.watcher.add(DOCS_DIR);
      }
      const reloadIfDoc = (file: string) => {
        if (path.resolve(file).startsWith(DOCS_DIR) && file.toLowerCase().endsWith('.md')) {
          const mod = server.moduleGraph.getModuleById(RESOLVED_VIRTUAL_ID);
          if (mod) {
            server.moduleGraph.invalidateModule(mod);
          }
          server.ws.send({ type: 'full-reload' });
        }
      };
      server.watcher.on('add', reloadIfDoc);
      server.watcher.on('change', reloadIfDoc);
      server.watcher.on('unlink', reloadIfDoc);
    },
  };
}

export default defineConfig({
  plugins: [react(), localDocsPlugin()],
  define: {
    __PROJECT_ROOT__: JSON.stringify(PROJECT_ROOT),
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
        changeOrigin: true,
      },
    },
  },
});
