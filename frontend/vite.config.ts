import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, '..');
const DOCS_DIR = path.resolve(__dirname, '../docs');
const DELETABLE_DOC_CATEGORY = '地区种田分析';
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
      const suppressedUnlinks = new Set<string>();
      const invalidateDocsModule = () => {
        const mod = server.moduleGraph.getModuleById(RESOLVED_VIRTUAL_ID);
        if (mod) {
          server.moduleGraph.invalidateModule(mod);
        }
      };
      const reloadIfDoc = (file: string, isUnlink = false) => {
        const resolved = path.resolve(file);
        if (resolved.startsWith(DOCS_DIR) && file.toLowerCase().endsWith('.md')) {
          invalidateDocsModule();
          if (isUnlink && suppressedUnlinks.has(resolved)) {
            suppressedUnlinks.delete(resolved);
            return;
          }
          server.ws.send({ type: 'full-reload' });
        }
      };
      server.watcher.on('add', (f) => reloadIfDoc(f, false));
      server.watcher.on('change', (f) => reloadIfDoc(f, false));
      server.watcher.on('unlink', (f) => reloadIfDoc(f, true));

      server.middlewares.use('/__local-docs/delete', (req, res) => {
        const sendJson = (status: number, payload: Record<string, unknown>) => {
          res.statusCode = status;
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify(payload));
        };
        if (req.method !== 'POST') {
          sendJson(405, { ok: false, error: 'Method Not Allowed' });
          return;
        }
        let body = '';
        req.on('data', (chunk) => {
          body += chunk;
          if (body.length > 65536) {
            req.destroy();
          }
        });
        req.on('end', () => {
          try {
            const parsed = JSON.parse(body || '{}');
            const filename = typeof parsed.filename === 'string' ? parsed.filename.trim() : '';
            if (!filename || !filename.toLowerCase().endsWith('.md') || path.basename(filename) !== filename) {
              sendJson(400, { ok: false, error: '无效的文档文件名' });
              return;
            }
            const fullPath = path.resolve(DOCS_DIR, filename);
            if (path.dirname(fullPath) !== DOCS_DIR || !fs.existsSync(fullPath)) {
              sendJson(404, { ok: false, error: '文档不存在' });
              return;
            }
            const raw = fs.readFileSync(fullPath, 'utf-8');
            const { meta } = parseFrontmatter(raw);
            if (meta.category !== DELETABLE_DOC_CATEGORY) {
              sendJson(403, { ok: false, error: `仅允许删除「${DELETABLE_DOC_CATEGORY}」类别的文档` });
              return;
            }
            suppressedUnlinks.add(fullPath);
            setTimeout(() => suppressedUnlinks.delete(fullPath), 2500);
            fs.unlinkSync(fullPath);
            invalidateDocsModule();
            sendJson(200, { ok: true, filename });
          } catch (err) {
            sendJson(500, { ok: false, error: err instanceof Error ? err.message : String(err) });
          }
        });
      });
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
