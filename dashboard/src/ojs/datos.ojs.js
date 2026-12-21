import * as Plot from '@observablehq/plot';
import {
  GOOGLE_CATEGORICAL,
  PALETTE,
  PLOT_STYLE,
  attachDialogLightDismiss,
  buildUniqueShortLabels,
  dataUrl,
  downloadCsv,
  downloadJson,
  fetchCsvRaw,
  fetchJson,
  fmtDec,
  fmtInt,
  getBaseUrl,
  makeLinkCell,
  safeHref,
  splitSafeUrls,
  toNum,
} from './runtime.js';

const DEFAULT_TABLE_ID = 'delitos_ley348';

const CATEGORY_META = {
  all: { label: 'Todas' },
  dataset: { label: 'Datasets' },
  classification: { label: 'Clasificaciones' },
  crosswalk: { label: 'Crosswalks' },
};

const TIER_LABELS = {
  tier1: 'Dataset Tier 1',
  tier2: 'Dataset Tier 2',
  classification: 'Clasificación',
  crosswalk: 'Crosswalk XKOS',
};

const CODE_COLUMNS = new Set([
  'codigo_ine_departamento',
  'codigo_ine_municipio',
  'codigo_ine',
  'code',
  'parent_code',
  'source_code',
  'target_code',
  'delito_cod',
  'institucion_code',
  'oficina_id',
  'id_biblioteca',
  'wp_post_id',
]);

const URL_COLUMNS = new Set([
  'pdf_url',
  'file_url',
  'document_url',
  'thumbnail_url',
  'google_maps_url',
  'whatsapp_url',
]);

const MULTI_URL_COLUMNS = new Set(['pdf_urls_all']);

const METRIC_PRIORITY = [
  'cantidad',
  'actuaciones_realizadas',
  'servidores_resp_disciplinaria',
  'servidores_resp_penal',
];

const HIDDEN_TECHNICAL_COLS = new Set([
  'fue_reparado',
  'esquema_taxonomico',
  'fuente_origen',
  'es_registro_cuarentena',
  'motivo_cuarentena',
  'periodo_corte',
  'codigo_ine_departamento',
  'codigo_ine_municipio',
  'delito_cod',
  'institucion_code',
  'cargo_judicial_cod',
  'cargo_tcp_cod',
  'sexo_cod',
  'materia_code',
  'sistema_ddhh_code',
  'oficina_id',
  'id_biblioteca',
  'id_sentencia',
  'wp_post_id',
  'thumbnail_url',
  'lat',
  'lon',
]);

const FRIENDLY_COL_LABELS = {
  anio: 'Año',
  nivel_territorial: 'Ámbito',
  territorio_raw: 'Territorio',
  departamento: 'Departamento',
  departamento_raw: 'Departamento',
  municipio_raw: 'Municipio',
  delito_raw: 'Delito',
  categoria_canonica: 'Categoría',
  categoria_raw: 'Categoría',
  categoria: 'Categoría',
  dimension: 'Dimensión',
  cantidad: 'Casos',
  fuente_institucional: 'Institución',
  institucion: 'Institución',
  tipo_registro: 'Tipo',
  nombre_oficina: 'Oficina',
  direccion: 'Dirección',
  telefono: 'Teléfono',
  google_maps_url: 'Mapa',
  whatsapp_url: 'WhatsApp',
  titulo: 'Título',
  biblioteca: 'Colección',
  materia: 'Materia',
  tribunal: 'Tribunal',
  pdf_url: 'Documento',
  file_url: 'Archivo',
  document_url: 'Enlace',
  actuaciones_realizadas: 'Actuaciones',
  servidores_resp_disciplinaria: 'Resp. disciplinaria',
  servidores_resp_penal: 'Resp. penal',
  tipo_actuacion: 'Tipo de actuación',
  sexo_raw: 'Sexo',
  cargo_tcp_raw: 'Cargo',
  cargo_judicial_raw: 'Cargo',
};

function friendlyColLabel(col) {
  if (FRIENDLY_COL_LABELS[col]) return FRIENDLY_COL_LABELS[col];
  return String(col || '')
    .replace(/_raw$/i, '')
    .replace(/_/g, ' ')
    .replace(/^\w/, (c) => c.toUpperCase());
}

const FACET_PRIORITY = [
  'nivel_territorial',
  'dimension',
  'fuente_institucional',
  'departamento',
  'territorio_raw',
  'anio',
  'institucion',
  'tipo_registro',
  'biblioteca',
  'materia',
  'categoria',
  'tribunal',
  'sexo_raw',
];

const ESSENTIAL_COL_PRIORITY = [
  'anio',
  'nivel_territorial',
  'dimension',
  'departamento',
  'territorio_raw',
  'municipio_raw',
  'delito_raw',
  'categoria_canonica',
  'categoria',
  'cantidad',
  'actuaciones_realizadas',
  'titulo',
  'nombre_oficina',
  'biblioteca',
  'materia',
  'institucion',
  'tribunal',
  'tipo_registro',
  'direccion',
  'telefono',
  'pdf_url',
  'file_url',
  'google_maps_url',
];

const CARDINALITY_COLORS = {
  '1:1': '#4A7C59',
  'N:1': '#1D4E6E',
  '1:0': '#C27D2C',
};

function isCodeColumn(col) {
  if (CODE_COLUMNS.has(col)) return true;
  return /^(codigo_ine|codigo_|.*_code$|.*_cod$|.*_id$|^id_|^nro_)/i.test(col);
}

function isUrlColumn(col) {
  return URL_COLUMNS.has(col) || MULTI_URL_COLUMNS.has(col);
}

function normalizeSearch(value) {
  return String(value ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
}

function formatBytes(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n < 0) return '—';
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} MiB`;
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KiB`;
  return `${fmtInt(n)} B`;
}

function detectNumericSortableColumns(columns, rows) {
  const numericCols = new Set();
  const sample = rows.slice(0, 250);
  for (const col of columns) {
    if (isCodeColumn(col) || isUrlColumn(col)) continue;
    let nonEmpty = 0;
    let validNum = 0;
    for (const row of sample) {
      const val = String(row?.[col] ?? '').trim();
      if (!val) continue;
      nonEmpty++;
      if (toNum(val) !== null) validNum++;
    }
    if (nonEmpty > 0 && validNum / nonEmpty >= 0.85) {
      numericCols.add(col);
    }
  }
  return numericCols;
}

function chooseDefaultVisibleColumns(columns) {
  const clean = columns.filter((col) => !HIDDEN_TECHNICAL_COLS.has(col));
  if (clean.length === 0) return new Set(columns);
  if (clean.length <= 10) return new Set(clean);
  const selected = new Set();
  for (const preferred of ESSENTIAL_COL_PRIORITY) {
    if (clean.includes(preferred) && selected.size < 9) {
      selected.add(preferred);
    }
  }
  for (const col of clean) {
    if (selected.size >= 9) break;
    selected.add(col);
  }
  return selected;
}

function chooseFacetColumns(columns, rows) {
  const candidates = [];
  for (const col of columns) {
    if (HIDDEN_TECHNICAL_COLS.has(col) || isUrlColumn(col) || METRIC_PRIORITY.includes(col)) continue;
    if (/^(notas?|notes|resumen|descripcion|details|sintesis|problema_juridico|razonamiento|decision|direccion|horario|telefono|latitud|longitud)$/i.test(col)) {
      continue;
    }
    const distinct = new Set();
    let maxLen = 0;
    for (const r of rows) {
      const v = String(r?.[col] ?? '').trim();
      if (!v) continue;
      distinct.add(v);
      if (v.length > maxLen) maxLen = v.length;
      if (distinct.size > 40) break;
    }
    if (distinct.size >= 2 && distinct.size <= 40 && maxLen <= 90) {
      const pIdx = FACET_PRIORITY.indexOf(col);
      candidates.push({
        col,
        priority: pIdx >= 0 ? pIdx : 100 + distinct.size,
        values: Array.from(distinct).sort((a, b) => {
          if (col === 'anio') {
            const na = toNum(a);
            const nb = toNum(b);
            if (na !== null && nb !== null) return nb - na;
          }
          if (isCodeColumn(col)) return a < b ? -1 : a > b ? 1 : 0;
          return a.localeCompare(b, 'es');
        }),
      });
    }
  }
  candidates.sort((a, b) => a.priority - b.priority);
  const maxFacets = candidates.length >= 5 && candidates[4].priority < 100 ? 5 : 4;
  return candidates.slice(0, maxFacets);
}

function estimateTextPx(str) {
  let px = 0;
  for (const ch of String(str ?? '')) {
    if (/[MW@#%]/.test(ch)) px += 10.4;
    else if (/[A-ZÁÉÍÓÚÑÜ_]/.test(ch)) px += 9.2;
    else if (/[0-9mw]/.test(ch)) px += 7.8;
    else if (/[iljtfr.,;:'"|!\s]/.test(ch)) px += 4.6;
    else if (ch === '…') px += 8.5;
    else px += 6.9;
  }
  return px;
}

function computeHorizontalBarLayout(rawLabels, width) {
  const isNarrow = width < 480;
  const baseMaxChars = isNarrow ? 16 : 28;
  const leftMargin = isNarrow
    ? Math.min(152, Math.max(124, Math.round(width * 0.45)))
    : 230;
  const availPx = Math.max(80, leftMargin - 18);

  let maxLabelChars = baseMaxChars;
  for (const raw of rawLabels) {
    const s = String(raw ?? '').trim();
    if (!s) continue;
    while (maxLabelChars > 10) {
      const sample = s.length > maxLabelChars ? `${s.slice(0, maxLabelChars - 1)}…` : s;
      if (estimateTextPx(sample) <= availPx) break;
      maxLabelChars -= 1;
    }
  }
  return { leftMargin, maxLabelChars, availPx };
}

function buildAdaptiveHorizontalBarData(topEntries, width, valueKey) {
  const rawLabels = topEntries.map(([label]) => label);
  const { leftMargin, maxLabelChars: initialMax, availPx } =
    computeHorizontalBarLayout(rawLabels, width);

  let maxChars = initialMax;
  let labelMap = buildUniqueShortLabels(
    topEntries,
    maxChars,
    ([label]) => label,
    ([label]) => label,
  );
  while (maxChars > 10) {
    const overflows = Array.from(labelMap.values()).some(
      (shortLbl) => estimateTextPx(shortLbl) > availPx,
    );
    if (!overflows) break;
    maxChars -= 1;
    labelMap = buildUniqueShortLabels(
      topEntries,
      maxChars,
      ([label]) => label,
      ([label]) => label,
    );
  }

  const data = topEntries.map(([fullLabel, val]) => ({
    label: labelMap.get(fullLabel) || fullLabel,
    fullLabel,
    [valueKey]: val,
  }));
  return { leftMargin, data };
}

function renderCellContent(col, rawVal, base) {
  const val = String(rawVal ?? '');
  if (!val.trim()) {
    const empty = document.createElement('span');
    empty.className = 'datos-empty-cell';
    empty.textContent = '—';
    return empty;
  }

  if (col === 'es_registro_cuarentena') {
    if (val === 'true') {
      const b = document.createElement('span');
      b.className = 'badge badge-quarantine';
      b.textContent = 'cuarentena';
      return b;
    }
    return document.createTextNode(val);
  }

  if (col === 'fue_reparado') {
    if (val === 'true') {
      const b = document.createElement('span');
      b.className = 'badge badge-repaired';
      b.textContent = 'reparado';
      return b;
    }
    return document.createTextNode(val);
  }

  if (col === 'cardinality' && (val === '1:1' || val === 'N:1' || val === '1:0')) {
    const b = document.createElement('span');
    b.className =
      val === '1:1'
        ? 'badge badge-1-1'
        : val === 'N:1'
          ? 'badge badge-n-1'
          : 'badge badge-1-0';
    b.textContent = val;
    return b;
  }

  if (col === 'rule_ref' && val.startsWith('/rules/') && val.endsWith('.md')) {
    const a = document.createElement('a');
    a.href = `${base}conocimiento/?node=${encodeURIComponent(val)}`;
    a.textContent = val.replace('/rules/', '').replace(/\.md$/, '');
    a.title = val;
    return a;
  }

  if (URL_COLUMNS.has(col)) {
    const baseLabel =
      col === 'google_maps_url'
        ? 'Mapa'
        : col === 'whatsapp_url'
          ? 'WhatsApp'
          : col === 'pdf_url' || col === 'file_url'
            ? 'Documento'
            : 'Abrir';
    const safeUrls = splitSafeUrls(val);
    if (safeUrls.length === 0) return document.createTextNode('—');
    if (safeUrls.length === 1) {
      return makeLinkCell(safeUrls[0], `${baseLabel} ↗`);
    }
    const span = document.createElement('span');
    span.className = 'datos-multi-links';
    safeUrls.forEach((href, idx) => {
      if (idx > 0) span.appendChild(document.createTextNode(' · '));
      span.appendChild(makeLinkCell(href, `${baseLabel} ${idx + 1} ↗`));
    });
    return span;
  }

  if (MULTI_URL_COLUMNS.has(col)) {
    const safeUrls = splitSafeUrls(val);
    if (safeUrls.length === 0) return document.createTextNode('—');
    const span = document.createElement('span');
    span.className = 'datos-multi-links';
    if (safeUrls.length === 1) {
      span.appendChild(makeLinkCell(safeUrls[0], 'Enlace ↗'));
    } else {
      safeUrls.forEach((href, idx) => {
        if (idx > 0) span.appendChild(document.createTextNode(' · '));
        span.appendChild(makeLinkCell(href, `Enlace ${idx + 1} ↗`));
      });
    }
    return span;
  }

  if (isCodeColumn(col)) {
    const code = document.createElement('code');
    code.className = 'datos-code-cell';
    code.textContent = val;
    return code;
  }

  if (val.length > 120) {
    const span = document.createElement('span');
    span.textContent = `${val.slice(0, 117)}…`;
    span.title = val;
    return span;
  }

  return document.createTextNode(val);
}

function renderDetailValue(col, rawVal, base) {
  const val = String(rawVal ?? '');
  if (!val.trim()) return document.createTextNode('—');

  if (URL_COLUMNS.has(col) || MULTI_URL_COLUMNS.has(col)) {
    const safeUrls = splitSafeUrls(val);
    if (safeUrls.length === 0) return document.createTextNode('—');
    if (safeUrls.length === 1) {
      return makeLinkCell(safeUrls[0], safeUrls[0]);
    }
    const wrap = document.createElement('div');
    wrap.className = 'datos-detail-links';
    for (const safe of safeUrls) {
      wrap.appendChild(makeLinkCell(safe, safe));
    }
    return wrap;
  }

  if (col === 'rule_ref' && val.startsWith('/rules/') && val.endsWith('.md')) {
    const a = document.createElement('a');
    a.href = `${base}conocimiento/?node=${encodeURIComponent(val)}`;
    a.textContent = val;
    return a;
  }

  if (isCodeColumn(col)) {
    const code = document.createElement('code');
    code.textContent = val;
    return code;
  }

  return document.createTextNode(val);
}

export async function mountDatosExplorer() {
  const root = document.getElementById('datos-app');
  if (!root || root.dataset.mounted === 'true') return;
  root.dataset.mounted = 'true';

  const base = getBaseUrl();
  const categoryTabsEl = document.getElementById('datos-category-tabs');
  const tableSelectEl = document.getElementById('datos-table-select');
  const searchInputEl = document.getElementById('datos-search-input');
  const facetsEl = document.getElementById('datos-facets');
  const noticeEl = document.getElementById('datos-notice');
  const statusEl = document.getElementById('datos-status');
  const colCountEl = document.getElementById('datos-col-count');
  const colListEl = document.getElementById('datos-col-list');
  const colsAllBtn = document.getElementById('datos-cols-all');
  const colsEssentialBtn = document.getElementById('datos-cols-essential');
  const tableContainerEl = document.getElementById('datos-table-container');
  const paginationEl = document.getElementById('datos-pagination');
  const chartContainerEl = document.getElementById('datos-chart-container');
  const chartDescEl = document.getElementById('datos-chart-desc');
  const chartBadgeEl = document.getElementById('datos-chart-badge');
  const schemaPanelEl = document.getElementById('datos-schema-panel');
  const exportCsvBtn = document.getElementById('datos-export-csv');
  const exportJsonBtn = document.getElementById('datos-export-json');
  const downloadFullLink = document.getElementById('datos-download-full');
  const detailDialog = document.getElementById('row-detail-dialog');
  const detailTitleEl = document.getElementById('row-detail-title');
  const detailDlEl = document.getElementById('row-detail-dl');

  // Wire row detail dialog light-dismiss and single-Escape close
  if (detailDialog instanceof HTMLDialogElement) {
    attachDialogLightDismiss(detailDialog);
    detailDialog.querySelectorAll('[data-dialog-close]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (detailDialog.open) detailDialog.close();
      });
    });
    detailDialog.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !event.isComposing && detailDialog.open) {
        event.preventDefault();
        detailDialog.close();
      }
    });
  }

  let manifest = null;
  const bundle = {};
  try {
    manifest = await fetchJson('manifest.json');
  } catch (err) {
    if (statusEl) {
      statusEl.textContent =
        err instanceof Error
          ? err.message
          : 'Error al cargar los datos.';
    }
    return;
  }

  const FRIENDLY_DATASETS = {
    delitos_ley348: { title: 'Violencia de género (Ley 348)', group: 'estadisticas' },
    feminicidios_series: { title: 'Feminicidios', group: 'estadisticas' },
    huerfanos_feminicidio: { title: 'Huérfanos por feminicidio', group: 'estadisticas' },
    feminicidios_microdatos_st: { title: 'Detalle de feminicidios', group: 'estadisticas' },
    infanticidios: { title: 'Infanticidios', group: 'estadisticas' },
    acoso_politico: { title: 'Acoso político', group: 'estadisticas' },
    trata_y_trafico: { title: 'Trata y tráfico', group: 'estadisticas' },
    auditorias_juridicas: { title: 'Auditorías judiciales', group: 'estadisticas' },
    capacitaciones_eje: { title: 'Capacitaciones', group: 'estadisticas' },
    personal_tcp: { title: 'Personal del Tribunal Constitucional', group: 'estadisticas' },
    biblioteca_juridica: { title: 'Biblioteca jurídica', group: 'documentos' },
    jurisprudencia_tsj_tcp: { title: 'Jurisprudencia', group: 'documentos' },
    publicaciones_dlp: { title: 'Publicaciones', group: 'documentos' },
    concurso_sentencias: { title: 'Sentencias premiadas', group: 'documentos' },
    directorio_atencion: { title: 'Oficinas de atención', group: 'directorio' },
  };

  const tables = (Array.isArray(manifest?.tables) ? manifest.tables : [])
    .filter((t) => t.category === 'dataset')
    .map((t) => ({
      ...t,
      title: FRIENDLY_DATASETS[t.id]?.title || t.title,
      group: FRIENDLY_DATASETS[t.id]?.group || 'estadisticas',
    }));
  const tableById = new Map(tables.map((t) => [t.id, t]));
  const csvCache = new Map();

  const state = {
    category: 'all',
    tableId: tableById.has(DEFAULT_TABLE_ID)
      ? DEFAULT_TABLE_ID
      : tables[0]?.id || '',
    search: '',
    facets: {},
    facetDefs: [],
    columns: [],
    visibleColumns: new Set(),
    numericCols: new Set(),
    rawRows: [],
    filteredRows: [],
    sortedRows: [],
    sortCol: null,
    sortDir: 'none',
    page: 1,
    pageSize: 25,
    loadToken: 0,
  };

  function syncUrl() {
    const url = new URL(window.location.href);
    if (state.tableId) {
      url.searchParams.set('table', state.tableId);
    } else {
      url.searchParams.delete('table');
    }
    const q = state.search.trim();
    if (q) {
      url.searchParams.set('q', q);
    } else {
      url.searchParams.delete('q');
    }
    const nextRelative = `${url.pathname}${url.search}${url.hash}`;
    window.history.replaceState(null, '', nextRelative);
  }

  function showNotice(message) {
    if (!noticeEl) return;
    if (!message) {
      noticeEl.textContent = '';
      noticeEl.hidden = true;
      return;
    }
    noticeEl.textContent = message;
    noticeEl.hidden = false;
  }

  function renderCategoryTabs() {
    if (!categoryTabsEl) return;
    categoryTabsEl.querySelectorAll('.tab-btn').forEach((btn) => {
      const cat = btn.dataset.category || 'all';
      const active = cat === state.category;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  }

  function renderTableSelect() {
    if (!(tableSelectEl instanceof HTMLSelectElement)) return;
    tableSelectEl.replaceChildren();

    const makeOption = (t) => {
      const opt = document.createElement('option');
      opt.value = t.id;
      opt.textContent = `${t.title} (${fmtInt(t.rows)})`;
      return opt;
    };

    if (state.category === 'all') {
      const groups = [
        { key: 'estadisticas', label: 'Estadísticas' },
        { key: 'documentos', label: 'Documentos' },
        { key: 'directorio', label: 'Directorio' },
      ];
      for (const g of groups) {
        const subset = tables.filter((t) => t.group === g.key);
        if (subset.length === 0) continue;
        const og = document.createElement('optgroup');
        og.label = g.label;
        for (const t of subset) {
          og.appendChild(makeOption(t));
        }
        tableSelectEl.appendChild(og);
      }
    } else {
      const subset = tables.filter((t) => t.group === state.category);
      for (const t of subset) {
        tableSelectEl.appendChild(makeOption(t));
      }
    }

    if (
      state.tableId &&
      Array.from(tableSelectEl.options).some((o) => o.value === state.tableId)
    ) {
      tableSelectEl.value = state.tableId;
    }
  }

  function openRowDetail(row, rowIdx) {
    if (!(detailDialog instanceof HTMLDialogElement) || !detailDlEl) return;
    const table = tableById.get(state.tableId);
    if (detailTitleEl) {
      detailTitleEl.textContent = `${table?.title || 'Registro'} · #${fmtInt(rowIdx + 1)}`;
    }
    detailDlEl.replaceChildren();
    const frag = document.createDocumentFragment();
    for (const col of state.columns) {
      const dt = document.createElement('dt');
      dt.textContent = col;
      const dd = document.createElement('dd');
      dd.appendChild(renderDetailValue(col, row?.[col], base));
      frag.appendChild(dt);
      frag.appendChild(dd);
    }
    detailDlEl.appendChild(frag);
    if (!detailDialog.open) {
      detailDialog.showModal();
    }
  }

  function renderFacets() {
    if (!facetsEl) return;
    facetsEl.replaceChildren();
    if (state.facetDefs.length === 0) {
      facetsEl.hidden = true;
      return;
    }
    facetsEl.hidden = false;

    const frag = document.createDocumentFragment();
    for (const fdef of state.facetDefs) {
      const slot = document.createElement('div');
      slot.className = 'ojs-control-slot';

      const label = document.createElement('label');
      const selectId = `datos-facet-${fdef.col}`;
      label.setAttribute('for', selectId);
      label.textContent = friendlyColLabel(fdef.col);

      const select = document.createElement('select');
      select.id = selectId;
      select.dataset.facetCol = fdef.col;

      const allOpt = document.createElement('option');
      allOpt.value = '';
      allOpt.textContent = `Todos (${fdef.values.length})`;
      select.appendChild(allOpt);

      for (const v of fdef.values) {
        const opt = document.createElement('option');
        opt.value = v;
        opt.textContent = v;
        select.appendChild(opt);
      }
      select.value = state.facets[fdef.col] || '';

      select.addEventListener('change', () => {
        if (select.value) {
          state.facets[fdef.col] = select.value;
        } else {
          delete state.facets[fdef.col];
        }
        state.page = 1;
        applyFiltersAndRender();
      });

      slot.appendChild(label);
      slot.appendChild(select);
      frag.appendChild(slot);
    }

    const resetSlot = document.createElement('div');
    resetSlot.className = 'datos-reset-slot';
    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.className = 'btn-action';
    resetBtn.id = 'datos-reset-filters';
    resetBtn.textContent = 'Limpiar';
    resetBtn.addEventListener('click', () => {
      state.search = '';
      state.facets = {};
      state.sortCol = null;
      state.sortDir = 'none';
      state.page = 1;
      if (searchInputEl instanceof HTMLInputElement) {
        searchInputEl.value = '';
      }
      renderFacets();
      syncUrl();
      applyFiltersAndRender();
    });
    resetSlot.appendChild(resetBtn);
    frag.appendChild(resetSlot);

    facetsEl.appendChild(frag);
  }

  function renderColumnToggles() {
    if (!colListEl) return;
    colListEl.replaceChildren();
    if (colCountEl) {
      colCountEl.textContent = `${state.visibleColumns.size} de ${state.columns.length}`;
    }
    const frag = document.createDocumentFragment();
    for (const col of state.columns) {
      const lbl = document.createElement('label');
      lbl.className = 'datos-col-chip';

      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = state.visibleColumns.has(col);
      cb.addEventListener('change', () => {
        if (cb.checked) {
          state.visibleColumns.add(col);
        } else if (state.visibleColumns.size > 1) {
          state.visibleColumns.delete(col);
        } else {
          cb.checked = true;
          return;
        }
        if (colCountEl) {
          colCountEl.textContent = `${state.visibleColumns.size} de ${state.columns.length}`;
        }
        renderDataTable();
      });

      const span = document.createElement('span');
      span.textContent = friendlyColLabel(col);
      lbl.appendChild(cb);
      lbl.appendChild(span);
      frag.appendChild(lbl);
    }
    colListEl.appendChild(frag);
  }

  function getActiveColumns() {
    const active = state.columns.filter((c) => state.visibleColumns.has(c));
    return active.length > 0 ? active : state.columns;
  }

  function updateStatusBar() {
    if (!statusEl) return;
    const table = tableById.get(state.tableId);
    if (!table) return;

    statusEl.replaceChildren();
    const parts = [
      `Mostrando ${fmtInt(state.sortedRows.length)} de ${fmtInt(state.rawRows.length)} registros`,
      `${state.columns.length} columnas`,
      table.temporal_range ? `Periodo: ${table.temporal_range}` : '',
    ].filter(Boolean);
    statusEl.appendChild(document.createTextNode(parts.join(' · ')));
  }

  function computeFilteredAndSorted() {
    const qRaw = state.search.trim();
    const qNorm = normalizeSearch(qRaw);
    const activeFacets = Object.entries(state.facets).filter(([, v]) => v);

    const filtered = state.rawRows.filter((row) => {
      for (const [col, expected] of activeFacets) {
        if (String(row?.[col] ?? '').trim() !== expected) return false;
      }
      if (!qNorm) return true;
      for (const col of state.columns) {
        const cell = String(row?.[col] ?? '');
        if (!cell) continue;
        if (
          cell.toLowerCase().includes(qRaw.toLowerCase()) ||
          normalizeSearch(cell).includes(qNorm)
        ) {
          return true;
        }
      }
      return false;
    });

    state.filteredRows = filtered;

    if (!state.sortCol || state.sortDir === 'none') {
      state.sortedRows = filtered;
      return;
    }

    const col = state.sortCol;
    const mult = state.sortDir === 'ascending' ? 1 : -1;
    const numeric = state.numericCols.has(col) && !isCodeColumn(col);

    state.sortedRows = [...filtered].sort((a, b) => {
      const va = String(a?.[col] ?? '').trim();
      const vb = String(b?.[col] ?? '').trim();
      if (!va && !vb) return 0;
      if (!va) return 1;
      if (!vb) return -1;
      if (numeric) {
        const na = toNum(va);
        const nb = toNum(vb);
        if (na !== null && nb !== null) return (na - nb) * mult;
      }
      if (isCodeColumn(col)) {
        return (va < vb ? -1 : va > vb ? 1 : 0) * mult;
      }
      return va.localeCompare(vb, 'es', { numeric: false }) * mult;
    });
  }

  function renderDataTable() {
    if (!tableContainerEl || !paginationEl) return;
    tableContainerEl.replaceChildren();
    paginationEl.replaceChildren();

    const activeCols = getActiveColumns();
    const total = state.sortedRows.length;
    const totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;

    const startIdx = (state.page - 1) * state.pageSize;
    const pageRows = state.sortedRows.slice(startIdx, startIdx + state.pageSize);

    const wrap = document.createElement('div');
    wrap.className = 'ojs-table-wrap';
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    wrap.setAttribute('aria-label', 'Tabla de registros');

    const tableEl = document.createElement('table');
    tableEl.className = 'inst-table';

    const thead = document.createElement('thead');
    const headTr = document.createElement('tr');
    for (const col of activeCols) {
      const th = document.createElement('th');
      th.scope = 'col';
      const sortState = state.sortCol === col ? state.sortDir : 'none';
      th.setAttribute('aria-sort', sortState);
      if (state.numericCols.has(col) && !isCodeColumn(col)) {
        th.classList.add('num');
      }

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'sort-btn';
      btn.dataset.col = col;
      btn.textContent = friendlyColLabel(col);
      btn.addEventListener('click', () => {
        if (state.sortCol !== col) {
          state.sortCol = col;
          state.sortDir = 'ascending';
        } else if (state.sortDir === 'ascending') {
          state.sortDir = 'descending';
        } else if (state.sortDir === 'descending') {
          state.sortCol = null;
          state.sortDir = 'none';
        } else {
          state.sortDir = 'ascending';
        }
        state.page = 1;
        applyFiltersAndRender({ skipChart: true });
      });

      th.appendChild(btn);
      headTr.appendChild(th);
    }

    const actionTh = document.createElement('th');
    actionTh.scope = 'col';
    actionTh.textContent = 'Detalle';
    headTr.appendChild(actionTh);
    thead.appendChild(headTr);
    tableEl.appendChild(thead);

    const tbody = document.createElement('tbody');
    if (pageRows.length === 0) {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = activeCols.length + 1;
      td.className = 'datos-empty-row';
      td.textContent =
        'Sin registros que coincidan con la búsqueda y filtros activos.';
      tr.appendChild(td);
      tbody.appendChild(tr);
    } else {
      const frag = document.createDocumentFragment();
      pageRows.forEach((row, idx) => {
        const globalIdx = startIdx + idx;
        const tr = document.createElement('tr');
        tr.className = 'datos-clickable-row';
        tr.addEventListener('click', (event) => {
          const target = event.target;
          if (
            target instanceof Element &&
            target.closest('a, button')
          ) {
            return;
          }
          openRowDetail(row, globalIdx);
        });

        for (const col of activeCols) {
          const td = document.createElement('td');
          if (state.numericCols.has(col) && !isCodeColumn(col)) {
            td.classList.add('num');
          }
          td.appendChild(renderCellContent(col, row?.[col], base));
          tr.appendChild(td);
        }

        const actTd = document.createElement('td');
        const detailBtn = document.createElement('button');
        detailBtn.type = 'button';
        detailBtn.className = 'btn-action datos-row-btn';
        detailBtn.textContent = 'Ver';
        detailBtn.setAttribute(
          'aria-label',
          `Ver detalle completo de la fila ${globalIdx + 1}`,
        );
        detailBtn.addEventListener('click', () => openRowDetail(row, globalIdx));
        actTd.appendChild(detailBtn);
        tr.appendChild(actTd);

        frag.appendChild(tr);
      });
      tbody.appendChild(frag);
    }
    tableEl.appendChild(tbody);
    wrap.appendChild(tableEl);
    tableContainerEl.appendChild(wrap);

    // Pagination bar
    const info = document.createElement('div');
    info.className = 'ojs-status';
    info.style.margin = '0';
    const fromRow = total === 0 ? 0 : startIdx + 1;
    const toRow = Math.min(total, startIdx + pageRows.length);
    info.textContent = `Página ${fmtInt(state.page)} de ${fmtInt(totalPages)} · Registros ${fmtInt(fromRow)}–${fmtInt(toRow)} de ${fmtInt(total)}`;

    const controls = document.createElement('div');
    controls.className = 'datos-page-controls';

    const sizeLabel = document.createElement('label');
    sizeLabel.className = 'datos-page-size';
    sizeLabel.appendChild(document.createTextNode('Filas/página '));
    const sizeSelect = document.createElement('select');
    sizeSelect.setAttribute('aria-label', 'Filas por página');
    for (const sz of [25, 50, 100]) {
      const opt = document.createElement('option');
      opt.value = String(sz);
      opt.textContent = String(sz);
      sizeSelect.appendChild(opt);
    }
    sizeSelect.value = String(state.pageSize);
    sizeSelect.addEventListener('change', () => {
      state.pageSize = Number(sizeSelect.value) || 25;
      state.page = 1;
      renderDataTable();
    });
    sizeLabel.appendChild(sizeSelect);

    const prevBtn = document.createElement('button');
    prevBtn.type = 'button';
    prevBtn.className = 'btn-action';
    prevBtn.textContent = '← Anterior';
    prevBtn.disabled = state.page <= 1;
    prevBtn.addEventListener('click', () => {
      if (state.page > 1) {
        state.page -= 1;
        renderDataTable();
      }
    });

    const nextBtn = document.createElement('button');
    nextBtn.type = 'button';
    nextBtn.className = 'btn-action';
    nextBtn.textContent = 'Siguiente →';
    nextBtn.disabled = state.page >= totalPages;
    nextBtn.addEventListener('click', () => {
      if (state.page < totalPages) {
        state.page += 1;
        renderDataTable();
      }
    });

    controls.appendChild(sizeLabel);
    controls.appendChild(prevBtn);
    controls.appendChild(nextBtn);

    paginationEl.appendChild(info);
    paginationEl.appendChild(controls);
  }

  function renderAutoChart() {
    if (!chartContainerEl) return;
    chartContainerEl.replaceChildren();

    const table = tableById.get(state.tableId);
    const rows = state.filteredRows;
    const width = Math.max(
      280,
      Math.min(1080, Math.floor(chartContainerEl.getBoundingClientRect().width || 820)),
    );

    if (!table || rows.length === 0) {
      if (chartBadgeEl) chartBadgeEl.textContent = 'Sin datos';
      if (chartDescEl) {
        chartDescEl.textContent =
          'No existen filas filtradas para construir el gráfico automático.';
      }
      const p = document.createElement('p');
      p.className = 'ojs-status';
      p.textContent =
        'Ajuste la búsqueda o los filtros de columna para visualizar datos.';
      chartContainerEl.appendChild(p);
      return;
    }

    // 1. Crosswalks: bar chart by XKOS cardinality
    if (table.category === 'crosswalk' && state.columns.includes('cardinality')) {
      const order = ['1:1', 'N:1', '1:0'];
      const counts = new Map(order.map((k) => [k, 0]));
      for (const r of rows) {
        const c = String(r?.cardinality ?? '').trim() || 'Otro';
        counts.set(c, (counts.get(c) || 0) + 1);
      }
      const data = Array.from(counts.entries())
        .filter(([, count]) => count > 0)
        .map(([cardinality, count]) => ({ cardinality, count }));

      if (chartBadgeEl) chartBadgeEl.textContent = 'Cardinalidad XKOS';
      if (chartDescEl) {
        chartDescEl.textContent = `Distribución de ${fmtInt(rows.length)} correspondencias filtradas por cardinalidad determinista (1:1, N:1, 1:0).`;
      }

      const plot = Plot.plot({
        width,
        height: 260,
        marginBottom: 42,
        marginLeft: 56,
        style: PLOT_STYLE,
        x: { label: 'Cardinalidad', domain: data.map((d) => d.cardinality) },
        y: { label: 'Filas', grid: true },
        color: {
          domain: ['1:1', 'N:1', '1:0'],
          range: [
            CARDINALITY_COLORS['1:1'],
            CARDINALITY_COLORS['N:1'],
            CARDINALITY_COLORS['1:0'],
          ],
        },
        marks: [
          Plot.barY(data, {
            x: 'cardinality',
            y: 'count',
            fill: 'cardinality',
            rx: 4,
            title: (d) => `${d.cardinality}: ${fmtInt(d.count)} filas`,
          }),
          Plot.text(data, {
            x: 'cardinality',
            y: 'count',
            text: (d) => fmtInt(d.count),
            dy: -8,
            fill: PALETTE.dark,
            fontWeight: 600,
          }),
          Plot.ruleY([0]),
        ],
      });
      chartContainerEl.appendChild(plot);
      return;
    }

    // 2. Datasets with an explicit quantitative metric column (never sum IDs/codes/years)
    const metricCol = METRIC_PRIORITY.find((c) => state.columns.includes(c));
    if (metricCol) {
      let chartRows = rows;
      const notes = [];

      // Anti-double-count guard for nivel_territorial (nacional Bolivia aggregate + departamento)
      if (state.columns.includes('nivel_territorial') && !state.facets.nivel_territorial) {
        const levels = new Set(
          chartRows
            .map((r) => String(r?.nivel_territorial ?? '').trim())
            .filter(Boolean),
        );
        const hasBoliviaAggregate = chartRows.some(
          (r) =>
            String(r?.nivel_territorial ?? '').trim() === 'nacional' &&
            /bolivia/i.test(String(r?.territorio_raw ?? '')),
        );
        if (levels.has('nacional') && levels.has('departamento') && hasBoliviaAggregate) {
          chartRows = chartRows.filter(
            (r) => String(r?.nivel_territorial ?? '').trim() === 'nacional',
          );
          notes.push('nivel_territorial = nacional (sin doble conteo)');
        }
      }

      // Anti-double-count guard for multi-dimension series
      if (state.columns.includes('dimension') && !state.facets.dimension) {
        const dimCounts = new Map();
        for (const r of chartRows) {
          const d = String(r?.dimension ?? '').trim();
          if (d) dimCounts.set(d, (dimCounts.get(d) || 0) + 1);
        }
        if (dimCounts.size > 1) {
          const preferredDims = [
            'total_anual',
            'total_anual_capacitado',
            'personal_capacitado',
            'total_nacional',
            'departamento',
            'anio',
            'delito',
          ];
          let chosenDim = preferredDims.find((d) => dimCounts.has(d));
          if (!chosenDim) {
            chosenDim = Array.from(dimCounts.entries()).sort((a, b) => b[1] - a[1])[0][0];
          }
          chartRows = chartRows.filter(
            (r) => String(r?.dimension ?? '').trim() === chosenDim,
          );
          notes.push(`dimensión = ${chosenDim}`);
        }
      }

      // Anti-double-count guard for non-additive institutional sources (e.g. ACOBOL vs OEP)
      if (state.columns.includes('fuente_institucional') && !state.facets.fuente_institucional) {
        const fuenteCounts = new Map();
        for (const r of chartRows) {
          const f = String(r?.fuente_institucional ?? '').trim();
          if (f) fuenteCounts.set(f, (fuenteCounts.get(f) || 0) + 1);
        }
        if (fuenteCounts.size > 1) {
          let chosenFuente = fuenteCounts.has('ACOBOL') ? 'ACOBOL' : null;
          if (!chosenFuente) {
            chosenFuente = Array.from(fuenteCounts.entries()).sort(
              (a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0),
            )[0][0];
          }
          chartRows = chartRows.filter(
            (r) => String(r?.fuente_institucional ?? '').trim() === chosenFuente,
          );
          notes.push(`fuente_institucional = ${chosenFuente} (sin suma entre registros)`);
        }
      }

      const years = Array.from(
        new Set(
          chartRows
            .map((r) => String(r?.anio ?? '').trim())
            .filter((y) => y && y !== '0' && /^\d{4}$/.test(y)),
        ),
      ).sort();

      if (state.columns.includes('anio') && years.length >= 2) {
        const byYear = new Map();
        for (const r of chartRows) {
          const y = String(r?.anio ?? '').trim();
          const v = toNum(r?.[metricCol]);
          if (!y || !/^\d{4}$/.test(y) || v === null) continue;
          byYear.set(y, (byYear.get(y) || 0) + v);
        }
        const data = Array.from(byYear.entries())
          .sort((a, b) => (a[0] < b[0] ? -1 : 1))
          .map(([anio, total]) => ({ anio, total }));

        if (data.length > 0) {
          const mLabel = friendlyColLabel(metricCol);
          if (chartBadgeEl) chartBadgeEl.textContent = `Serie anual · ${mLabel}`;
          if (chartDescEl) {
            chartDescEl.textContent = `Evolución anual de ${mLabel.toLowerCase()} según los registros filtrados.`;
          }
          const plot = Plot.plot({
            width,
            height: 290,
            marginBottom: 46,
            marginLeft: 66,
            style: PLOT_STYLE,
            x: { label: 'Año', type: 'band', tickRotate: data.length > 9 ? -35 : 0 },
            y: { label: mLabel, grid: true, tickFormat: (d) => fmtInt(d) },
            marks: [
              Plot.barY(data, {
                x: 'anio',
                y: 'total',
                fill: PALETTE.primary,
                rx: 3,
                title: (d) => `Año ${d.anio}: ${fmtInt(d.total)}`,
              }),
              Plot.ruleY([0]),
            ],
          });
          chartContainerEl.appendChild(plot);
          return;
        }
      }

      // Otherwise aggregate metricCol by best categorical dimension
      const catPriority = [
        'departamento_raw',
        'departamento',
        'territorio_raw',
        'delito_raw',
        'delito',
        'tipo_delito',
        'cargo_tcp_raw',
        'cargo_judicial_raw',
        'tipo_actuacion',
        'categoria_raw',
        'categoria',
        'cargo',
        'institucion',
        'sexo_raw',
        'sexo',
        'fuente_institucional',
        'municipio_raw',
        'municipio',
        'causa_muerte_raw',
        'estado_causa_raw',
        'rango_etario',
        'fuente',
      ];
      const excludedFallbackCols = new Set(
        years.length <= 1
          ? ['anio', 'periodo_corte', 'fuente_origen']
          : ['periodo_corte', 'fuente_origen'],
      );
      const distinctCountForCol = (col) =>
        new Set(
          chartRows
            .map((r) => String(r?.[col] ?? '').trim())
            .filter(Boolean),
        ).size;

      const catCol =
        catPriority.find(
          (c) =>
            state.columns.includes(c) &&
            !excludedFallbackCols.has(c) &&
            distinctCountForCol(c) >= 2,
        ) ||
        state.columns.find(
          (c) =>
            c !== metricCol &&
            !isCodeColumn(c) &&
            !isUrlColumn(c) &&
            !excludedFallbackCols.has(c) &&
            distinctCountForCol(c) >= 2,
        ) ||
        catPriority.find(
          (c) => state.columns.includes(c) && !excludedFallbackCols.has(c),
        ) ||
        state.columns.find(
          (c) =>
            c !== metricCol &&
            !isCodeColumn(c) &&
            !isUrlColumn(c) &&
            !excludedFallbackCols.has(c),
        );

      if (catCol) {
        const totals = new Map();
        for (const r of chartRows) {
          const k = String(r?.[catCol] ?? '').trim() || '(Sin especificar)';
          const v = toNum(r?.[metricCol]);
          if (v === null) continue;
          totals.set(k, (totals.get(k) || 0) + v);
        }
        const topEntries = Array.from(totals.entries())
          .sort((a, b) => b[1] - a[1])
          .slice(0, 15);
        const { leftMargin, data } = buildAdaptiveHorizontalBarData(
          topEntries,
          width,
          'total',
        );

        if (data.length > 0) {
          if (chartBadgeEl) chartBadgeEl.textContent = `Top categorías · ${metricCol}`;
          if (chartDescEl) {
            const extra = notes.length > 0 ? ` (${notes.join('; ')})` : '';
            chartDescEl.textContent = `Suma de ${metricCol} agrupada por ${catCol}${extra} — hasta 15 categorías principales.`;
          }
          const plot = Plot.plot({
            width,
            height: Math.max(220, data.length * 26 + 64),
            marginLeft: leftMargin,
            marginRight: 28,
            marginBottom: 40,
            style: PLOT_STYLE,
            x: { label: metricCol, grid: true, tickFormat: (d) => fmtInt(d) },
            y: { label: null, domain: data.map((d) => d.label) },
            marks: [
              Plot.barX(data, {
                x: 'total',
                y: 'label',
                fill: GOOGLE_CATEGORICAL[0],
                rx: 3,
                title: (d) => `${d.fullLabel}: ${fmtInt(d.total)}`,
              }),
              Plot.ruleX([0]),
            ],
          });
          chartContainerEl.appendChild(plot);
          return;
        }
      }
    }

    // 3. Classifications & Tier 2 registries: frequency count by best categorical column (never sum IDs!)
    const freqPriority = [
      'biblioteca',
      'tribunal',
      'institucion',
      'materia',
      'categoria',
      'departamento',
      'tipo_registro',
      'anio',
      'parent_code',
      'valid_from',
    ];
    let groupCol = null;
    for (const c of freqPriority) {
      if (!state.columns.includes(c)) continue;
      const distinct = new Set(
        rows.map((r) => String(r?.[c] ?? '').trim()).filter((v) => v && v !== '0'),
      );
      if (distinct.size >= 2) {
        groupCol = c;
        break;
      }
    }
    if (!groupCol) {
      groupCol = state.columns.find((c) => !isUrlColumn(c) && !isCodeColumn(c)) || state.columns[0];
    }

    const counts = new Map();
    for (const r of rows) {
      const k = String(r?.[groupCol] ?? '').trim() || '(Sin dato)';
      counts.set(k, (counts.get(k) || 0) + 1);
    }

    if (groupCol === 'anio') {
      const data = Array.from(counts.entries())
        .filter(([k]) => /^\d{4}$/.test(k))
        .sort((a, b) => (a[0] < b[0] ? -1 : 1))
        .map(([anio, count]) => ({ anio, count }));
      if (data.length > 0) {
        if (chartBadgeEl) chartBadgeEl.textContent = 'Conteo anual de registros';
        if (chartDescEl) {
          chartDescEl.textContent = `Frecuencia de registros filtrados por año (${fmtInt(rows.length)} filas).`;
        }
        const plot = Plot.plot({
          width,
          height: 280,
          marginBottom: 46,
          marginLeft: 56,
          style: PLOT_STYLE,
          x: { label: 'Año', type: 'band', tickRotate: data.length > 9 ? -35 : 0 },
          y: { label: 'Registros', grid: true },
          marks: [
            Plot.barY(data, {
              x: 'anio',
              y: 'count',
              fill: GOOGLE_CATEGORICAL[1],
              rx: 3,
              title: (d) => `Año ${d.anio}: ${fmtInt(d.count)} registros`,
            }),
            Plot.ruleY([0]),
          ],
        });
        chartContainerEl.appendChild(plot);
        return;
      }
    }

    const topEntries = Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 15);
    const { leftMargin, data } = buildAdaptiveHorizontalBarData(
      topEntries,
      width,
      'count',
    );

    if (chartBadgeEl) chartBadgeEl.textContent = `Frecuencia por ${groupCol}`;
    if (chartDescEl) {
      chartDescEl.textContent = `Conteo de registros filtrados agrupados por ${groupCol} (hasta 15 valores principales; sin suma de identificadores).`;
    }
    const plot = Plot.plot({
      width,
      height: Math.max(210, data.length * 26 + 64),
      marginLeft: leftMargin,
      marginRight: 28,
      marginBottom: 40,
      style: PLOT_STYLE,
      x: { label: 'Registros', grid: true, tickFormat: (d) => fmtInt(d) },
      y: { label: null, domain: data.map((d) => d.label) },
      marks: [
        Plot.barX(data, {
          x: 'count',
          y: 'label',
          fill: GOOGLE_CATEGORICAL[0],
          rx: 3,
          title: (d) => `${d.fullLabel}: ${fmtInt(d.count)} registros`,
        }),
        Plot.ruleX([0]),
      ],
    });
    chartContainerEl.appendChild(plot);
  }

  function renderGovernanceInspector() {
    if (!schemaPanelEl || !bundle) return;
    schemaPanelEl.replaceChildren();

    const table = tableById.get(state.tableId);
    if (!table) return;

    const schema = bundle.schemas?.[table.id] || null;
    const odcs = bundle.odcs?.[table.id] || null;
    const access = bundle.access?.[table.id] || null;
    const policy = bundle.policy?.[table.id] || null;
    const driftProfile = bundle.drift?.profiles?.[table.id] || null;
    const driftRun = bundle.drift?._run || null;
    const dist = driftProfile?.distributions?.[0] || null;
    const obsProfile = dist?.observed_profile || null;
    const nodeId = `/${String(table.odkn_path || '').replace(/^\/+/, '')}`;

    // Top bar: node link + governance badges
    const topBar = document.createElement('div');
    topBar.className = 'datos-gov-topbar';

    const badgesWrap = document.createElement('div');
    badgesWrap.className = 'datos-gov-badges';

    const addBadge = (text, cls = 'badge') => {
      const b = document.createElement('span');
      b.className = cls;
      b.textContent = text;
      badgesWrap.appendChild(b);
    };

    addBadge(
      `Frictionless Schema 2.0 · ${fmtInt(schema?.fields?.length || 0)} campos`,
      'badge',
    );
    if (odcs) {
      addBadge(`ODCS ${odcs.apiVersion || 'v3.0.2'} (${odcs.status || 'active'})`, 'badge badge-odcs');
    } else {
      addBadge('Sin contrato ODCS adicional', 'badge');
    }
    if (access) {
      addBadge(
        `Capa 2 Acceso v${access.schema_version || '0.4'}`,
        'badge badge-n-1',
      );
    }
    if (policy) {
      addBadge(
        `Capa 3 Política v${policy.schema_version || '0.3'} · ${policy.access_tier_hint || 'L0'} · authoritative: ${String(policy.authoritative)}`,
        'badge badge-tlp',
      );
      addBadge(bundle.bundle_meta?.tlp_ceiling || 'TLP:CLEAR', 'badge badge-tlp');
    }
    if (driftProfile) {
      addBadge(
        `Drift: ${driftProfile.status || 'ok'}`,
        driftProfile.status === 'ok' ? 'badge badge-1-1' : 'badge badge-1-0',
      );
    }

    const nodeLink = document.createElement('a');
    nodeLink.className = 'btn-action primary';
    nodeLink.href = `${base}conocimiento/?node=${encodeURIComponent(nodeId)}`;
    nodeLink.textContent = 'Ver nodo ODKN →';

    topBar.appendChild(badgesWrap);
    topBar.appendChild(nodeLink);
    schemaPanelEl.appendChild(topBar);

    // Governance summary metadata (Layer 2 + Layer 3 + Drift)
    const metaGrid = document.createElement('div');
    metaGrid.className = 'datos-gov-grid';

    const makeMetaCard = (heading, pairs) => {
      const card = document.createElement('div');
      card.className = 'datos-gov-card';
      const h4 = document.createElement('h4');
      h4.textContent = heading;
      card.appendChild(h4);
      const dl = document.createElement('dl');
      dl.className = 'detail-dl';
      for (const [k, v] of pairs) {
        const dt = document.createElement('dt');
        dt.textContent = k;
        const dd = document.createElement('dd');
        if (v instanceof Node) {
          dd.appendChild(v);
        } else {
          dd.textContent = String(v ?? '—');
        }
        dl.appendChild(dt);
        dl.appendChild(dd);
      }
      card.appendChild(dl);
      return card;
    };

    const accessRes = access?.resources?.[0] || null;
    metaGrid.appendChild(
      makeMetaCard('Capa 2 (Acceso) y Capa 3 (Política)', [
        ['Concepto ODKN', access?.concept_id || policy?.concept_id || table.id],
        ['Conector / tipo', accessRes ? `${accessRes.connector_id} (${accessRes.access_kind})` : '—'],
        ['Capacidades', accessRes?.capabilities?.join(', ') || '—'],
        ['Nivel / Autoritativo', policy ? `${policy.access_tier_hint} · authoritative=${String(policy.authoritative)}` : '—'],
        [
          'Guardrails LLM / PII',
          policy?.client_guardrails
            ? `LLM externo=${String(policy.client_guardrails.allow_external_llm_context)} · datos personales=${String(policy.client_guardrails.has_personal_data)}`
            : '—',
        ],
      ]),
    );

    const shaCode = document.createElement('code');
    shaCode.className = 'datos-sha-code';
    shaCode.textContent = dist?.target_sha256 || table.sha256 || '—';

    const driftPairs = [
      ['Estado / Evidencia', driftProfile ? `${driftProfile.status} (${driftProfile.evidence_class})` : '—'],
      ['Filas / Bytes observados', obsProfile ? `${fmtInt(obsProfile.row_count)} filas · ${formatBytes(obsProfile.byte_size)} (${fmtInt(obsProfile.byte_size)} B)` : '—'],
      ['SHA-256 verificado', shaCode],
      ['Cobertura temporal obs.', obsProfile?.observed_temporal ? `${obsProfile.observed_temporal.start} → ${obsProfile.observed_temporal.end}` : table.temporal_range || '—'],
      [
        'Ejecución global Drift',
        driftRun
          ? `${fmtInt(driftRun.concepts_checked)} revisados · ${fmtInt(driftRun.drifted_count)} deriva · ${fmtInt(driftRun.error_count)} errores`
          : '—',
      ],
    ];
    if (Array.isArray(obsProfile?.checks) && obsProfile.checks.length > 0) {
      driftPairs.push([
        'Chequeos observados',
        obsProfile.checks
          .map((c) => `${c.rule_id}: ${c.status} (${fmtInt(c.affected_count)})`)
          .join(' · '),
      ]);
    }
    metaGrid.appendChild(makeMetaCard('Perfil de Deriva (.odkn/drift/)', driftPairs));
    schemaPanelEl.appendChild(metaGrid);

    // Optional Bitol ODCS 3.0.2 contract block (for the 4 fact tables)
    if (odcs) {
      const odcsBox = document.createElement('div');
      odcsBox.className = 'datos-odcs-box';
      const odcsHead = document.createElement('div');
      odcsHead.className = 'datos-odcs-head';
      const odcsTitle = document.createElement('strong');
      odcsTitle.textContent = `Contrato Bitol ODCS ${odcs.apiVersion || 'v3.0.2'} — ${odcs.name || table.id}`;
      const odcsMeta = document.createElement('span');
      odcsMeta.className = 'ojs-status';
      odcsMeta.style.margin = '0';
      odcsMeta.textContent = `id: ${odcs.id || table.id} · v${odcs.version || '1.0.0'} · estado: ${odcs.status || 'active'}`;
      odcsHead.appendChild(odcsTitle);
      odcsHead.appendChild(odcsMeta);
      odcsBox.appendChild(odcsHead);

      const odcsProps = odcs.schema?.[0]?.properties || [];
      if (odcsProps.length > 0) {
        const drawer = document.createElement('details');
        drawer.className = 'table-drawer';
        drawer.style.marginTop = '10px';
        drawer.style.marginBottom = '0';
        const sum = document.createElement('summary');
        sum.textContent = `Propiedades del contrato ODCS (${odcsProps.length} columnas)`;
        drawer.appendChild(sum);

        const body = document.createElement('div');
        body.className = 'table-drawer-body';
        const wrap = document.createElement('div');
        wrap.className = 'ojs-table-wrap';
        const tbl = document.createElement('table');
        tbl.className = 'inst-table';
        const thead = document.createElement('thead');
        const htr = document.createElement('tr');
        for (const h of ['Propiedad', 'Tipo lógico', 'Tipo físico', 'Requerido', 'Descripción']) {
          const th = document.createElement('th');
          th.textContent = h;
          htr.appendChild(th);
        }
        thead.appendChild(htr);
        tbl.appendChild(thead);

        const tbody = document.createElement('tbody');
        for (const prop of odcsProps) {
          const tr = document.createElement('tr');
          const c1 = document.createElement('td');
          const code = document.createElement('code');
          code.textContent = prop.name || '';
          c1.appendChild(code);
          const c2 = document.createElement('td');
          c2.textContent = prop.logicalType || '—';
          const c3 = document.createElement('td');
          c3.textContent = prop.physicalType || '—';
          const c4 = document.createElement('td');
          c4.textContent = prop.required ? 'Sí' : 'No';
          const c5 = document.createElement('td');
          c5.textContent = prop.description || '—';
          tr.append(c1, c2, c3, c4, c5);
          tbody.appendChild(tr);
        }
        tbl.appendChild(tbody);
        wrap.appendChild(tbl);
        body.appendChild(wrap);
        drawer.appendChild(body);
        odcsBox.appendChild(drawer);
      }
      schemaPanelEl.appendChild(odcsBox);
    }

    // Plane 0 Frictionless Table Schema 2.0 fields table
    const fields = schema?.fields || [];
    const schemaHeading = document.createElement('h4');
    schemaHeading.className = 'datos-schema-heading';
    schemaHeading.textContent = `Esquema Frictionless Plane 0 (${fields.length} campos)`;
    schemaPanelEl.appendChild(schemaHeading);

    const wrap = document.createElement('div');
    wrap.className = 'ojs-table-wrap';
    const tbl = document.createElement('table');
    tbl.className = 'inst-table';

    const thead = document.createElement('thead');
    const htr = document.createElement('tr');
    for (const label of ['Campo', 'Tipo', 'Restricciones', 'Descripción']) {
      const th = document.createElement('th');
      th.textContent = label;
      htr.appendChild(th);
    }
    thead.appendChild(htr);
    tbl.appendChild(thead);

    const tbody = document.createElement('tbody');
    for (const f of fields) {
      const tr = document.createElement('tr');
      const tdName = document.createElement('td');
      const code = document.createElement('code');
      code.textContent = f.name || '';
      tdName.appendChild(code);

      const tdType = document.createElement('td');
      tdType.textContent = f.type || 'string';

      const tdCons = document.createElement('td');
      const cons = [];
      if (f.constraints?.required) cons.push('required');
      if (f.constraints?.unique) cons.push('unique');
      if (Array.isArray(f.constraints?.enum)) {
        const preview = f.constraints.enum.slice(0, 6).join(', ');
        const more = f.constraints.enum.length > 6 ? `, +${f.constraints.enum.length - 6}` : '';
        cons.push(`enum(${preview}${more})`);
      }
      if (f.constraints?.pattern) cons.push(`pattern(${f.constraints.pattern})`);
      tdCons.textContent = cons.length > 0 ? cons.join(' · ') : '—';

      const tdDesc = document.createElement('td');
      tdDesc.textContent = f.description || '—';

      tr.append(tdName, tdType, tdCons, tdDesc);
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    schemaPanelEl.appendChild(wrap);
  }

  function applyFiltersAndRender({ skipChart = false } = {}) {
    computeFilteredAndSorted();
    updateStatusBar();
    renderDataTable();
    if (!skipChart) {
      renderAutoChart();
    }
  }

  async function loadTable(tableId, { preserveSearch = false, updateUrl = true } = {}) {
    const table = tableById.get(tableId);
    if (!table) return;

    state.tableId = table.id;
    state.facets = {};
    state.sortCol = null;
    state.sortDir = 'none';
    state.page = 1;
    if (!preserveSearch) {
      state.search = '';
      if (searchInputEl instanceof HTMLInputElement) {
        searchInputEl.value = '';
      }
    }

    renderTableSelect();
    if (downloadFullLink instanceof HTMLAnchorElement) {
      downloadFullLink.href = dataUrl(table.path);
      downloadFullLink.download = `${table.id}.csv`;
    }
    if (updateUrl) syncUrl();
    renderGovernanceInspector();

    const token = ++state.loadToken;
    if (statusEl) {
      statusEl.textContent = `Cargando ${table.title} (${fmtInt(table.rows)} filas)…`;
    }

    try {
      let rows = csvCache.get(table.id);
      if (!rows) {
        rows = await fetchCsvRaw(table.path);
        csvCache.set(table.id, rows);
      }
      if (token !== state.loadToken) return;

      const cols = Array.isArray(rows.columns) && rows.columns.length > 0
        ? rows.columns
        : rows.length > 0
          ? Object.keys(rows[0])
          : [];

      state.rawRows = rows;
      state.columns = cols;
      state.numericCols = detectNumericSortableColumns(cols, rows);
      state.visibleColumns = chooseDefaultVisibleColumns(cols);
      state.facetDefs = chooseFacetColumns(cols, rows);

      renderFacets();
      renderColumnToggles();
      applyFiltersAndRender();
    } catch (err) {
      if (token !== state.loadToken) return;
      if (statusEl) {
        statusEl.textContent =
          err instanceof Error ? err.message : `Error cargando ${table.path}`;
      }
    }
  }

  // Event listeners
  if (categoryTabsEl) {
    categoryTabsEl.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextCat = btn.dataset.category || 'all';
        if (nextCat === state.category) return;
        state.category = nextCat;
        showNotice('');
        renderCategoryTabs();

        const subset =
          nextCat === 'all'
            ? tables
            : tables.filter((t) => t.group === nextCat);
        const keepCurrent = subset.some((t) => t.id === state.tableId);
        renderTableSelect();
        if (!keepCurrent && subset.length > 0) {
          void loadTable(subset[0].id, { preserveSearch: false, updateUrl: true });
        }
      });
    });
  }

  if (tableSelectEl instanceof HTMLSelectElement) {
    tableSelectEl.addEventListener('change', () => {
      showNotice('');
      void loadTable(tableSelectEl.value, { preserveSearch: false, updateUrl: true });
    });
  }

  let urlTimer = null;
  if (searchInputEl instanceof HTMLInputElement) {
    searchInputEl.addEventListener('input', () => {
      state.search = searchInputEl.value;
      state.page = 1;
      applyFiltersAndRender();
      clearTimeout(urlTimer);
      urlTimer = setTimeout(syncUrl, 200);
    });
  }

  if (colsAllBtn) {
    colsAllBtn.addEventListener('click', () => {
      state.visibleColumns = new Set(state.columns);
      renderColumnToggles();
      renderDataTable();
    });
  }

  if (colsEssentialBtn) {
    colsEssentialBtn.addEventListener('click', () => {
      state.visibleColumns = chooseDefaultVisibleColumns(state.columns);
      renderColumnToggles();
      renderDataTable();
    });
  }

  if (exportCsvBtn) {
    exportCsvBtn.addEventListener('click', () => {
      downloadCsv(
        state.sortedRows,
        getActiveColumns(),
        `${state.tableId || 'datos'}_filtrado.csv`,
      );
    });
  }

  if (exportJsonBtn) {
    exportJsonBtn.addEventListener('click', () => {
      downloadJson(
        state.sortedRows,
        `${state.tableId || 'datos'}_filtrado.json`,
      );
    });
  }

  if (typeof ResizeObserver !== 'undefined' && chartContainerEl) {
    let resizeTimer = null;
    let lastW = Math.floor(chartContainerEl.getBoundingClientRect().width || 0);
    const ro = new ResizeObserver((entries) => {
      const w = Math.floor(entries[0]?.contentRect?.width || 0);
      if (w > 0 && Math.abs(w - lastW) >= 24) {
        lastW = w;
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
          if (state.rawRows.length > 0) renderAutoChart();
        }, 120);
      }
    });
    ro.observe(chartContainerEl);
  }

  const params = new URLSearchParams(window.location.search);
  const rawTable = params.get('table');
  const trimmedTable = (rawTable ?? '').trim();
  const rawQ = params.get('q') || '';

  let initialTableId = tableById.has(DEFAULT_TABLE_ID)
    ? DEFAULT_TABLE_ID
    : tables[0]?.id || '';

  if (trimmedTable !== '') {
    if (tableById.has(trimmedTable)) {
      initialTableId = trimmedTable;
      showNotice('');
    } else {
      showNotice('La tabla solicitada no está disponible; se muestra la tabla principal.');
    }
  }

  state.category = 'all';
  state.search = rawQ;
  if (searchInputEl instanceof HTMLInputElement) {
    searchInputEl.value = rawQ;
  }

  renderCategoryTabs();
  renderTableSelect();
  await loadTable(initialTableId, {
    preserveSearch: Boolean(rawQ),
    updateUrl: false,
  });
}
