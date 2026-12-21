import {
  PALETTE,
  PLOT_STYLE,
  attachDialogLightDismiss,
  createOjsModule,
  defineChart,
  defineResponsiveWidth,
  downloadCsv,
  escapeHtml,
  fetchCsvRaw,
  fmtInt,
  safeHref,
  splitSafeUrls,
  toNum,
} from './runtime.js';

const rootEl = document.querySelector('#repositorios-root');

if (rootEl) {
  const { main, Plot } = createOjsModule();
  defineResponsiveWidth(main, '#repositorios-root', 300, 1180);

  const controlsEl = document.querySelector('#repo-controls');
  const statusEl = document.querySelector('#repo-status');
  const tableEl = document.querySelector('#repo-table-container');
  const exportBtn = document.querySelector('#repo-export-csv');
  const dialogEl = document.querySelector('#repo-detail-dialog');
  const dialogTitleEl = document.querySelector('#repo-dialog-title');
  const dialogBodyEl = document.querySelector('#repo-dialog-body');
  const dialogCloseTop = document.querySelector('#repo-dialog-close');
  const dialogCloseBottom = document.querySelector('#repo-dialog-close-btn');
  const tabButtons = [...document.querySelectorAll('[data-repo-tab]')];

  if (dialogEl) {
    attachDialogLightDismiss(dialogEl);
    if (dialogCloseTop) dialogCloseTop.addEventListener('click', () => dialogEl.close());
    if (dialogCloseBottom) dialogCloseBottom.addEventListener('click', () => dialogEl.close());
  }

  const PAGE_SIZE = 20;

  const truncate = (s, max = 96) => {
    const str = String(s || '').trim();
    if (!str) return '—';
    return str.length > max ? `${str.slice(0, max - 1)}…` : str;
  };

  const shortLabel = (s, max = 24) => {
    const str = String(s || '').trim();
    if (str.length <= max) return str;
    return `${str.slice(0, Math.max(1, max - 1)).trimEnd()}…`;
  };

  const calcMaxChars = (marginLeft, compact) =>
    Math.max(12, Math.floor((marginLeft - 24) / (compact ? 7.1 : 7.5)));

  const buildUniqueShortLabels = (
    items,
    maxLen,
    getKey = (d) => d.label,
    getLabel = (d) => d.label
  ) => {
    const initial = items.map((d) => {
      const key = String(getKey(d));
      const full = String(getLabel(d) || key).trim();
      return { key, full, short: shortLabel(full, maxLen) };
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
      const group = byShort.get(entry.short);
      if (group.length === 1 && !used.has(entry.short)) {
        used.add(entry.short);
        result.set(entry.key, entry.short);
        continue;
      }
      const words = entry.full.split(/\s+/).filter(Boolean);
      const tail = words.length > 1 ? words[words.length - 1] : entry.key.slice(-6);
      const tailClean = tail.slice(0, Math.min(7, Math.max(3, Math.floor(maxLen / 3))));
      const prefixBudget = Math.max(4, maxLen - tailClean.length - 2);
      let candidate = `${entry.full.slice(0, prefixBudget).trimEnd()}…${tailClean}`;
      let idx = 2;
      while (used.has(candidate)) {
        const suffix = ` (${idx})`;
        candidate = `${entry.full.slice(0, Math.max(3, maxLen - suffix.length - 1)).trimEnd()}…${suffix}`;
        idx += 1;
      }
      used.add(candidate);
      result.set(entry.key, candidate);
    }
    return result;
  };

  const uniqueVals = (rows, col, emptyLabel = null) => {
    const set = new Set();
    let hasEmpty = false;
    for (const r of rows) {
      const v = String(r[col] || '').trim();
      if (v) set.add(v);
      else hasEmpty = true;
    }
    const sorted = [...set].sort((a, b) => a.localeCompare(b, 'es'));
    if (emptyLabel && hasEmpty) sorted.push(emptyLabel);
    return sorted;
  };

  const state = {
    tab: 'biblioteca',
    filters: {},
    search: '',
    page: 1,
    datasets: null,
    filtered: [],
  };

  main.define('repoChartState', () => null);
  const pushChartState = (val) => {
    main.redefine('repoChartState', () => val);
  };

  defineChart(
    main,
    'repoDistChart',
    '#repo-chart',
    (chartState, width) => {
      const w = Math.max(280, Math.min(width - 56, 1120));
      if (!chartState || !chartState.rows || chartState.rows.length === 0) {
        const div = document.createElement('div');
        div.className = 'alert info';
        div.textContent =
          'No existen documentos que coincidan con los filtros actuales para graficar.';
        return div;
      }

      const { tab, rows } = chartState;
      const counts = new Map();

      if (tab === 'biblioteca') {
        for (const r of rows) {
          const k = r.biblioteca || 'Sin categoría';
          counts.set(k, (counts.get(k) || 0) + 1);
        }
      } else if (tab === 'jurisprudencia') {
        for (const r of rows) {
          const y = r.anio || 'Sin año';
          const inst = r.institucion_code === 'INST_TSJ' ? 'TSJ' : 'TCP';
          const k = `${y}|${inst}`;
          const prev = counts.get(k) || { anio: y, inst, count: 0 };
          prev.count += 1;
          counts.set(k, prev);
        }
        const items = [...counts.values()].sort((a, b) =>
          String(a.anio).localeCompare(String(b.anio))
        );
        return Plot.plot({
          width: w,
          height: 230,
          marginTop: 18,
          marginRight: 18,
          marginBottom: 34,
          marginLeft: 50,
          style: PLOT_STYLE,
          color: {
            legend: true,
            domain: ['TCP', 'TSJ'],
            range: [PALETTE.primary, PALETTE.green],
          },
          x: { label: 'Año de resolución', type: 'band' },
          y: { label: 'Resoluciones', grid: true, zero: true },
          marks: [
            Plot.barY(
              items,
              Plot.stackY({
                x: 'anio',
                y: 'count',
                fill: 'inst',
                rx: 2,
                tip: true,
                title: (d) => `${d.inst} (${d.anio}): ${fmtInt(d.count)} resoluciones`,
              })
            ),
          ],
        });
      } else if (tab === 'publicaciones') {
        for (const r of rows) {
          const k = r.categoria || 'Sin categoría';
          const prev = counts.get(k) || { label: k, count: 0, descargas: 0 };
          prev.count += 1;
          prev.descargas += toNum(r.descargas) ?? 0;
          counts.set(k, prev);
        }
        const items = [...counts.values()].sort((a, b) => b.count - a.count);
        const compact = w < 480;
        const marginLeft = compact ? 136 : 230;
        const maxChars = calcMaxChars(marginLeft, compact);
        const labelByKey = buildUniqueShortLabels(items, maxChars, (d) => d.label, (d) => d.label);
        const maxVal = Math.max(...items.map((d) => d.count), 1);
        return Plot.plot({
          width: w,
          height: Math.max(190, items.length * 36 + 46),
          marginTop: 10,
          marginRight: compact ? 74 : 96,
          marginBottom: 32,
          marginLeft,
          style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
          x: { label: 'Publicaciones', grid: true, domain: [0, maxVal * 1.24] },
          y: {
            label: null,
            domain: items.map((d) => d.label),
            tickFormat: (k) => labelByKey.get(k) || k,
          },
          marks: [
            Plot.barX(items, {
              x: 'count',
              y: 'label',
              fill: PALETTE.cyan,
              rx: 3,
              tip: true,
              title: (d) =>
                `${d.label}\nDocumentos: ${fmtInt(d.count)}\nDescargas acumuladas: ${fmtInt(d.descargas)}`,
            }),
            Plot.text(items, {
              x: 'count',
              y: 'label',
              text: (d) =>
                compact ? fmtInt(d.count) : `${fmtInt(d.count)} (${fmtInt(d.descargas)} desc.)`,
              textAnchor: 'start',
              dx: 6,
              fontSize: compact ? 10 : 10.5,
              fill: PALETTE.dark,
            }),
          ],
        });
      } else {
        for (const r of rows) {
          const k = r.materia || 'Sin materia';
          counts.set(k, (counts.get(k) || 0) + 1);
        }
      }

      const items = [...counts.entries()]
        .map(([label, count]) => ({ label, count }))
        .sort((a, b) => b.count - a.count);
      const compact = w < 480;
      const marginLeft = compact ? 132 : 196;
      const maxChars = calcMaxChars(marginLeft, compact);
      const labelByKey = buildUniqueShortLabels(items, maxChars, (d) => d.label, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.count), 1);

      return Plot.plot({
        width: w,
        height: Math.max(190, items.length * 34 + 46),
        marginTop: 10,
        marginRight: 52,
        marginBottom: 32,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Documentos', grid: true, domain: [0, maxVal * 1.2] },
        y: {
          label: null,
          domain: items.map((d) => d.label),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'count',
            y: 'label',
            fill: tab === 'concurso' ? PALETTE.purple : PALETTE.primary,
            rx: 3,
            tip: true,
            title: (d) => `${d.label}: ${fmtInt(d.count)} documentos`,
          }),
          Plot.text(items, {
            x: 'count',
            y: 'label',
            text: (d) => fmtInt(d.count),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['repoChartState', 'width']
  );

  // -------------------------------------------------------------------------
  // Detail Modal Renderer (ZERO truncation, ZERO XSS)
  // -------------------------------------------------------------------------
  function openDetailDialog(tab, row) {
    if (!dialogEl || !dialogTitleEl || !dialogBodyEl) return;

    dialogBodyEl.innerHTML = '';

    const titleMap = {
      biblioteca: row.titulo || row.record_id || 'Registro de Biblioteca Jurídica',
      jurisprudencia: `${row.institucion || ''} — ${row.codigo_resolucion || row.archivo_nombre || 'Resolución'}`,
      publicaciones: row.titulo || row.slug || 'Publicación DLP',
      concurso: `${row.titulo || 'Sentencia premiada'} (ID ${row.id_sentencia || '—'})`,
    };
    dialogTitleEl.textContent = titleMap[tab] || 'Ficha documental';

    const metaPairs = [];
    const narratives = [];
    const linkItems = [];

    if (tab === 'biblioteca') {
      metaPairs.push(
        ['ID registro', row.record_id],
        ['Biblioteca', row.biblioteca],
        ['Subcategoría', row.subcategoria],
        ['Tipo de norma', row.tipo_norma],
        ['Tema', row.tema],
        ['Subtema', row.subtema],
        ['Sistema DDHH', row.sistema_ddhh || row.sistema_ddhh_code],
        ['Comité / Órgano', row.comite || row.organo],
        ['Tribunal', row.tribunal],
        ['País', row.pais],
        ['Nro. Sentencia', row.nro_sentencia],
        ['Fecha / Año', row.fecha || row.anio || 'Sin año'],
        ['Archivo', row.archivo_nombre]
      );
      if (row.resumen) narratives.push(['Resumen', row.resumen]);
      if (row.texto_extracto) narratives.push(['Extracto documental completo', row.texto_extracto]);
      const primary = safeHref(row.pdf_url);
      const extras = splitSafeUrls(row.pdf_urls_all);
      const allLinks = [...new Set([primary, ...extras].filter(Boolean))];
      allLinks.forEach((u, idx) =>
        linkItems.push({ url: u, label: allLinks.length > 1 ? `Documento ${idx + 1} ↗` : 'Abrir documento ↗' })
      );
    } else if (tab === 'jurisprudencia') {
      metaPairs.push(
        ['Institución', `${row.institucion} (${row.institucion_code})`],
        ['Colección', row.coleccion],
        ['Año', row.anio || 'Sin año'],
        ['Departamento', `${row.departamento} (${row.codigo_ine_departamento})`],
        ['Sala', row.sala || '—'],
        ['Código resolución', row.codigo_resolucion],
        ['Archivo', row.archivo_nombre],
        ['Tamaño', row.tamano_etiqueta]
      );
      const pdf = safeHref(row.pdf_url);
      if (pdf) linkItems.push({ url: pdf, label: 'Abrir PDF oficial ↗' });
    } else if (tab === 'publicaciones') {
      metaPairs.push(
        ['ID WP', row.wp_post_id],
        ['Categoría', row.categoria],
        ['Autor', row.autor || '—'],
        ['Descargas', fmtInt(toNum(row.descargas) ?? 0)],
        ['Tipo MIME', row.mime_type || '—'],
        ['Tamaño', row.tamano_etiqueta || '—'],
        ['Archivo', row.archivo_nombre || '—']
      );
      if (row.resumen) narratives.push(['Resumen', row.resumen]);
      const fUrl = safeHref(row.file_url);
      const dUrl = safeHref(row.document_url);
      if (fUrl) linkItems.push({ url: fUrl, label: 'Descargar archivo ↗' });
      if (dUrl) linkItems.push({ url: dUrl, label: 'Ver ficha en portal OBS ↗' });
    } else {
      metaPairs.push(
        ['ID Sentencia', row.id_sentencia],
        ['Año', row.anio || 'Sin año'],
        ['Fecha de envío', row.fecha_envio || '—'],
        ['Estado', row.estado],
        ['Materia', `${row.materia} (${row.materia_code})`],
        ['Tipo de resolución', row.tipo_resolucion],
        ['Instancia / Dictada por', row.dictada || '—'],
        ['Autoridades', row.autoridades || '—'],
        ['Descriptores', row.descriptores || '—'],
        ['Archivo', row.archivo_nombre || 'Sin archivo']
      );
      if (row.resumen) narratives.push(['Resumen', row.resumen]);
      if (row.hechos) narratives.push(['Hechos', row.hechos]);
      if (row.analisis) narratives.push(['Análisis jurídico completo', row.analisis]);
      if (row.decision_resumen) narratives.push(['Decisión / Resolución', row.decision_resumen]);
      const pdf = safeHref(row.pdf_url);
      if (pdf) linkItems.push({ url: pdf, label: 'Abrir documento oficial ↗' });
    }

    const dl = document.createElement('dl');
    dl.className = 'detail-dl';
    for (const [k, v] of metaPairs) {
      if (!v) continue;
      const dt = document.createElement('dt');
      dt.textContent = k;
      const dd = document.createElement('dd');
      dd.textContent = String(v);
      dl.appendChild(dt);
      dl.appendChild(dd);
    }

    const dtLinks = document.createElement('dt');
    dtLinks.textContent = 'Enlaces oficiales';
    const ddLinks = document.createElement('dd');
    if (linkItems.length) {
      const box = document.createElement('div');
      box.className = 'repo-links-list';
      for (const item of linkItems) {
        const a = document.createElement('a');
        a.className = 'btn-action';
        a.href = item.url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.textContent = item.label;
        box.appendChild(a);
      }
      ddLinks.appendChild(box);
    } else {
      const span = document.createElement('span');
      span.className = 'badge badge-1-0';
      span.textContent = 'Sin archivo';
      ddLinks.appendChild(span);
    }
    dl.appendChild(dtLinks);
    dl.appendChild(ddLinks);
    dialogBodyEl.appendChild(dl);

    for (const [heading, text] of narratives) {
      const sec = document.createElement('div');
      sec.className = 'repo-narrative-section';
      const h4 = document.createElement('h4');
      h4.textContent = `${heading} (${fmtInt(text.length)} caracteres)`;
      const block = document.createElement('div');
      block.className = 'repo-narrative-block';
      block.textContent = text; // STRICT textContent — zero truncation, zero XSS
      sec.appendChild(h4);
      sec.appendChild(block);
      dialogBodyEl.appendChild(sec);
    }

    dialogEl.showModal();
  }

  // -------------------------------------------------------------------------
  // Tab Configurations
  // -------------------------------------------------------------------------
  const TAB_CONFIG = {
    biblioteca: {
      filename: 'biblioteca_juridica_filtrado.csv',
      facets: [
        { col: 'biblioteca', label: 'Biblioteca' },
        { col: 'subcategoria', label: 'Subcategoría' },
        { col: 'sistema_ddhh_code', label: 'Sistema DDHH' },
        { col: 'pais', label: 'País' },
      ],
      searchCols: ['record_id', 'titulo', 'resumen', 'texto_extracto', 'tema', 'organo', 'pais'],
      searchPlaceholder: 'Buscar título, tema, órgano, extracto...',
    },
    jurisprudencia: {
      filename: 'jurisprudencia_tsj_tcp_filtrado.csv',
      facets: [
        { col: 'institucion_code', label: 'Institución' },
        { col: 'departamento', label: 'Departamento' },
        { col: 'anio', label: 'Año' },
        { col: 'sala', label: 'Sala', emptyLabel: 'Sin sala (TCP)' },
      ],
      searchCols: ['codigo_resolucion', 'sala', 'archivo_nombre', 'departamento', 'institucion'],
      searchPlaceholder: 'Buscar código resolución, sala, archivo...',
    },
    publicaciones: {
      filename: 'publicaciones_dlp_filtrado.csv',
      facets: [
        { col: 'categoria', label: 'Categoría' },
        { col: 'mime_type', label: 'Tipo de archivo' },
      ],
      searchCols: ['titulo', 'resumen', 'autor', 'archivo_nombre', 'categoria'],
      searchPlaceholder: 'Buscar título, resumen, autor...',
    },
    concurso: {
      filename: 'concurso_sentencias_filtrado.csv',
      facets: [
        { col: 'anio', label: 'Año', emptyLabel: 'Sin año' },
        { col: 'materia', label: 'Materia' },
        { col: 'tipo_resolucion', label: 'Tipo de resolución' },
      ],
      searchCols: [
        'id_sentencia',
        'titulo',
        'descriptores',
        'hechos',
        'analisis',
        'resumen',
        'autoridades',
        'dictada',
      ],
      searchPlaceholder: 'Buscar título, hechos, análisis, descriptores...',
    },
  };

  function buildControls() {
    if (!controlsEl || !state.datasets) return;
    const cfg = TAB_CONFIG[state.tab];
    const rows = state.datasets[state.tab];
    controlsEl.innerHTML = '';

    for (const facet of cfg.facets) {
      const slot = document.createElement('div');
      slot.className = 'ojs-control-slot';
      const form = document.createElement('form');
      const label = document.createElement('label');
      const selId = `repo-facet-${state.tab}-${facet.col}`;
      label.setAttribute('for', selId);
      label.textContent = facet.label;
      const select = document.createElement('select');
      select.id = selId;
      select.dataset.facetCol = facet.col;

      const optAll = document.createElement('option');
      optAll.value = '';
      optAll.textContent = 'Todos';
      select.appendChild(optAll);

      const vals = uniqueVals(rows, facet.col, facet.emptyLabel || null);
      for (const v of vals) {
        const opt = document.createElement('option');
        opt.value = v;
        opt.textContent = v;
        select.appendChild(opt);
      }
      select.value = state.filters[facet.col] || '';
      select.addEventListener('change', () => {
        state.filters[facet.col] = select.value;
        state.page = 1;
        applyAndRender();
      });

      form.appendChild(label);
      form.appendChild(select);
      slot.appendChild(form);
      controlsEl.appendChild(slot);
    }

    const searchSlot = document.createElement('div');
    searchSlot.className = 'ojs-control-slot wide';
    const searchForm = document.createElement('form');
    searchForm.addEventListener('submit', (e) => e.preventDefault());
    const searchLabel = document.createElement('label');
    searchLabel.setAttribute('for', 'repo-search-input');
    searchLabel.textContent = 'Búsqueda de texto completo';
    const input = document.createElement('input');
    input.type = 'search';
    input.id = 'repo-search-input';
    input.placeholder = cfg.searchPlaceholder;
    input.value = state.search;
    input.addEventListener('input', () => {
      state.search = input.value;
      state.page = 1;
      applyAndRender();
    });
    searchForm.appendChild(searchLabel);
    searchForm.appendChild(input);
    searchSlot.appendChild(searchForm);
    controlsEl.appendChild(searchSlot);
  }

  function applyAndRender() {
    if (!state.datasets) return;
    const cfg = TAB_CONFIG[state.tab];
    const allRows = state.datasets[state.tab];
    const q = String(state.search || '').trim().toLowerCase();

    const filtered = allRows.filter((r) => {
      for (const facet of cfg.facets) {
        const chosen = state.filters[facet.col];
        if (!chosen) continue;
        const val = String(r[facet.col] || '').trim();
        if (facet.emptyLabel && chosen === facet.emptyLabel) {
          if (val !== '') return false;
        } else if (val !== chosen) {
          return false;
        }
      }
      if (q) {
        const hay = cfg.searchCols
          .map((c) => String(r[c] || ''))
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    state.filtered = filtered;

    const withLink = filtered.filter((r) => {
      const u = state.tab === 'publicaciones' ? r.file_url : r.pdf_url;
      return Boolean(safeHref(u));
    }).length;

    if (statusEl) {
      statusEl.textContent = `Mostrando ${fmtInt(filtered.length)} de ${fmtInt(allRows.length)} registros · ${fmtInt(withLink)} con enlace directo HTTPS.`;
    }
    if (exportBtn) {
      exportBtn.disabled = filtered.length === 0;
    }

    if (pushChartState) {
      pushChartState({ tab: state.tab, rows: filtered });
    }

    renderTable();
  }

  function renderTable() {
    if (!tableEl) return;
    const rows = state.filtered;
    const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    if (state.page > totalPages) state.page = totalPages;
    const start = (state.page - 1) * PAGE_SIZE;
    const slice = rows.slice(start, start + PAGE_SIZE);

    if (!rows.length) {
      tableEl.innerHTML = `<div class="alert info">
        No se encontraron documentos para los filtros o términos de búsqueda ingresados.
      </div>`;
      return;
    }

    let headHtml = '';
    let bodyHtml = '';

    if (state.tab === 'biblioteca') {
      headHtml = `<tr>
        <th>Biblioteca</th>
        <th>Subcat.</th>
        <th>Título</th>
        <th>Tema / Sistema DDHH</th>
        <th>País / Año</th>
        <th>Archivo</th>
        <th>Ficha</th>
      </tr>`;
      bodyHtml = slice
        .map((r, idx) => {
          const href = safeHref(r.pdf_url);
          const linkHtml = href
            ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">PDF/Doc ↗</a>`
            : `<span class="badge badge-1-0">Sin archivo</span>`;
          const meta = [r.pais, r.anio].filter(Boolean).join(' · ') || '—';
          return `<tr>
            <td><span class="badge badge-n-1">${escapeHtml(r.biblioteca)}</span></td>
            <td>${escapeHtml(r.subcategoria || '—')}</td>
            <td>${escapeHtml(truncate(r.titulo, 90))}</td>
            <td>${escapeHtml(truncate(r.tema || r.sistema_ddhh || '—', 52))}</td>
            <td>${escapeHtml(meta)}</td>
            <td>${linkHtml}</td>
            <td><button type="button" class="btn-action" data-detail-idx="${start + idx}">Ver detalle</button></td>
          </tr>`;
        })
        .join('');
    } else if (state.tab === 'jurisprudencia') {
      headHtml = `<tr>
        <th>Institución</th>
        <th class="num">Año</th>
        <th>Departamento</th>
        <th>Sala</th>
        <th>Código resolución</th>
        <th>PDF</th>
        <th>Ficha</th>
      </tr>`;
      bodyHtml = slice
        .map((r, idx) => {
          const href = safeHref(r.pdf_url);
          const linkHtml = href
            ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">PDF ↗</a>`
            : `<span class="badge badge-1-0">Sin archivo</span>`;
          return `<tr>
            <td><span class="badge ${r.institucion_code === 'INST_TSJ' ? 'badge-1-1' : 'badge-n-1'}">${escapeHtml(r.institucion_code)}</span></td>
            <td class="num">${escapeHtml(r.anio || 'Sin año')}</td>
            <td>${escapeHtml(r.departamento || '—')}</td>
            <td>${escapeHtml(r.sala || '—')}</td>
            <td><code>${escapeHtml(r.codigo_resolucion || r.archivo_nombre)}</code></td>
            <td>${linkHtml}</td>
            <td><button type="button" class="btn-action" data-detail-idx="${start + idx}">Ver detalle</button></td>
          </tr>`;
        })
        .join('');
    } else if (state.tab === 'publicaciones') {
      headHtml = `<tr>
        <th>Categoría</th>
        <th>Título</th>
        <th class="num">Descargas</th>
        <th>Formato</th>
        <th>Enlace</th>
        <th>Ficha</th>
      </tr>`;
      bodyHtml = slice
        .map((r, idx) => {
          const href = safeHref(r.file_url);
          const linkHtml = href
            ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">Archivo ↗</a>`
            : `<span class="badge badge-1-0">Sin archivo</span>`;
          return `<tr>
            <td><span class="badge badge-n-1">${escapeHtml(r.categoria)}</span></td>
            <td>${escapeHtml(truncate(r.titulo, 92))}</td>
            <td class="num">${fmtInt(toNum(r.descargas) ?? 0)}</td>
            <td><code>${escapeHtml(r.mime_type || 'web')}</code></td>
            <td>${linkHtml}</td>
            <td><button type="button" class="btn-action" data-detail-idx="${start + idx}">Ver detalle</button></td>
          </tr>`;
        })
        .join('');
    } else {
      headHtml = `<tr>
        <th class="num">ID</th>
        <th class="num">Año</th>
        <th>Materia</th>
        <th>Resolución</th>
        <th>Título</th>
        <th>Archivo</th>
        <th>Ficha</th>
      </tr>`;
      bodyHtml = slice
        .map((r, idx) => {
          const href = safeHref(r.pdf_url);
          const linkHtml = href
            ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">PDF/Doc ↗</a>`
            : `<span class="badge badge-1-0">Sin archivo</span>`;
          const anioHtml = r.anio
            ? escapeHtml(r.anio)
            : `<span class="badge badge-1-0">Sin año</span>`;
          return `<tr data-sentencia-id="${escapeHtml(r.id_sentencia)}">
            <td class="num"><code>${escapeHtml(r.id_sentencia)}</code></td>
            <td class="num">${anioHtml}</td>
            <td><span class="badge badge-odcs">${escapeHtml(r.materia)}</span></td>
            <td>${escapeHtml(r.tipo_resolucion)}</td>
            <td>${escapeHtml(truncate(r.titulo, 86))}</td>
            <td>${linkHtml}</td>
            <td><button type="button" class="btn-action" data-detail-idx="${start + idx}" data-sentencia-btn="${escapeHtml(r.id_sentencia)}">Ver detalle</button></td>
          </tr>`;
        })
        .join('');
    }

    tableEl.innerHTML = `
      <div class="ojs-table-wrap">
        <table class="inst-table">
          <thead>${headHtml}</thead>
          <tbody>${bodyHtml}</tbody>
        </table>
      </div>
      <div class="pagination-bar">
        <button type="button" class="btn-action" data-nav="prev" ${state.page <= 1 ? 'disabled' : ''}>← Anterior</button>
        <span>Página ${state.page} de ${totalPages} · ${fmtInt(rows.length)} registros</span>
        <button type="button" class="btn-action" data-nav="next" ${state.page >= totalPages ? 'disabled' : ''}>Siguiente →</button>
      </div>
    `;

    tableEl.querySelectorAll('[data-detail-idx]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.detailIdx);
        const row = state.filtered[i];
        if (row) openDetailDialog(state.tab, row);
      });
    });

    const prevBtn = tableEl.querySelector('[data-nav="prev"]');
    const nextBtn = tableEl.querySelector('[data-nav="next"]');
    if (prevBtn) {
      prevBtn.addEventListener('click', () => {
        state.page -= 1;
        renderTable();
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        state.page += 1;
        renderTable();
      });
    }
  }

  tabButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const nextTab = btn.dataset.repoTab;
      if (!nextTab || nextTab === state.tab) return;
      state.tab = nextTab;
      state.filters = {};
      state.search = '';
      state.page = 1;
      tabButtons.forEach((b) => {
        const active = b.dataset.repoTab === nextTab;
        b.classList.toggle('active', active);
        b.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      buildControls();
      applyAndRender();
    });
  });

  if (exportBtn) {
    exportBtn.addEventListener('click', () => {
      if (!state.datasets || !state.filtered.length) return;
      const cols = state.datasets[state.tab].columns || Object.keys(state.filtered[0]);
      downloadCsv(state.filtered, cols, TAB_CONFIG[state.tab].filename);
    });
  }

  // Initial parallel load of all 4 Tier 2 registries
  Promise.all([
    fetchCsvRaw('datasets/biblioteca_juridica.csv'),
    fetchCsvRaw('datasets/jurisprudencia_tsj_tcp.csv'),
    fetchCsvRaw('datasets/publicaciones_dlp.csv'),
    fetchCsvRaw('datasets/concurso_sentencias.csv'),
  ])
    .then(([biblioteca, jurisprudencia, publicaciones, concurso]) => {
      // Sort publicaciones by descargas desc for best default UX
      const pubSorted = [...publicaciones].sort(
        (a, b) => (toNum(b.descargas) ?? 0) - (toNum(a.descargas) ?? 0)
      );
      pubSorted.columns = publicaciones.columns;

      state.datasets = {
        biblioteca,
        jurisprudencia,
        publicaciones: pubSorted,
        concurso,
      };
      buildControls();
      applyAndRender();
    })
    .catch((err) => {
      if (statusEl) {
        statusEl.textContent = `Error al cargar repositorios documentales: ${err.message}`;
      }
    });
}
