#!/usr/bin/env node
/**
 * Audit a desktop-web mock directory for syntax, immersion-breaking UI copy,
 * UI chrome emojis, and (optionally) live dual-port Control API security & sanitization.
 *
 * Usage:
 *   node audit_mock.mjs <mock-dir> [--ui-port <port>] [--ctrl-port <port>]
 */

import fs from 'node:fs/promises';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const IMMERSION_BREAKERS = [
  /模拟/g,
  /\bsimulate\s+(qr|mobile|scan|login)\b/gi,
  /\bin\s+this\s+sandbox\b/gi,
  /\bmock\s+(login|sso|auth|scan)\b/gi,
];

const UI_CHROME_EMOJIS = /(?:🏠|💬|⚙️|⚙|🔔|🔍|📅|👥|📁|🎥|📞|⭐|📌|🔒|➕|🚀|✨|🎯|📋)/gu;

function parseArgs(argv) {
  const args = { dir: null, uiPort: null, ctrlPort: null };
  for (let i = 2; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--ui-port') {
      args.uiPort = Number(argv[++i]);
    } else if (token === '--ctrl-port') {
      args.ctrlPort = Number(argv[++i]);
    } else if (!args.dir) {
      args.dir = token;
    }
  }
  return args;
}

async function walkFiles(dir) {
  const out = [];
  const entries = await fs.readdir(dir, { withFileTypes: true });
  for (const entry of entries) {
    if (entry.name === 'node_modules' || entry.name === '.state' || entry.name === '.git') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...(await walkFiles(full)));
    } else if (entry.isFile()) {
      out.push(full);
    }
  }
  return out;
}

function hasRawPasswordField(obj) {
  if (!obj || typeof obj !== 'object') return false;
  if (Array.isArray(obj)) return obj.some(hasRawPasswordField);
  for (const [k, v] of Object.entries(obj)) {
    if (k.toLowerCase() === 'password' && typeof v === 'string' && v.length > 0) return true;
    if (hasRawPasswordField(v)) return true;
  }
  return false;
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.dir) {
    console.error('Usage: node audit_mock.mjs <mock-dir> [--ui-port <port>] [--ctrl-port <port>]');
    process.exit(1);
  }

  const root = path.resolve(args.dir);
  const failures = [];
  const warnings = [];
  const passes = [];

  const files = await walkFiles(root);
  const jsFiles = files.filter((f) => f.endsWith('.mjs') || f.endsWith('.js'));
  const publicFiles = files.filter((f) => path.relative(root, f).startsWith(`public${path.sep}`));
  const htmlFiles = publicFiles.filter((f) => f.endsWith('.html'));

  // 1. Syntax check all JS/MJS files
  for (const file of jsFiles) {
    try {
      execFileSync(process.execPath, ['--check', file], { stdio: 'pipe' });
    } catch (err) {
      failures.push(`Syntax error in ${path.relative(root, file)}: ${err.stderr?.toString().trim() || err.message}`);
    }
  }
  if (jsFiles.length > 0 && failures.length === 0) {
    passes.push(`Syntax check passed (${jsFiles.length} JS/MJS files)`);
  }

  // 2. Check immersion-breaking wording in public/
  const copyHits = [];
  for (const file of publicFiles) {
    if (!/\.(html|js|css)$/i.test(file)) continue;
    const content = await fs.readFile(file, 'utf8');
    const lines = content.split('\n');
    lines.forEach((line, idx) => {
      for (const re of IMMERSION_BREAKERS) {
        re.lastIndex = 0;
        if (re.test(line)) {
          copyHits.push(`${path.relative(root, file)}:${idx + 1}: ${line.trim()}`);
        }
      }
    });
  }
  if (copyHits.length > 0) {
    failures.push(`Immersion-breaking UI copy found:\n  - ${copyHits.join('\n  - ')}`);
  } else {
    passes.push('No immersion-breaking copy (模拟 / Simulate / sandbox) found in public/');
  }

  // 3. Check UI chrome emojis in public/*.html
  const emojiHits = [];
  for (const file of htmlFiles) {
    const content = await fs.readFile(file, 'utf8');
    const lines = content.split('\n');
    lines.forEach((line, idx) => {
      UI_CHROME_EMOJIS.lastIndex = 0;
      if (UI_CHROME_EMOJIS.test(line)) {
        emojiHits.push(`${path.relative(root, file)}:${idx + 1}: ${line.trim()}`);
      }
    });
  }
  if (emojiHits.length > 0) {
    warnings.push(`Possible UI chrome emojis in HTML (prefer monochrome SVG):\n  - ${emojiHits.join('\n  - ')}`);
  } else if (htmlFiles.length > 0) {
    passes.push('No UI chrome emojis found in public/*.html');
  }

  // 4. Static check for Control API cross-site 403 guard in server.mjs
  const serverFile = path.join(root, 'server.mjs');
  try {
    const serverSrc = await fs.readFile(serverFile, 'utf8');
    if (serverSrc.includes('sec-fetch-site') && serverSrc.includes('403')) {
      passes.push('server.mjs includes cross-site 403 guard');
    } else {
      warnings.push('server.mjs may be missing sec-fetch-site / 403 Control API guard');
    }
  } catch {
    warnings.push('No server.mjs found at mock root');
  }

  // 5. Optional live runtime checks
  if (args.uiPort) {
    try {
      const uiRes = await fetch(`http://127.0.0.1:${args.uiPort}/`);
      if (uiRes.status === 200) {
        passes.push(`UI GET / returned 200 on port ${args.uiPort}`);
      } else {
        failures.push(`UI GET / returned ${uiRes.status} on port ${args.uiPort}`);
      }

      const stateRes = await fetch(`http://127.0.0.1:${args.uiPort}/api/state`);
      if (stateRes.status === 200) {
        const data = await stateRes.json();
        if (hasRawPasswordField(data)) {
          failures.push(`UI GET /api/state leaked raw password field on port ${args.uiPort}`);
        } else {
          passes.push(`UI GET /api/state returned sanitized JSON on port ${args.uiPort}`);
        }
      } else {
        failures.push(`UI GET /api/state returned ${stateRes.status} on port ${args.uiPort}`);
      }
    } catch (err) {
      failures.push(`UI runtime check failed on port ${args.uiPort}: ${err.message}`);
    }
  }

  if (args.ctrlPort) {
    try {
      const okRes = await fetch(`http://127.0.0.1:${args.ctrlPort}/state`);
      if (okRes.status === 200) {
        passes.push(`Control GET /state returned 200 on port ${args.ctrlPort}`);
      } else {
        failures.push(`Control GET /state returned ${okRes.status} on port ${args.ctrlPort}`);
      }

      const blockedOrigin = await fetch(`http://127.0.0.1:${args.ctrlPort}/state`, {
        headers: { Origin: `http://127.0.0.1:${args.uiPort || 4200}` },
      });
      const blockedFetchSite = await fetch(`http://127.0.0.1:${args.ctrlPort}/state`, {
        headers: { 'Sec-Fetch-Site': 'same-site' },
      });
      if (blockedOrigin.status === 403 && blockedFetchSite.status === 403) {
        passes.push(`Control API rejected Origin and Sec-Fetch-Site with 403 on port ${args.ctrlPort}`);
      } else {
        failures.push(
          `Control API cross-site guard failed (Origin=${blockedOrigin.status}, Sec-Fetch-Site=${blockedFetchSite.status})`
        );
      }
    } catch (err) {
      failures.push(`Control runtime check failed on port ${args.ctrlPort}: ${err.message}`);
    }
  }

  for (const p of passes) console.log(`[PASS] ${p}`);
  for (const w of warnings) console.warn(`[WARN] ${w}`);
  for (const f of failures) console.error(`[FAIL] ${f}`);

  process.exit(failures.length > 0 ? 1 : 0);
}

main();
