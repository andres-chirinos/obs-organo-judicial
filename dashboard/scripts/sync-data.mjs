import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const repoRoot = path.resolve(__dirname, '../..');
const odknDir = path.join(repoRoot, 'odkn');
const refDir = path.join(repoRoot, 'data', 'reference');
const reconPath = path.join(repoRoot, 'data', 'processed', 'reconciliation_report.json');
const targetDir = path.resolve(__dirname, '../public/data');
const venvPython = path.join(repoRoot, '.venv', 'bin', 'python');

const CATEGORIES = [
  { folder: 'datasets', category: 'dataset' },
  { folder: 'classifications', category: 'classification' },
  { folder: 'crosswalks', category: 'crosswalk' },
];

const REFERENCE_FILES = [
  { src: path.join(refDir, 'ine_dpa', 'departamentos.csv'), dstName: 'departamentos.csv' },
  { src: path.join(refDir, 'obscd', 'dim_delitos.csv'), dstName: 'dim_delitos.csv' },
  { src: path.join(refDir, 'obscd', 'dim_demografia.csv'), dstName: 'dim_demografia.csv' },
];

const TIER2_DOC_LINK_SPEC = [
  { id: 'biblioteca_juridica', col: 'pdf_url' },
  { id: 'jurisprudencia_tsj_tcp', col: 'pdf_url' },
  { id: 'publicaciones_dlp', col: 'file_url' },
  { id: 'concurso_sentencias', col: 'pdf_url' },
];

/**
 * RFC-4180 quote-aware CSV parser returning `{ header, rows }` where each row is
 * an object keyed by header name (preserving every field verbatim as string).
 */
function parseCsvRfc4180(content) {
  const text = String(content ?? '').replace(/^\uFEFF/, '');
  const records = [];
  let row = [];
  let field = '';
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      row.push(field);
      field = '';
    } else if (ch === '\r' || ch === '\n') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(field);
      field = '';
      if (row.length > 1 || row[0] !== '') {
        records.push(row);
      }
      row = [];
    } else {
      field += ch;
    }
  }
  if (field !== '' || row.length > 0) {
    row.push(field);
    if (row.length > 1 || row[0] !== '') {
      records.push(row);
    }
  }
  if (records.length === 0) {
    return { header: [], rows: [] };
  }
  const header = records[0];
  const rows = [];
  for (let r = 1; r < records.length; r++) {
    const rec = records[r];
    const obj = {};
    for (let c = 0; c < header.length; c++) {
      obj[header[c]] = rec[c] ?? '';
    }
    rows.push(obj);
  }
  return { header, rows };
}

function countFilesRecursive(dir) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      total += countFilesRecursive(full);
    } else if (entry.isFile()) {
      total += 1;
    }
  }
  return total;
}

function deriveTemporalRange(id, header, rows) {
  if (header.includes('anio')) {
    const years = [];
    for (const row of rows) {
      const n = Number.parseInt(String(row.anio ?? '').trim(), 10);
      if (Number.isFinite(n) && n > 0) years.push(n);
    }
    if (years.length > 0) {
      const minY = Math.min(...years);
      const maxY = Math.max(...years);
      return minY === maxY ? String(minY) : `${minY}-${maxY}`;
    }
  }
  if (header.includes('valid_from')) {
    const fromYears = [];
    const toYears = [];
    let openEnded = false;
    for (const row of rows) {
      const vf = String(row.valid_from ?? '').trim();
      if (vf.length >= 4) {
        const y = Number.parseInt(vf.slice(0, 4), 10);
        if (Number.isFinite(y) && y > 0) fromYears.push(y);
      }
      const vt = String(row.valid_to ?? '').trim();
      if (!vt) {
        openEnded = true;
      } else if (vt.length >= 4) {
        const y = Number.parseInt(vt.slice(0, 4), 10);
        if (Number.isFinite(y) && y > 0) toYears.push(y);
      }
    }
    if (fromYears.length > 0) {
      const minY = Math.min(...fromYears);
      if (openEnded) return `${minY}-vigente`;
      const maxY = toYears.length > 0 ? Math.max(...toYears) : Math.max(...fromYears);
      return minY === maxY ? String(minY) : `${minY}-${maxY}`;
    }
  }
  if (id === 'directorio_atencion') return '2026 (corte)';
  return 'Vigente';
}

function parseIntStrict(v) {
  const s = String(v ?? '').trim();
  if (!s) return 0;
  const n = Number.parseInt(s, 10);
  return Number.isFinite(n) ? n : 0;
}

function isFiniteCoord(v) {
  const s = String(v ?? '').trim();
  if (!s) return false;
  const n = Number(s);
  return Number.isFinite(n);
}

function assertExists(filePath, label) {
  if (!fs.existsSync(filePath)) {
    throw new Error(`[sync-data] Falta ${label}: ${filePath}`);
  }
}

function routeHintForDataset(id, tier) {
  if (id === 'directorio_atencion') return '/territorio/';
  if (tier === 'tier2') return '/repositorios/';
  return '/indicadores/';
}

function main() {
  assertExists(odknDir, 'directorio ODKN');
  assertExists(reconPath, 'reconciliation_report.json');
  assertExists(venvPython, 'intérprete Python (.venv/bin/python)');
  for (const ref of REFERENCE_FILES) {
    assertExists(ref.src, `CSV de referencia ${ref.dstName}`);
  }

  // Clean and recreate target public/data directory deterministically.
  fs.rmSync(targetDir, { recursive: true, force: true });
  fs.mkdirSync(targetDir, { recursive: true });

  // 1. Copy reference CSVs & reconciliation_report.json
  const refOutDir = path.join(targetDir, 'reference');
  fs.mkdirSync(refOutDir, { recursive: true });
  for (const ref of REFERENCE_FILES) {
    const buf = fs.readFileSync(ref.src);
    if (buf.length === 0) {
      throw new Error(`[sync-data] CSV de referencia vacío: ${ref.src}`);
    }
    fs.writeFileSync(path.join(refOutDir, ref.dstName), buf);
  }
  fs.copyFileSync(reconPath, path.join(targetDir, 'reconciliation_report.json'));
  const reconciliationReport = JSON.parse(fs.readFileSync(reconPath, 'utf8'));

  // 2. Run Python DuckDB computation exporter & ODKN bundle compiler
  execFileSync(
    venvPython,
    ['-m', 'obs_oj.explorer', 'export-computations', '--repo-root', repoRoot, '--out-dir', targetDir],
    { cwd: repoRoot, stdio: 'inherit' },
  );
  execFileSync(
    venvPython,
    ['-m', 'obs_oj.explorer', 'compile-odkn-bundle', '--repo-root', repoRoot, '--out-dir', targetDir],
    { cwd: repoRoot, stdio: 'inherit' },
  );

  const odknBundle = JSON.parse(fs.readFileSync(path.join(targetDir, 'odkn-bundle.json'), 'utf8'));
  const computationsDoc = JSON.parse(
    fs.readFileSync(path.join(targetDir, 'computations.json'), 'utf8'),
  );
  const nodeById = new Map(odknBundle.nodes.map((n) => [n.id, n]));

  // 3. Copy all 34 ODKN CSVs byte-for-byte & collect parsed rows/stats
  const tables = [];
  const parsedDatasets = new Map();
  let totalRows = 0;
  let totalCsvBytes = 0;

  for (const { folder, category } of CATEGORIES) {
    const srcFolder = path.join(odknDir, folder, 'data');
    assertExists(srcFolder, `carpeta CSV ${folder}/data`);
    const dstFolder = path.join(targetDir, folder);
    fs.mkdirSync(dstFolder, { recursive: true });

    const files = fs
      .readdirSync(srcFolder)
      .filter((name) => name.endsWith('.csv'))
      .sort();
    if (files.length === 0) {
      throw new Error(`[sync-data] Sin archivos CSV en ${srcFolder}`);
    }

    for (const file of files) {
      const slug = file.slice(0, -4);
      const srcPath = path.join(srcFolder, file);
      const dstPath = path.join(dstFolder, file);
      const buf = fs.readFileSync(srcPath);
      if (buf.length === 0) {
        throw new Error(`[sync-data] CSV vacío: ${srcPath}`);
      }
      fs.writeFileSync(dstPath, buf);

      const text = buf.toString('utf8');
      const { header, rows } = parseCsvRfc4180(text);
      const sha256 = crypto.createHash('sha256').update(buf).digest('hex');
      const node = nodeById.get(`/${folder}/${slug}.md`);

      let tier = category;
      if (category === 'dataset') {
        const tags = Array.isArray(node?.tags) ? node.tags : [];
        if (tags.includes('tier2')) tier = 'tier2';
        else if (tags.includes('tier1')) tier = 'tier1';
        else tier = 'tier1';
        parsedDatasets.set(slug, { header, rows });
      }

      const entry = {
        id: slug,
        category,
        tier,
        title: node?.title ?? slug,
        path: `${folder}/${file}`,
        odkn_path: `${folder}/${slug}.md`,
        rows: rows.length,
        columns: header.length,
        bytes: buf.length,
        sha256,
        has_odcs: Boolean(odknBundle.odcs && Object.prototype.hasOwnProperty.call(odknBundle.odcs, slug)),
        temporal_range: deriveTemporalRange(slug, header, rows),
      };
      tables.push(entry);
      totalRows += rows.length;
      totalCsvBytes += buf.length;
    }
  }

  const generatedAt =
    computationsDoc.generated_at ||
    reconciliationReport.generated_at ||
    new Date().toISOString();

  const sourceOdknFiles = countFilesRecursive(odknDir);
  const manifest = {
    generated_at: generatedAt,
    source_odkn_files: sourceOdknFiles,
    total_tables: tables.length,
    total_rows: totalRows,
    total_csv_bytes: totalCsvBytes,
    tables,
  };
  fs.writeFileSync(
    path.join(targetDir, 'manifest.json'),
    `${JSON.stringify(manifest, null, 2)}\n`,
    'utf8',
  );

  // 4. Dynamically compute summary.json from live CSVs + reconciliation_report + manifest + odkn-bundle
  const getRows = (id) => {
    const parsed = parsedDatasets.get(id);
    if (!parsed) throw new Error(`[sync-data] Dataset requerido ausente: ${id}`);
    return parsed.rows;
  };

  const ley348TotalCases = getRows('delitos_ley348')
    .filter((r) => r.nivel_territorial === 'departamento')
    .reduce((acc, r) => acc + parseIntStrict(r.cantidad), 0);

  const feminicidiosTotal = getRows('feminicidios_series')
    .filter((r) => r.dimension === 'total_nacional')
    .reduce((acc, r) => acc + parseIntStrict(r.cantidad), 0);

  const femStRows = getRows('feminicidios_microdatos_st');
  const feminicidiosStTotal = femStRows.reduce((acc, r) => acc + parseIntStrict(r.cantidad), 0);
  const feminicidiosStQuarantinedRows = femStRows.filter(
    (r) => String(r.es_registro_cuarentena).trim().toLowerCase() === 'true',
  ).length;

  const infanticidiosTotal = getRows('infanticidios')
    .filter((r) => r.dimension === 'total_nacional')
    .reduce((acc, r) => acc + parseIntStrict(r.cantidad), 0);

  const huerfanosTotal = getRows('huerfanos_feminicidio')
    .filter((r) => r.dimension === 'total_anual')
    .reduce((acc, r) => acc + parseIntStrict(r.cantidad), 0);

  const trata2026Total = getRows('trata_y_trafico').reduce(
    (acc, r) => acc + parseIntStrict(r.cantidad),
    0,
  );

  let tier2DocumentsTotal = 0;
  let tier2PdfLinksTotal = 0;
  for (const spec of TIER2_DOC_LINK_SPEC) {
    const rows = getRows(spec.id);
    tier2DocumentsTotal += rows.length;
    for (const r of rows) {
      if (/^https?:\/\//i.test(String(r[spec.col] ?? '').trim())) {
        tier2PdfLinksTotal += 1;
      }
    }
  }

  const directorioRows = getRows('directorio_atencion');
  const directorioTotal = directorioRows.length;
  const directorioGeolocated = directorioRows.filter(
    (r) => isFiniteCoord(r.lat) && isFiniteCoord(r.lon),
  ).length;

  const odknDatasets = tables.filter((t) => t.category === 'dataset').length;
  const odknClassifications = tables.filter((t) => t.category === 'classification').length;
  const odknCrosswalks = tables.filter((t) => t.category === 'crosswalk').length;
  const odknComputations = odknBundle.nodes.filter((n) => n.folder === 'computations').length;
  const odknRules = odknBundle.nodes.filter((n) => n.folder === 'rules').length;

  const excludedInfo = reconciliationReport.excluded_pages_and_spam_sanitization || {};

  const datasetsCatalog = tables
    .filter((t) => t.category === 'dataset')
    .sort((a, b) => {
      if (a.tier !== b.tier) return a.tier === 'tier1' ? -1 : 1;
      return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
    })
    .map((t) => {
      const node = nodeById.get(`/${t.odkn_path}`);
      return {
        id: t.id,
        tier: t.tier,
        title: t.title,
        description: node?.description ?? '',
        rows: t.rows,
        columns: t.columns,
        bytes: t.bytes,
        temporal_range: t.temporal_range,
        has_odcs: t.has_odcs,
        path: t.path,
        odkn_path: t.odkn_path,
        route_hint: routeHintForDataset(t.id, t.tier),
      };
    });

  const summary = {
    generated_at: generatedAt,
    kpis: {
      ley348_total_cases: ley348TotalCases,
      feminicidios_total: feminicidiosTotal,
      feminicidios_st_total: feminicidiosStTotal,
      feminicidios_st_quarantined_rows: feminicidiosStQuarantinedRows,
      infanticidios_total: infanticidiosTotal,
      huerfanos_total: huerfanosTotal,
      trata_2026_total: trata2026Total,
      tier2_documents_total: tier2DocumentsTotal,
      tier2_pdf_links_total: tier2PdfLinksTotal,
      directorio_total: directorioTotal,
      directorio_geolocated: directorioGeolocated,
      odkn_datasets: odknDatasets,
      odkn_classifications: odknClassifications,
      odkn_crosswalks: odknCrosswalks,
      odkn_total_tables: tables.length,
      odkn_total_rows: totalRows,
      odkn_concepts_nodes: odknBundle.nodes.length,
      odkn_graph_edges: odknBundle.edges.length,
      odkn_computations: odknComputations,
      odkn_rules: odknRules,
    },
    reconciliation_highlights: {
      decimal_repairs: (reconciliationReport.decimal_thousands_and_truncation_repairs || []).length,
      bolivia_sum_discrepancies: (reconciliationReport.bolivia_sum_discrepancies || []).length,
      eje_dot_thousands_repairs: (reconciliationReport.eje_dot_thousands_repairs || []).length,
      workbook_anomalies: (reconciliationReport.workbook_anomalies || []).length,
      st_v1_quarantined_rows: feminicidiosStQuarantinedRows,
      excluded_news_posts: Number(excludedInfo.excluded_news_posts_count || 0),
      excluded_spam_posts: Number(excludedInfo.excluded_spam_blog_posts_count || 0),
    },
    datasets_catalog: datasetsCatalog,
  };

  fs.writeFileSync(
    path.join(targetDir, 'summary.json'),
    `${JSON.stringify(summary, null, 2)}\n`,
    'utf8',
  );

  console.log(
    `[sync-data] Sincronizadas ${tables.length} tablas ODKN (${totalRows} filas, ${totalCsvBytes} B), ` +
      `${odknBundle.nodes.length} nodos / ${odknBundle.edges.length} aristas, ` +
      `${computationsDoc.computations.length} cómputos DuckDB hacia public/data/.`,
  );
}

main();
