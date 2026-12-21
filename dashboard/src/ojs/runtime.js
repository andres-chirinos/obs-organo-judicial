import { Runtime } from '@observablehq/runtime';
import { Inspector } from '@observablehq/inspector';
import { Library } from '@observablehq/stdlib';
import * as Plot from '@observablehq/plot';
import * as Inputs from '@observablehq/inputs';
import * as d3 from 'd3';
import '@observablehq/inputs/dist/index.css';

export const PALETTE = {
  primary: '#1D4E6E',
  primaryDark: '#143850',
  green: '#4A7C59',
  accent: '#C27D2C',
  danger: '#B84A39',
  purple: '#6B5B8A',
  cyan: '#3D7A8A',
  dark: '#16181A',
  slate: '#5A626A',
  muted: '#848C94',
  light: '#E4E2DC',
  grid: '#EAE8E1',
};

export const GOOGLE_CATEGORICAL = [
  '#1D4E6E',
  '#B84A39',
  '#C27D2C',
  '#4A7C59',
  '#6B5B8A',
  '#3D7A8A',
  '#8E6B4F',
  '#7A828A',
  '#A3AAB0',
];

export const PLOT_STYLE = {
  background: 'transparent',
  color: '#16181A',
  fontSize: '12px',
  fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
};

export const DEPT_NAMES = Object.freeze({
  '01': 'Chuquisaca',
  '02': 'La Paz',
  '03': 'Cochabamba',
  '04': 'Oruro',
  '05': 'Potosí',
  '06': 'Tarija',
  '07': 'Santa Cruz',
  '08': 'Beni',
  '09': 'Pando',
});

export function getBaseUrl() {
  const raw =
    (typeof document !== 'undefined' && document.body?.dataset?.base) || '/';
  return raw.endsWith('/') ? raw : `${raw}/`;
}

export function dataUrl(relPath) {
  const clean = String(relPath ?? '').replace(/^\/+/, '');
  return `${getBaseUrl()}data/${clean}`;
}

export function resolveEl(target) {
  if (!target) return null;
  if (typeof target === 'string') return document.querySelector(target);
  return target;
}

export function createOjsModule() {
  const builtins = Object.assign(new Library(), {
    Plot: () => Plot,
    Inputs: () => Inputs,
    d3: () => d3,
  });
  const runtime = new Runtime(builtins);
  const main = runtime.module();
  main.define('baseUrl', () => getBaseUrl());
  return { runtime, main, Plot, Inputs, d3 };
}

export function defineView(main, name, target, fn, deps = []) {
  const el = resolveEl(target);
  if (!el) return null;
  el.innerHTML = '';
  main.variable(Inspector.into(el)()).define(`viewof ${name}`, deps, fn);
  return main
    .variable()
    .define(name, ['Generators', `viewof ${name}`], (G, view) => G.input(view));
}

export function defineChart(main, name, target, fn, deps = []) {
  const el = resolveEl(target);
  if (!el) return null;
  el.innerHTML = '';
  return main.variable(Inspector.into(el)()).define(name, deps, fn);
}

export function defineResponsiveWidth(
  main,
  target,
  minWidth = 320,
  maxWidth = 1140,
) {
  const el = resolveEl(target);
  const clamp = (w) =>
    Math.max(minWidth, Math.min(maxWidth, Math.floor(w || 860)));
  return main.define('width', ['Generators'], (Generators) =>
    Generators.observe((notify) => {
      let timer = null;
      const measure = () => {
        const w = el ? el.getBoundingClientRect().width : window.innerWidth - 64;
        notify(clamp(w));
      };
      measure();
      const ro =
        typeof ResizeObserver !== 'undefined' && el
          ? new ResizeObserver(() => {
              clearTimeout(timer);
              timer = setTimeout(measure, 100);
            })
          : null;
      if (ro && el) ro.observe(el);
      const onResize = () => {
        clearTimeout(timer);
        timer = setTimeout(measure, 100);
      };
      window.addEventListener('resize', onResize);
      return () => {
        clearTimeout(timer);
        if (ro) ro.disconnect();
        window.removeEventListener('resize', onResize);
      };
    }),
  );
}

/**
 * Fetch CSV preserving every cell strictly as a string (NEVER uses d3.autoType)
 * so leading-zero codes like "01"-"09" and municipal codes stay intact.
 */
export async function fetchCsvRaw(relPath) {
  return d3.csv(dataUrl(relPath));
}

export async function fetchJson(relPath) {
  const url = dataUrl(relPath);
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`No se pudo cargar ${url} (HTTP ${res.status})`);
  }
  return res.json();
}

export function toNum(v) {
  if (v === null || v === undefined) return null;
  const s = String(v).trim();
  if (!s || s === 'NA' || s === 'NaN') return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export function fmtInt(v) {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'NA';
  const rounded = Math.round(v);
  return (rounded === 0 ? 0 : rounded).toLocaleString('en-US');
}

export function fmtDec(v, digits = 2) {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'NA';
  const safe = Number(v.toFixed(digits)) === 0 ? 0 : v;
  return safe.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function fmtPct(v, digits = 1) {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'NA';
  const safe = Number(v.toFixed(digits)) === 0 ? 0 : v;
  return `${safe.toFixed(digits)}%`;
}

export function fmtSignedPct(v, digits = 2) {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'NA';
  const safe = Number(v.toFixed(digits)) === 0 ? 0 : v;
  const sign = safe > 0 ? '+' : '';
  return `${sign}${safe.toFixed(digits)}%`;
}

/**
 * Strict URL allowlist: allows only relative paths (non-protocol-relative) or
 * parsed http:/https: URLs. Rejects javascript:, data:, vbscript:, //, and
 * control characters.
 */
export function safeHref(url) {
  if (url === null || url === undefined) return null;
  const s = String(url).trim();
  if (!s || s === 'NA') return null;
  // Reject ASCII control chars that can obfuscate schemes
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    if (code <= 0x1f || code === 0x7f) return null;
  }
  if (s.startsWith('//') || s.startsWith('/\\')) return null;
  if (
    s.startsWith('/') ||
    s.startsWith('./') ||
    s.startsWith('../') ||
    s.startsWith('#') ||
    s.startsWith('?')
  ) {
    return s;
  }
  try {
    const parsed = new URL(s);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.href;
    }
    return null;
  } catch {
    return null;
  }
}

export function splitSafeUrls(raw) {
  const seen = new Set();
  const out = [];
  for (const part of String(raw ?? '').split(/[|\n]+/)) {
    const href = safeHref(part.trim());
    if (href && !seen.has(href)) {
      seen.add(href);
      out.push(href);
    }
  }
  return out;
}

export function makeLinkCell(url, label = 'Abrir ↗') {
  const safe = safeHref(url);
  if (!safe) return document.createTextNode('—');
  const a = document.createElement('a');
  a.href = safe;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  a.textContent = label;
  return a;
}

export function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Truncate categorical labels to at most `maxLen` characters while guaranteeing
 * every distinct item key receives a unique display label (preventing Observable
 * Plot y-band collisions that silently stack/hide distinct horizontal bars).
 */
export function buildUniqueShortLabels(
  items,
  maxLen,
  getKey = (d) => d.key,
  getLabel = (d) => d.label,
) {
  const limit = Math.max(4, Math.floor(Number(maxLen) || 24));
  const trunc = (s, max) => {
    const str = String(s ?? '').trim();
    if (str.length <= max) return str;
    return `${str.slice(0, Math.max(1, max - 1)).trimEnd()}…`;
  };

  const initial = (items || []).map((d) => {
    const key = String(getKey(d));
    const full = String(getLabel(d) ?? key).trim() || key;
    return { key, full, short: trunc(full, limit) };
  });

  const byShort = new Map();
  for (const entry of initial) {
    const arr = byShort.get(entry.short) || [];
    arr.push(entry);
    byShort.set(entry.short, arr);
  }

  const result = new Map();
  const used = new Set();

  for (const entry of initial) {
    if (byShort.get(entry.short).length === 1 && !used.has(entry.short)) {
      used.add(entry.short);
      result.set(entry.key, entry.short);
    }
  }

  const tailCap = Math.min(7, Math.max(2, Math.floor(limit / 3)));
  for (const entry of initial) {
    if (result.has(entry.key)) continue;
    const words = entry.full.split(/\s+/).filter(Boolean);
    const rawTail =
      words.length > 1
        ? words[words.length - 1]
        : entry.full.slice(-tailCap);
    const tailClean = rawTail.slice(0, tailCap);
    const prefixBudget = Math.max(1, limit - tailClean.length - 1);
    let candidate = `${entry.full.slice(0, prefixBudget).trimEnd()}…${tailClean}`;
    if (candidate.length > limit) {
      candidate = candidate.slice(0, limit);
    }
    let idx = 2;
    while (used.has(candidate)) {
      const suffix = ` (${idx})`;
      const pBudget = Math.max(1, limit - suffix.length - 1);
      candidate = `${entry.full.slice(0, pBudget).trimEnd()}…${suffix}`;
      if (candidate.length > limit) {
        candidate = `${entry.full.slice(0, Math.max(1, limit - suffix.length))}${suffix}`.slice(0, limit);
      }
      idx += 1;
    }
    used.add(candidate);
    result.set(entry.key, candidate);
  }
  return result;
}

function normalizeOdknNodePath(href) {
  const clean = String(href ?? '').split('#')[0].trim();
  if (!clean.endsWith('.md')) return null;
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(clean) || clean.startsWith('//')) {
    return null;
  }
  const stripped = clean.replace(/^(\.\.\/|\.\/)+/, '');
  return stripped.startsWith('/') ? stripped : `/${stripped}`;
}

function renderInlineMarkdown(rawText, nodeBaseUrl) {
  const parts = String(rawText ?? '').split(/(`[^`]+`)/g);
  return parts
    .map((part) => {
      if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
        return `<code>${escapeHtml(part.slice(1, -1))}</code>`;
      }
      // Extract markdown links [label](href) before escaping surrounding text
      let out = '';
      let lastIdx = 0;
      const linkRe = /\[([^\]]+)\]\(([^)\s]+)\)/g;
      let m;
      while ((m = linkRe.exec(part)) !== null) {
        out += formatEmphasis(escapeHtml(part.slice(lastIdx, m.index)));
        const labelHtml = formatEmphasis(escapeHtml(m[1]));
        const rawHref = m[2];
        const internalNode = nodeBaseUrl ? normalizeOdknNodePath(rawHref) : null;
        if (internalNode) {
          const baseClean = String(nodeBaseUrl).split('?')[0];
          const rewritten = `${baseClean}?node=${encodeURIComponent(internalNode)}`;
          const safe = safeHref(rewritten);
          out += safe
            ? `<a href="${escapeHtml(safe)}">${labelHtml}</a>`
            : labelHtml;
        } else {
          const safe = safeHref(rawHref);
          if (safe) {
            const isExternal = /^https?:\/\//i.test(safe);
            const extAttrs = isExternal
              ? ' target="_blank" rel="noopener noreferrer"'
              : '';
            out += `<a href="${escapeHtml(safe)}"${extAttrs}>${labelHtml}</a>`;
          } else {
            out += labelHtml;
          }
        }
        lastIdx = m.index + m[0].length;
      }
      out += formatEmphasis(escapeHtml(part.slice(lastIdx)));
      return out;
    })
    .join('');
}

function formatEmphasis(escapedText) {
  return escapedText
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>');
}

function splitPipeRow(line) {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  return trimmed.split('|').map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const cells = splitPipeRow(line);
  return (
    cells.length > 0 &&
    cells.every((c) => /^:?-{3,}:?$/.test(c))
  );
}

/**
 * Strictly safe Markdown-to-HTML renderer: escapes all raw HTML so no <script>,
 * <img onerror>, or raw tags can pass through; sanitizes every link via safeHref
 * and optionally rewrites internal ODKN `.md` references to `?node=...`.
 */
export function renderSafeMarkdown(md, nodeBaseUrl = '') {
  const text = String(md ?? '').replace(/\r\n?/g, '\n');
  if (!text.trim()) return '';

  const lines = text.split('\n');
  const html = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block (3+ backticks with arbitrary info string)
    const fenceOpen = line.match(/^(`{3,})(.*)$/);
    if (fenceOpen) {
      const fenceLen = fenceOpen[1].length;
      const rawLang = fenceOpen[2].trim().split(/\s+/)[0] || '';
      const lang = rawLang.replace(/[^a-zA-Z0-9_-]/g, '');
      const closeRe = new RegExp(`^\`{${fenceLen},}\\s*$`);
      const codeLines = [];
      i++;
      while (i < lines.length && !closeRe.test(lines[i])) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      const cls = lang ? ` class="language-${escapeHtml(lang)}"` : '';
      html.push(`<pre><code${cls}>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
      continue;
    }

    // Blank line
    if (!line.trim()) {
      i++;
      continue;
    }

    // Horizontal rule
    if (/^\s*(?:---|\*\*\*|___)\s*$/.test(line)) {
      html.push('<hr />');
      i++;
      continue;
    }

    // Headings (# .. ####), including empty headings like "# "
    const headingMatch = line.match(/^(#{1,4})(?:\s+(.*?))?\s*$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = (headingMatch[2] ?? '').replace(/(?:^|\s)#+\s*$/, '').trim();
      if (headingText) {
        html.push(
          `<h${level}>${renderInlineMarkdown(headingText, nodeBaseUrl)}</h${level}>`,
        );
      }
      i++;
      continue;
    }

    // Pipe table
    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      lines[i + 1].includes('|') &&
      isTableSeparator(lines[i + 1])
    ) {
      const headers = splitPipeRow(line);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        bodyRows.push(splitPipeRow(lines[i]));
        i++;
      }
      const thead = headers
        .map((h) => `<th>${renderInlineMarkdown(h, nodeBaseUrl)}</th>`)
        .join('');
      const tbody = bodyRows
        .map(
          (r) =>
            `<tr>${headers
              .map(
                (_, idx) =>
                  `<td>${renderInlineMarkdown(r[idx] ?? '', nodeBaseUrl)}</td>`,
              )
              .join('')}</tr>`,
        )
        .join('');
      html.push(
        `<div class="md-table-wrap"><table><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>`,
      );
      continue;
    }

    // Blockquote
    if (/^\s*>\s?/.test(line)) {
      const quoteLines = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ''));
        i++;
      }
      html.push(
        `<blockquote><p>${renderInlineMarkdown(quoteLines.join(' '), nodeBaseUrl)}</p></blockquote>`,
      );
      continue;
    }

    // Unordered list
    if (/^\s*[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
        i++;
      }
      html.push(
        `<ul>${items
          .map((item) => `<li>${renderInlineMarkdown(item, nodeBaseUrl)}</li>`)
          .join('')}</ul>`,
      );
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
        i++;
      }
      html.push(
        `<ol>${items
          .map((item) => `<li>${renderInlineMarkdown(item, nodeBaseUrl)}</li>`)
          .join('')}</ol>`,
      );
      continue;
    }

    // Paragraph
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^```/.test(lines[i]) &&
      !/^#{1,4}(?:\s|$)/.test(lines[i]) &&
      !/^\s*(?:---|\*\*\*|___)\s*$/.test(lines[i]) &&
      !/^\s*>\s?/.test(lines[i]) &&
      !/^\s*[-*+]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    if (paraLines.length === 0) {
      paraLines.push(lines[i].trim());
      i++;
    }
    html.push(
      `<p>${renderInlineMarkdown(paraLines.join(' '), nodeBaseUrl)}</p>`,
    );
  }

  return html.join('\n');
}

function escapeCsvCell(value) {
  if (value === null || value === undefined) return '';
  const s = String(value);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadCsv(rows, columns, filename = 'datos.csv') {
  const cols =
    Array.isArray(columns) && columns.length > 0
      ? columns
      : rows && rows.length > 0
        ? Object.keys(rows[0])
        : [];
  const lines = [cols.map(escapeCsvCell).join(',')];
  for (const row of rows || []) {
    lines.push(cols.map((c) => escapeCsvCell(row?.[c])).join(','));
  }
  const blob = new Blob([`${lines.join('\n')}\n`], {
    type: 'text/csv;charset=utf-8',
  });
  triggerBlobDownload(blob, filename);
}

export function downloadJson(data, filename = 'datos.json') {
  const blob = new Blob([`${JSON.stringify(data, null, 2)}\n`], {
    type: 'application/json;charset=utf-8',
  });
  triggerBlobDownload(blob, filename);
}

/**
 * Fallback light-dismiss for native <dialog closedby="any"> on browsers without
 * HTMLDialogElement.prototype.closedBy (requires both pointerdown and pointerup
 * outside dialog bounding rect so text-selection drags never close the modal).
 */
export function attachDialogLightDismiss(dialog) {
  if (!dialog || typeof HTMLDialogElement === 'undefined') return;
  if ('closedBy' in HTMLDialogElement.prototype) return;
  if (dialog.dataset.lightDismissBound === 'true') return;
  dialog.dataset.lightDismissBound = 'true';

  let startedOutside = false;
  const isOutside = (e) => {
    const rect = dialog.getBoundingClientRect();
    return (
      e.clientX < rect.left ||
      e.clientX > rect.right ||
      e.clientY < rect.top ||
      e.clientY > rect.bottom
    );
  };

  dialog.addEventListener('pointerdown', (e) => {
    startedOutside = e.target === dialog && isOutside(e);
  });

  dialog.addEventListener('pointerup', (e) => {
    if (startedOutside && e.target === dialog && isOutside(e)) {
      dialog.close();
    }
    startedOutside = false;
  });
}

function ringSignedArea(ring) {
  let area = 0;
  for (let i = 0; i < ring.length - 1; i++) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[i + 1];
    area += x1 * y2 - x2 * y1;
  }
  return area / 2;
}

function rewindPolygonCoords(rings) {
  return rings.map((ring, idx) => {
    const copy = ring.map((pt) => [pt[0], pt[1]]);
    const area = ringSignedArea(copy);
    // Exterior ring (idx 0): RFC-7946 CCW (area > 0) -> d3-geo spherical CW (area < 0)
    // Interior holes (idx > 0): RFC-7946 CW (area < 0) -> d3-geo spherical CCW (area > 0)
    if ((idx === 0 && area > 0) || (idx > 0 && area < 0)) {
      copy.reverse();
    }
    return copy;
  });
}

function rewindGeometry(geometry) {
  if (!geometry) return geometry;
  if (geometry.type === 'Polygon') {
    return { ...geometry, coordinates: rewindPolygonCoords(geometry.coordinates) };
  }
  if (geometry.type === 'MultiPolygon') {
    return {
      ...geometry,
      coordinates: geometry.coordinates.map(rewindPolygonCoords),
    };
  }
  return geometry;
}

/**
 * Rewind RFC-7946 CCW GeoJSON rings to CW for spherical d3-geo / Plot.geo
 * projections without mutating the input object.
 */
export function rewindForD3Geo(geojson) {
  if (!geojson || typeof geojson !== 'object') return geojson;
  if (geojson.type === 'FeatureCollection') {
    return {
      ...geojson,
      features: geojson.features.map((f) => ({
        ...f,
        geometry: rewindGeometry(f.geometry),
      })),
    };
  }
  if (geojson.type === 'Feature') {
    return {
      ...geojson,
      geometry: rewindGeometry(geojson.geometry),
    };
  }
  return rewindGeometry(geojson);
}
