import {
  DEPT_NAMES,
  PALETTE,
  PLOT_STYLE,
  createOjsModule,
  defineChart,
  defineResponsiveWidth,
  defineView,
  escapeHtml,
  fetchCsvRaw,
  fetchJson,
  fmtDec,
  fmtInt,
  fmtPct,
  toNum,
} from './runtime.js';

const rootEl = document.querySelector('#indicadores-root');

if (rootEl) {
  const { main, Plot, Inputs } = createOjsModule();

  defineResponsiveWidth(main, '#indicadores-root', 300, 1180);

  const halfWidth = (width) =>
    width >= 960
      ? Math.max(300, Math.floor((width - 110) / 2))
      : Math.max(280, width - 56);

  const fullWidth = (width) => Math.max(280, Math.min(width - 56, 1120));

  const abbreviateDomainLabel = (raw, compact = false) => {
    let s = String(raw || '').trim();
    if (compact) {
      s = s
        .replace(/^Asambleísta Departamental por Población$/i, 'Asamb. Pobl.')
        .replace(/^Asambleísta Departamental por Territorio$/i, 'Asamb. Terr.')
        .replace(/^Asambleísta Departamental NPIOC$/i, 'Asamb. NPIOC')
        .replace(/^Asambleísta Departamental\s+/i, 'Asamb. ')
        .replace(/^Asambleísta\s+/i, 'Asamb. ');
    } else {
      s = s
        .replace(/^Asambleísta Departamental por Población$/i, 'Asamb. Dept. (Población)')
        .replace(/^Asambleísta Departamental por Territorio$/i, 'Asamb. Dept. (Territorio)')
        .replace(/^Asambleísta Departamental NPIOC$/i, 'Asamb. Dept. (NPIOC)')
        .replace(/^Asambleísta Departamental\s+/i, 'Asamb. Dept. ');
    }
    return s;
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
    compact = false,
    getKey = (d) => d.key,
    getLabel = (d) => d.label
  ) => {
    const initial = items.map((d) => {
      const key = String(getKey(d));
      const full = abbreviateDomainLabel(getLabel(d) || key, compact);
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

  const buildIntegerYearTicks = (rawYears, compact = false) => {
    const unique = [
      ...new Set(rawYears.map((y) => Math.round(Number(y))).filter((y) => Number.isFinite(y))),
    ].sort((a, b) => a - b);
    if (unique.length <= 1) return unique;
    const maxTicks = compact ? 6 : 14;
    if (unique.length <= maxTicks) return unique;
    const step = Math.ceil((unique.length - 1) / (maxTicks - 1));
    const ticks = [];
    for (let i = 0; i < unique.length; i += step) {
      ticks.push(unique[i]);
    }
    const last = unique[unique.length - 1];
    if (ticks[ticks.length - 1] !== last) {
      if (ticks.length >= maxTicks || last - ticks[ticks.length - 1] < step) {
        ticks[ticks.length - 1] = last;
      } else {
        ticks.push(last);
      }
    }
    return ticks;
  };

  const toLabelMap = (rows) =>
    new Map((rows || []).map((r) => [r.code, r.label]));

  main.define('indData', async () => {
    const [
      compJson,
      femSeries,
      huerfanos,
      femSt,
      ley348,
      cwLey348,
      infanticidios,
      acoso,
      trata,
      auditorias,
      eje,
      tcp,
      clsDelitos,
      clsEstados,
      clsCausasMuerte,
      clsEdades,
      clsRelacion,
      clsCausasAcoso,
      clsCargosAutoridad,
      clsCargosTcp,
    ] = await Promise.all([
      fetchJson('computations.json'),
      fetchCsvRaw('datasets/feminicidios_series.csv'),
      fetchCsvRaw('datasets/huerfanos_feminicidio.csv'),
      fetchCsvRaw('datasets/feminicidios_microdatos_st.csv'),
      fetchCsvRaw('datasets/delitos_ley348.csv'),
      fetchCsvRaw('crosswalks/obs_ley348_2013_2025_a_2026.csv'),
      fetchCsvRaw('datasets/infanticidios.csv'),
      fetchCsvRaw('datasets/acoso_politico.csv'),
      fetchCsvRaw('datasets/trata_y_trafico.csv'),
      fetchCsvRaw('datasets/auditorias_juridicas.csv'),
      fetchCsvRaw('datasets/capacitaciones_eje.csv'),
      fetchCsvRaw('datasets/personal_tcp.csv'),
      fetchCsvRaw('classifications/delitos_genero.csv'),
      fetchCsvRaw('classifications/estados_causa_judicial.csv'),
      fetchCsvRaw('classifications/causas_muerte_violenta.csv'),
      fetchCsvRaw('classifications/rangos_etarios.csv'),
      fetchCsvRaw('classifications/relacion_agresor.csv'),
      fetchCsvRaw('classifications/causas_acoso_politico.csv'),
      fetchCsvRaw('classifications/cargos_autoridad_electa.csv'),
      fetchCsvRaw('classifications/cargos_tcp.csv'),
    ]);

    const compBySlug = Object.fromEntries(
      (compJson.computations || []).map((c) => [c.slug, c])
    );

    const labels = {
      delitos: toLabelMap(clsDelitos),
      estados: toLabelMap(clsEstados),
      causasMuerte: toLabelMap(clsCausasMuerte),
      edades: toLabelMap(clsEdades),
      relacion: toLabelMap(clsRelacion),
      causasAcoso: toLabelMap(clsCausasAcoso),
      cargosAutoridad: toLabelMap(clsCargosAutoridad),
      cargosTcp: toLabelMap(clsCargosTcp),
    };

    const cwBySource = new Map(cwLey348.map((r) => [r.source_code, r]));

    return {
      recon: compBySlug.reconciliar_feminicidios_ley348?.rows || [],
      femSeries,
      huerfanos,
      femSt,
      ley348,
      cwBySource,
      infanticidios,
      acoso,
      trata,
      auditorias,
      eje,
      tcp,
      labels,
    };
  });

  // =========================================================================
  // FE05A: Feminicidios — 7 Separated Dimensions
  // =========================================================================
  const FEM_DIMS = [
    { key: 'total_nacional', label: 'Evolución anual' },
    { key: 'departamento', label: 'Por departamento' },
    { key: 'estado_causa', label: 'Por estado del proceso' },
    { key: 'causa_muerte', label: 'Por causa de muerte' },
    { key: 'rango_etario', label: 'Por grupo de edad' },
    { key: 'relacion_agresor', label: 'Por relación con el agresor' },
    { key: 'municipio', label: 'Principales municipios' },
  ];

  defineView(main, 'femDim', '#ind-fem-dim', () =>
    Inputs.select(FEM_DIMS, {
      label: 'Desglose',
      format: (d) => d.label,
      value: FEM_DIMS[0],
    })
  );

  main.define('femAgg', ['indData', 'femDim'], (data, dim) => {
    const rows = data.femSeries.filter((r) => r.dimension === dim.key);
    const years = [...new Set(rows.map((r) => toNum(r.anio)).filter((v) => v !== null))].sort(
      (a, b) => a - b
    );
    const total = rows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);

    if (dim.key === 'total_nacional') {
      const series = rows
        .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) ?? 0 }))
        .sort((a, b) => a.anio - b.anio);
      return { kind: 'line', total, years, rows: series, dim };
    }

    const grouped = new Map();
    for (const r of rows) {
      const qty = toNum(r.cantidad) ?? 0;
      let key;
      let label;
      if (dim.key === 'departamento') {
        key = r.codigo_ine_departamento || r.categoria_canonica;
        label = DEPT_NAMES[r.codigo_ine_departamento] || r.categoria_canonica || r.categoria_raw;
      } else if (dim.key === 'estado_causa') {
        key = r.categoria_canonica || r.categoria_raw;
        label = data.labels.estados.get(key) || r.categoria_raw;
      } else if (dim.key === 'causa_muerte') {
        key = r.categoria_canonica || r.categoria_raw;
        label = data.labels.causasMuerte.get(key) || r.categoria_raw;
      } else if (dim.key === 'rango_etario') {
        key = r.categoria_canonica || r.categoria_raw;
        label = data.labels.edades.get(key) || r.categoria_raw;
      } else if (dim.key === 'relacion_agresor') {
        key = r.categoria_canonica || r.categoria_raw;
        label = data.labels.relacion.get(key) || r.categoria_raw;
      } else {
        key = r.codigo_ine_municipio || `loc:${r.categoria_raw}`;
        const deptName = DEPT_NAMES[r.codigo_ine_departamento];
        const baseName = r.categoria_canonica || r.categoria_raw;
        label = r.codigo_ine_municipio
          ? `${baseName}${deptName ? ` (${deptName})` : ''}`
          : r.categoria_raw;
      }
      const prev = grouped.get(key) || { key, label, valor: 0 };
      prev.valor += qty;
      grouped.set(key, prev);
    }

    let items = [...grouped.values()].filter((d) => d.valor > 0);
    if (dim.key === 'rango_etario') {
      const order = [...data.labels.edades.keys()];
      items.sort((a, b) => {
        const ia = order.indexOf(a.key);
        const ib = order.indexOf(b.key);
        return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib);
      });
    } else {
      items.sort((a, b) => b.valor - a.valor);
      if (dim.key === 'municipio') items = items.slice(0, 15);
    }

    return { kind: 'bar', total, years, rows: items, dim };
  });

  defineChart(
    main,
    'femStatus',
    '#ind-fem-status',
    (agg) => {
      const el = document.createElement('div');
      const span = agg.years.length
        ? `${agg.years[0]}–${agg.years[agg.years.length - 1]}`
        : '—';
      el.textContent = `${agg.dim.label} (${span}): ${fmtInt(agg.total)} casos registrados.`;
      return el;
    },
    ['femAgg']
  );

  defineChart(
    main,
    'femChart',
    '#ind-fem-chart',
    (agg, width) => {
      const w = halfWidth(width);
      if (agg.kind === 'line') {
        const xTicks = buildIntegerYearTicks(agg.rows.map((d) => d.anio), w < 500);
        return Plot.plot({
          width: w,
          height: 290,
          marginTop: 24,
          marginRight: 20,
          marginBottom: 36,
          marginLeft: 50,
          style: PLOT_STYLE,
          x: { label: 'Año', ticks: xTicks, tickFormat: (d) => String(d) },
          y: { label: 'Casos de feminicidio', grid: true, zero: true },
          marks: [
            Plot.areaY(agg.rows, { x: 'anio', y: 'valor', fill: PALETTE.danger, fillOpacity: 0.1 }),
            Plot.lineY(agg.rows, { x: 'anio', y: 'valor', stroke: PALETTE.danger, strokeWidth: 2.5 }),
            Plot.dot(agg.rows, {
              x: 'anio',
              y: 'valor',
              fill: PALETTE.danger,
              stroke: '#fff',
              strokeWidth: 1.2,
              r: 4.5,
              tip: true,
              title: (d) => `Año ${d.anio}: ${fmtInt(d.valor)} feminicidios`,
            }),
            Plot.text(agg.rows, {
              x: 'anio',
              y: 'valor',
              text: (d) => (w >= 500 ? fmtInt(d.valor) : ''),
              dy: -10,
              fontSize: 10.5,
              fill: PALETTE.slate,
            }),
          ],
        });
      }

      const compact = w < 480;
      const marginLeft = compact ? 138 : 216;
      const maxChars = calcMaxChars(marginLeft, compact);
      const items = agg.rows;
      const labelByKey = buildUniqueShortLabels(items, maxChars, compact, (d) => d.key, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.valor), 1);

      return Plot.plot({
        width: w,
        height: Math.max(250, items.length * 26 + 52),
        marginTop: 12,
        marginRight: 58,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Casos acumulados', grid: true, domain: [0, maxVal * 1.18] },
        y: {
          label: null,
          domain: items.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'valor',
            y: 'key',
            fill: PALETTE.danger,
            rx: 3,
            tip: true,
            title: (d) => `${d.label}\nCódigo: ${d.key}\nCasos: ${fmtInt(d.valor)} (${fmtPct((d.valor / agg.total) * 100, 1)})`,
          }),
          Plot.text(items, {
            x: 'valor',
            y: 'key',
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['femAgg', 'width']
  );

  // =========================================================================
  // FE05B: Reconciliation Oficial vs st/v1
  // =========================================================================
  defineChart(
    main,
    'reconStatus',
    '#ind-recon-status',
    (data) => {
      const el = document.createElement('div');
      const totalSt = data.femSt.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const validRows = data.femSt.filter((r) => r.es_registro_cuarentena === 'false');
      const validCases = validRows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const quarRows = data.femSt.filter((r) => r.es_registro_cuarentena === 'true');
      const quarCases = quarRows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      el.textContent = `st/v1: ${fmtInt(data.femSt.length)} filas / ${fmtInt(totalSt)} casos (${fmtInt(validRows.length)} válidas = ${fmtInt(validCases)}; ${fmtInt(quarRows.length)} en cuarentena = ${fmtInt(quarCases)}). Corte st/v1 se detiene a inicios de 2024.`;
      return el;
    },
    ['indData']
  );

  defineChart(
    main,
    'reconChart',
    '#ind-recon-chart',
    (data, width) => {
      const w = halfWidth(width);
      const lines = [];
      const bars = [];
      for (const r of data.recon) {
        const y = toNum(r.anio);
        const nac = toNum(r.fem_dash_nac);
        const dept = toNum(r.fem_dash_dept);
        const stVal = toNum(r.fem_st_validos);
        const stQuar = toNum(r.fem_st_cuarentena);
        if (nac !== null) lines.push({ anio: y, serie: 'Oficial nacional', valor: nac });
        if (dept !== null) lines.push({ anio: y, serie: 'Oficial suma deptos.', valor: dept });
        if (stVal !== null && stVal > 0) bars.push({ anio: y, tipo: 'st/v1 válidos', valor: stVal });
        if (stQuar !== null && stQuar > 0) bars.push({ anio: y, tipo: 'st/v1 cuarentena', valor: stQuar });
      }
      return Plot.plot({
        width: w,
        height: 300,
        marginTop: 22,
        marginRight: 18,
        marginBottom: 38,
        marginLeft: 46,
        style: PLOT_STYLE,
        color: {
          legend: true,
          domain: ['st/v1 válidos', 'st/v1 cuarentena', 'Oficial nacional', 'Oficial suma deptos.'],
          range: ['#aecbfa', PALETTE.danger, PALETTE.dark, PALETTE.primary],
        },
        x: {
          label: 'Año',
          ticks: buildIntegerYearTicks(lines.map((d) => d.anio), w < 440),
          tickFormat: (d) => String(d),
        },
        y: { label: 'Casos', grid: true, zero: true },
        marks: [
          Plot.barY(bars, Plot.stackY({
            x: 'anio',
            y: 'valor',
            fill: 'tipo',
            tip: true,
            title: (d) => `${d.tipo} (${d.anio}): ${fmtInt(d.valor)} casos`,
          })),
          Plot.lineY(lines, {
            x: 'anio',
            y: 'valor',
            stroke: 'serie',
            strokeWidth: 2.2,
            strokeDasharray: (d) => (d.serie === 'Oficial suma deptos.' ? '4,3' : null),
          }),
          Plot.dot(lines, {
            x: 'anio',
            y: 'valor',
            fill: 'serie',
            r: 3,
            tip: true,
            title: (d) => `${d.serie} (${d.anio}): ${fmtInt(d.valor)} casos`,
          }),
        ],
      });
    },
    ['indData', 'width']
  );

  // =========================================================================
  // FE05C: Huérfanos por Feminicidio (3 Strictly Separated Views)
  // =========================================================================
  const HUE_DIMS = [
    { key: 'total_anual', label: 'Evolución Anual (2020–2026 · 559)' },
    { key: 'sexo_acumulado', label: 'Por Sexo Acumulado (2020–Jul 2026 · 536)' },
    { key: 'rango_etario', label: 'Por Rango Etario (Corte 2026 · 67)' },
  ];

  defineView(main, 'hueDim', '#ind-hue-dim', () =>
    Inputs.select(HUE_DIMS, {
      label: 'Corte independiente',
      format: (d) => d.label,
      value: HUE_DIMS[0],
    })
  );

  defineChart(
    main,
    'hueStatus',
    '#ind-hue-status',
    (data, dim) => {
      const el = document.createElement('div');
      const rows = data.huerfanos.filter((r) => r.dimension === dim.key);
      const total = rows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const periodNote =
        dim.key === 'total_anual'
          ? 'Serie anual 2020–2026 (KPI oficial).'
          : dim.key === 'sexo_acumulado'
          ? 'Periodo "2020 - Julio 2026" (anio vacío; 23 casos menos por corte anterior).'
          : 'Solo gestión 2026 (coincide con 67 casos de total_anual 2026).';
      el.textContent = `${dim.label.split(' (')[0]}: ${fmtInt(total)} niñas, niños y adolescentes · ${periodNote}`;
      return el;
    },
    ['indData', 'hueDim']
  );

  defineChart(
    main,
    'hueChart',
    '#ind-hue-chart',
    (data, dim, width) => {
      const w = halfWidth(width);
      const rows = data.huerfanos
        .filter((r) => r.dimension === dim.key)
        .map((r) => ({
          ...r,
          valor: toNum(r.cantidad) ?? 0,
        }));
      const total = rows.reduce((s, r) => s + r.valor, 0) || 1;

      if (dim.key === 'total_anual') {
        rows.sort((a, b) => toNum(a.anio) - toNum(b.anio));
        return Plot.plot({
          width: w,
          height: 270,
          marginTop: 22,
          marginRight: 16,
          marginBottom: 34,
          marginLeft: 46,
          style: PLOT_STYLE,
          x: { label: 'Año', type: 'band' },
          y: { label: 'Huérfanos', grid: true, zero: true },
          marks: [
            Plot.barY(rows, {
              x: 'anio',
              y: 'valor',
              fill: PALETTE.accent,
              rx: 3,
              tip: true,
              title: (d) => `Año ${d.anio}: ${fmtInt(d.valor)} huérfanos`,
            }),
            Plot.text(rows, {
              x: 'anio',
              y: 'valor',
              text: (d) => fmtInt(d.valor),
              dy: -8,
              fontSize: 11,
              fill: PALETTE.dark,
            }),
          ],
        });
      }

      const compact = w < 440;
      if (dim.key === 'sexo_acumulado') {
        const marginLeft = compact ? 92 : 102;
        const maxChars = calcMaxChars(marginLeft, compact);
        const labelByKey = buildUniqueShortLabels(
          rows,
          maxChars,
          compact,
          (d) => d.categoria_canonica || d.categoria_raw,
          (d) => d.categoria_raw
        );
        return Plot.plot({
          width: w,
          height: 260,
          marginTop: 18,
          marginRight: 78,
          marginBottom: 34,
          marginLeft,
          style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
          x: { label: 'Acumulado 2020 – Julio 2026', grid: true, domain: [0, Math.max(...rows.map((r) => r.valor)) * 1.26] },
          y: {
            label: null,
            domain: rows.map((r) => r.categoria_canonica || r.categoria_raw),
            tickFormat: (k) => labelByKey.get(k) || k,
          },
          color: {
            domain: ['SEXO:M', 'SEXO:F', 'SEXO:U'],
            range: [PALETTE.primary, PALETTE.purple, PALETTE.muted],
          },
          marks: [
            Plot.barX(rows, {
              x: 'valor',
              y: (d) => d.categoria_canonica || d.categoria_raw,
              fill: 'categoria_canonica',
              rx: 3,
              tip: true,
              title: (d) => `${d.categoria_raw} (${d.periodo}): ${fmtInt(d.valor)} (${fmtPct((d.valor / total) * 100, 1)})`,
            }),
            Plot.text(rows, {
              x: 'valor',
              y: (d) => d.categoria_canonica || d.categoria_raw,
              text: (d) => `${fmtInt(d.valor)} (${fmtPct((d.valor / total) * 100, 1)})`,
              textAnchor: 'start',
              dx: 6,
              fontSize: compact ? 10 : 11,
              fill: PALETTE.dark,
            }),
          ],
        });
      }

      const marginLeft = compact ? 136 : 162;
      const maxChars = calcMaxChars(marginLeft, compact);
      const labelByKey = buildUniqueShortLabels(
        rows,
        maxChars,
        compact,
        (d) => d.categoria_canonica || d.categoria_raw,
        (d) => d.categoria_raw
      );
      return Plot.plot({
        width: w,
        height: 270,
        marginTop: 14,
        marginRight: 52,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Casos (Corte 2026)', grid: true, domain: [0, Math.max(...rows.map((r) => r.valor)) * 1.2] },
        y: {
          label: null,
          domain: rows.map((r) => r.categoria_canonica || r.categoria_raw),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(rows, {
            x: 'valor',
            y: (d) => d.categoria_canonica || d.categoria_raw,
            fill: PALETTE.cyan,
            rx: 3,
            tip: true,
            title: (d) => `${d.categoria_raw} (2026): ${fmtInt(d.valor)} (${fmtPct((d.valor / total) * 100, 1)})`,
          }),
          Plot.text(rows, {
            x: 'valor',
            y: (d) => d.categoria_canonica || d.categoria_raw,
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['indData', 'hueDim', 'width']
  );

  // =========================================================================
  // FE05D: Explicit st/v1 Quarantine Explorer (21 rows)
  // =========================================================================
  const ST_FILTERS = [
    { key: 'quarantine', label: 'Solo registros en cuarentena (21)' },
    { key: 'valid', label: 'Solo registros válidos (461)' },
    { key: 'all', label: 'Todos los registros st/v1 (482)' },
  ];

  const ST_MOTIVOS = [
    { key: 'all', label: 'Todos los motivos' },
    { key: 'departamento_desplazado_2024', label: 'departamento_desplazado_2024 (13)' },
    { key: 'municipio_numerico_desplazado_2013', label: 'municipio_numerico_desplazado_2013 (7)' },
    { key: 'municipio_no_resuelto_1_0', label: 'municipio_no_resuelto_1_0 (1)' },
  ];

  defineView(main, 'stFilter', '#ind-st-filter', () =>
    Inputs.select(ST_FILTERS, {
      label: 'Estado de calidad st/v1',
      format: (d) => d.label,
      value: ST_FILTERS[0],
    })
  );

  defineView(main, 'stMotivo', '#ind-st-motivo', () =>
    Inputs.select(ST_MOTIVOS, {
      label: 'Motivo de cuarentena',
      format: (d) => d.label,
      value: ST_MOTIVOS[0],
    })
  );

  main.define('stFiltered', ['indData', 'stFilter', 'stMotivo'], (data, filt, mot) => {
    let rows = data.femSt;
    if (filt.key === 'quarantine') {
      rows = rows.filter((r) => r.es_registro_cuarentena === 'true');
    } else if (filt.key === 'valid') {
      rows = rows.filter((r) => r.es_registro_cuarentena === 'false');
    }
    if (mot.key !== 'all') {
      rows = rows.filter((r) => r.motivo_cuarentena === mot.key);
    }
    return rows;
  });

  defineChart(
    main,
    'stStatus',
    '#ind-st-status',
    (rows) => {
      const el = document.createElement('div');
      const totalCases = rows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const qCount = rows.filter((r) => r.es_registro_cuarentena === 'true').length;
      el.textContent = `Mostrando ${fmtInt(rows.length)} filas (${fmtInt(totalCases)} casos ponderados por cantidad) · ${fmtInt(qCount)} filas marcadas en cuarentena 1:0.`;
      return el;
    },
    ['stFiltered']
  );

  defineChart(
    main,
    'stTable',
    '#ind-st-table',
    (rows) => {
      const wrap = document.createElement('div');
      const PAGE_SIZE = 25;
      let page = 1;

      const render = () => {
        const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
        if (page > totalPages) page = totalPages;
        const start = (page - 1) * PAGE_SIZE;
        const slice = rows.slice(start, start + PAGE_SIZE);

        if (!rows.length) {
          wrap.innerHTML =
            '<div class="alert info">No existen registros st/v1 para la combinación de filtros seleccionada.</div>';
          return;
        }

        const bodyHtml = slice
          .map((r) => {
            const isQ = r.es_registro_cuarentena === 'true';
            const badge = isQ
              ? `<span class="badge badge-quarantine">cuarentena</span>`
              : `<span class="badge badge-1-1">válido</span>`;
            const motivoHtml = r.motivo_cuarentena
              ? `<code>${escapeHtml(r.motivo_cuarentena)}</code>`
              : '—';
            return `<tr>
              <td class="num">${escapeHtml(r.anio)}</td>
              <td>${escapeHtml(r.departamento_raw || '—')}</td>
              <td>${escapeHtml(r.municipio_raw || '—')}</td>
              <td>${escapeHtml(r.causa_muerte_raw || '—')}</td>
              <td>${escapeHtml(r.estado_causa_raw || '—')}</td>
              <td class="num">${escapeHtml(r.cantidad)}</td>
              <td>${badge}</td>
              <td>${motivoHtml}</td>
            </tr>`;
          })
          .join('');

        wrap.innerHTML = `
          <div class="ojs-table-wrap">
            <table class="inst-table">
              <thead>
                <tr>
                  <th class="num">Año</th>
                  <th>Depto. crudo</th>
                  <th>Municipio crudo</th>
                  <th>Causa de muerte</th>
                  <th>Estado de causa</th>
                  <th class="num">Cantidad</th>
                  <th>Calidad</th>
                  <th>Motivo cuarentena</th>
                </tr>
              </thead>
              <tbody>${bodyHtml}</tbody>
            </table>
          </div>
          ${
            totalPages > 1
              ? `<div class="pagination-bar">
                  <button type="button" class="btn-action" data-nav="prev" ${page <= 1 ? 'disabled' : ''}>← Anterior</button>
                  <span>Página ${page} de ${totalPages} (${fmtInt(rows.length)} filas)</span>
                  <button type="button" class="btn-action" data-nav="next" ${page >= totalPages ? 'disabled' : ''}>Siguiente →</button>
                </div>`
              : ''
          }
        `;

        const prevBtn = wrap.querySelector('[data-nav="prev"]');
        const nextBtn = wrap.querySelector('[data-nav="next"]');
        if (prevBtn) prevBtn.addEventListener('click', () => { page -= 1; render(); });
        if (nextBtn) nextBtn.addEventListener('click', () => { page += 1; render(); });
      };

      render();
      return wrap;
    },
    ['stFiltered']
  );

  // =========================================================================
  // FE06: Delitos Ley N° 348 (2013–2026)
  // =========================================================================
  const L348_NIVELES = [
    { key: 'nacional', label: 'Nacional (271 filas · 552,222)' },
    { key: 'departamento', label: 'Departamental (2,439 filas · 552,222)' },
  ];

  const L348_DEPTOS = [
    { key: 'all', label: 'Todos los departamentos' },
    ...Object.entries(DEPT_NAMES).map(([code, name]) => ({
      key: code,
      label: name,
    })),
  ];

  const L348_ESQUEMAS = [
    { key: 'armonizado', label: 'Serie completa (2013–2026)' },
    { key: 'ley348_2013_2025', label: 'Periodo 2013–2025' },
    { key: 'ley348_2026', label: 'Año 2026' },
  ];

  defineView(main, 'l348Nivel', '#ind-l348-nivel', () =>
    Inputs.select(L348_NIVELES, {
      label: 'Ámbito',
      format: (d) => d.label,
      value: L348_NIVELES[0],
    })
  );

  defineView(main, 'l348Depto', '#ind-l348-depto', () =>
    Inputs.select(L348_DEPTOS, {
      label: 'Departamento',
      format: (d) => d.label,
      value: L348_DEPTOS[0],
    })
  );

  defineView(main, 'l348Esquema', '#ind-l348-esquema', () =>
    Inputs.select(L348_ESQUEMAS, {
      label: 'Periodo',
      format: (d) => d.label,
      value: L348_ESQUEMAS[0],
    })
  );

  main.define('l348OnlyRepaired', () => false);

  main.define(
    'l348Filtered',
    ['indData', 'l348Nivel', 'l348Depto', 'l348Esquema', 'l348OnlyRepaired'],
    (data, nivel, depto, esq, onlyRep) => {
      let rows = data.ley348.filter((r) => r.nivel_territorial === nivel.key);
      if (nivel.key === 'departamento' && depto.key !== 'all') {
        rows = rows.filter((r) => r.codigo_ine_departamento === depto.key);
      }
      if (esq.key !== 'armonizado') {
        rows = rows.filter((r) => r.esquema_taxonomico === esq.key);
      }
      const repairedInScope = rows.filter((r) => r.fue_reparado === 'true');
      if (onlyRep) {
        rows = repairedInScope;
      }

      const byDelito = new Map();
      const byYear = new Map();
      let total = 0;

      for (const r of rows) {
        const qty = toNum(r.cantidad) ?? 0;
        total += qty;
        const cw = data.cwBySource.get(r.delito_cod);
        const code =
          esq.key === 'armonizado' && cw && cw.target_code
            ? cw.target_code
            : r.delito_cod;
        const card = cw ? cw.cardinality : '1:1';
        const label = data.labels.delitos.get(code) || r.delito_raw;
        const prev = byDelito.get(code) || {
          code,
          label,
          valor: 0,
          isNew2026: false,
          isGroupedN1: false,
          card,
        };
        prev.valor += qty;
        byDelito.set(code, prev);

        const y = toNum(r.anio);
        byYear.set(y, (byYear.get(y) || 0) + qty);
      }

      const delitos = [...byDelito.values()].sort((a, b) => b.valor - a.valor);
      const trend = [...byYear.entries()]
        .map(([anio, valor]) => ({ anio, valor }))
        .sort((a, b) => a.anio - b.anio);

      const allRepairedGlobal = data.ley348.filter((r) => r.fue_reparado === 'true');

      return {
        rows,
        total,
        delitos,
        trend,
        repairedInScope,
        allRepairedGlobal,
        onlyRep,
        nivel,
        depto,
        esq,
      };
    }
  );

  defineChart(
    main,
    'l348Status',
    '#ind-l348-status',
    (res) => {
      const deptoSel = document.querySelector('#ind-l348-depto select');
      if (deptoSel) {
        const isNac = res.nivel.key === 'nacional';
        deptoSel.disabled = isNac;
        deptoSel.title = isNac
          ? 'Seleccione ámbito departamental para elegir un departamento'
          : '';
      }
      const el = document.createElement('div');
      const scopeTxt =
        res.nivel.key === 'nacional'
          ? 'Nivel nacional'
          : res.depto.key === 'all'
          ? 'Todos los departamentos'
          : DEPT_NAMES[res.depto.key];
      el.textContent = `${scopeTxt} · ${res.esq.label}: ${fmtInt(res.total)} denuncias en ${res.delitos.length} delitos.`;
      return el;
    },
    ['l348Filtered']
  );

  defineChart(
    main,
    'l348RepairedBox',
    '#ind-l348-repaired-box',
    (res) => {
      const wrap = document.createElement('div');
      wrap.className = 'ind-repaired-box';
      if (!res.onlyRep) {
        wrap.innerHTML = `<div class="alert ok">
          <span class="badge badge-repaired">3 filas reparadas auditadas</span>
          En <code>nivel_territorial = nacional</code> se corrigieron 3 celdas discordantes con la suma departamental:
          <strong>2015 Abuso deshonesto (43)</strong>, <strong>2019 Violencia Patrimonial (16)</strong> y
          <strong>2020 Violación (1,283)</strong>. Active el interruptor para inspeccionarlas en detalle.
        </div>`;
        return wrap;
      }

      if (!res.rows.length) {
        wrap.innerHTML = `<div class="alert warn">
          Las 3 filas con <code>fue_reparado = true</code> corresponden exclusivamente a
          <code>nivel_territorial = nacional</code> (esquema 2013–2025). Cambie el nivel a
          <strong>Nacional</strong> y el esquema a <strong>Armonizado</strong> o <strong>2013–2025</strong> para verlas.
        </div>`;
        return wrap;
      }

      const trs = res.rows
        .map(
          (r) => `<tr>
            <td class="num">${escapeHtml(r.anio)}</td>
            <td>${escapeHtml(r.nivel_territorial)}</td>
            <td><code>${escapeHtml(r.delito_cod)}</code></td>
            <td>${escapeHtml(r.delito_raw)}</td>
            <td class="num"><strong>${fmtInt(toNum(r.cantidad))}</strong></td>
            <td><span class="badge badge-repaired">fue_reparado = true</span></td>
            <td><code>${escapeHtml(r.fuente_origen)}</code></td>
          </tr>`
        )
        .join('');

      wrap.innerHTML = `<div class="ojs-table-wrap">
        <table class="inst-table">
          <thead>
            <tr>
              <th class="num">Año</th>
              <th>Nivel</th>
              <th>Código delito</th>
              <th>Etiqueta fuente</th>
              <th class="num">Cantidad reparada</th>
              <th>Estado</th>
              <th>Fuente</th>
            </tr>
          </thead>
          <tbody>${trs}</tbody>
        </table>
      </div>`;
      return wrap;
    },
    ['l348Filtered']
  );

  defineChart(
    main,
    'l348Bar',
    '#ind-l348-bar',
    (res, width) => {
      const w = halfWidth(width);
      if (!res.delitos.length) {
        const p = document.createElement('p');
        p.className = 'ojs-status';
        p.textContent = 'Sin filas para graficar bajo los filtros activos.';
        return p;
      }
      const compact = w < 440;
      const marginLeft = compact ? 136 : 198;
      const maxChars = calcMaxChars(marginLeft, compact);
      const top = res.delitos.slice(0, 14).map((d) => ({
        ...d,
        fullLabel: `${d.label}${d.isNew2026 ? ' [1:0]' : d.isGroupedN1 ? ' [N:1]' : ''}`,
      }));
      const labelByKey = buildUniqueShortLabels(top, maxChars, compact, (d) => d.code, (d) => d.fullLabel);
      const maxVal = Math.max(...top.map((d) => d.valor), 1);
      return Plot.plot({
        width: w,
        height: Math.max(260, top.length * 24 + 48),
        marginTop: 10,
        marginRight: 64,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Denuncias', grid: true, domain: [0, maxVal * 1.22] },
        y: {
          label: null,
          domain: top.map((d) => d.code),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(top, {
            x: 'valor',
            y: 'code',
            fill: (d) =>
              d.isNew2026 ? PALETTE.accent : d.isGroupedN1 ? PALETTE.purple : PALETTE.primary,
            rx: 3,
            tip: true,
            title: (d) =>
              `${d.label}\nCódigo: ${d.code}\nDenuncias: ${fmtInt(d.valor)} (${fmtPct((d.valor / (res.total || 1)) * 100, 2)})`,
          }),
          Plot.text(top, {
            x: 'valor',
            y: 'code',
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 5,
            fontSize: compact ? 10 : 10.5,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['l348Filtered', 'width']
  );

  defineChart(
    main,
    'l348Trend',
    '#ind-l348-trend',
    (res, width) => {
      const w = halfWidth(width);
      if (!res.trend.length) {
        const p = document.createElement('p');
        p.className = 'ojs-status';
        p.textContent = 'Sin serie anual para los filtros activos.';
        return p;
      }
      const has2026 = res.trend.some((d) => d.anio === 2026) && res.trend.length > 1;
      return Plot.plot({
        width: w,
        height: 310,
        marginTop: 22,
        marginRight: 18,
        marginBottom: 36,
        marginLeft: 58,
        style: PLOT_STYLE,
        x: {
          label: 'Año',
          ticks: buildIntegerYearTicks(res.trend.map((d) => d.anio), w < 440),
          tickFormat: (d) => String(d),
        },
        y: { label: 'Denuncias', grid: true, zero: true },
        marks: [
          ...(has2026
            ? [
                Plot.ruleX([2026], {
                  stroke: PALETTE.accent,
                  strokeDasharray: '4,3',
                  strokeWidth: 1.5,
                }),
              ]
            : []),
          res.trend.length === 1
            ? Plot.barY(res.trend, {
                x: 'anio',
                y: 'valor',
                fill: PALETTE.primary,
                tip: true,
                title: (d) => `Año ${d.anio}: ${fmtInt(d.valor)} denuncias`,
              })
            : Plot.lineY(res.trend, {
                x: 'anio',
                y: 'valor',
                stroke: PALETTE.primary,
                strokeWidth: 2.5,
              }),
          Plot.dot(res.trend, {
            x: 'anio',
            y: 'valor',
            fill: (d) => (d.anio === 2026 ? PALETTE.accent : PALETTE.primary),
            stroke: '#fff',
            strokeWidth: 1.2,
            r: 4.5,
            tip: true,
            title: (d) =>
              `Año ${d.anio}: ${fmtInt(d.valor)} denuncias${d.anio === 2026 ? '\n(Esquema ampliado a 24 delitos)' : ''}`,
          }),
        ],
      });
    },
    ['l348Filtered', 'width']
  );

  // =========================================================================
  // FE07.1: Infanticidios (7 dimensions including sexual violence subset)
  // =========================================================================
  const INF_DIMS = [
    { key: 'total_nacional', label: 'Serie Nacional (2014–2026 · 574)' },
    { key: 'departamento', label: 'Por Departamento (2014–2026 · 567)' },
    { key: 'estado_causa', label: 'Por Estado de Causa (2014–2026 · 561)' },
    { key: 'causa_muerte', label: 'Por Causa de Muerte (2024–2026 · 83)' },
    { key: 'rango_etario', label: 'Por Rango Etario (2024–2026 · 83)' },
    { key: 'relacion_agresor', label: 'Por Relación con Agresor (2024–2026 · 83)' },
    { key: 'signos_violencia_sexual_dept', label: 'Subconjunto: Signos Violencia Sexual (2025–2026 · 6)' },
  ];

  defineView(main, 'infDim', '#ind-inf-dim', () =>
    Inputs.select(INF_DIMS, {
      label: 'Dimensión',
      format: (d) => d.label,
      value: INF_DIMS[0],
    })
  );

  defineChart(
    main,
    'infStatus',
    '#ind-inf-status',
    (data, dim) => {
      const el = document.createElement('div');
      const rows = data.infanticidios.filter((r) => r.dimension === dim.key);
      const total = rows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      el.textContent = `${dim.label}: ${fmtInt(total)} casos registrados.`;
      return el;
    },
    ['indData', 'infDim']
  );

  defineChart(
    main,
    'infChart',
    '#ind-inf-chart',
    (data, dim, width) => {
      const w = halfWidth(width);
      const rows = data.infanticidios.filter((r) => r.dimension === dim.key);

      if (dim.key === 'total_nacional') {
        const series = rows
          .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) ?? 0 }))
          .sort((a, b) => a.anio - b.anio);
        return Plot.plot({
          width: w,
          height: 280,
          marginTop: 22,
          marginRight: 16,
          marginBottom: 34,
          marginLeft: 46,
          style: PLOT_STYLE,
          x: {
            label: 'Año',
            ticks: buildIntegerYearTicks(series.map((d) => d.anio), w < 440),
            tickFormat: (d) => String(d),
          },
          y: { label: 'Infanticidios', grid: true, zero: true },
          marks: [
            Plot.lineY(series, { x: 'anio', y: 'valor', stroke: PALETTE.purple, strokeWidth: 2.4 }),
            Plot.dot(series, {
              x: 'anio',
              y: 'valor',
              fill: PALETTE.purple,
              r: 4,
              tip: true,
              title: (d) => `Año ${d.anio}: ${fmtInt(d.valor)} infanticidios`,
            }),
          ],
        });
      }

      const grouped = new Map();
      for (const r of rows) {
        const qty = toNum(r.cantidad) ?? 0;
        let key;
        let label;
        if (dim.key === 'departamento' || dim.key === 'signos_violencia_sexual_dept') {
          key = r.codigo_ine_departamento || r.categoria_canonica;
          label = DEPT_NAMES[r.codigo_ine_departamento] || r.categoria_raw;
        } else if (dim.key === 'estado_causa') {
          key = r.categoria_canonica;
          label = data.labels.estados.get(key) || r.categoria_raw;
        } else if (dim.key === 'causa_muerte') {
          key = r.categoria_canonica;
          label = data.labels.causasMuerte.get(key) || r.categoria_raw;
        } else if (dim.key === 'rango_etario') {
          key = r.categoria_canonica;
          label = data.labels.edades.get(key) || r.categoria_raw;
        } else {
          key = r.categoria_canonica;
          label = data.labels.relacion.get(key) || r.categoria_raw;
        }
        const prev = grouped.get(key) || { key, label, valor: 0 };
        prev.valor += qty;
        grouped.set(key, prev);
      }

      const compact = w < 440;
      const marginLeft = compact ? 134 : 186;
      const maxChars = calcMaxChars(marginLeft, compact);
      const items = [...grouped.values()].filter((d) => d.valor > 0).sort((a, b) => b.valor - a.valor);
      const labelByKey = buildUniqueShortLabels(items, maxChars, compact, (d) => d.key, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.valor), 1);

      return Plot.plot({
        width: w,
        height: Math.max(240, items.length * 26 + 48),
        marginTop: 12,
        marginRight: 48,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Casos', grid: true, domain: [0, maxVal * 1.22] },
        y: {
          label: null,
          domain: items.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'valor',
            y: 'key',
            fill: dim.key === 'signos_violencia_sexual_dept' ? PALETTE.danger : PALETTE.purple,
            rx: 3,
            tip: true,
            title: (d) => `${d.label}: ${fmtInt(d.valor)} casos`,
          }),
          Plot.text(items, {
            x: 'valor',
            y: 'key',
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['indData', 'infDim', 'width']
  );

  // =========================================================================
  // FE07.2: Acoso y Violencia Política (Source + Scoped Dimension)
  // =========================================================================
  const ACOSO_SOURCES = [
    { key: 'ACOBOL', label: 'ACOBOL (2018–2024)', dims: ['total_anual', 'departamento', 'causa_acoso', 'estado_causa'] },
    { key: 'OEP', label: 'OEP (2016–2024)', dims: ['total_anual', 'departamento', 'cargo_denunciante'] },
    { key: 'Ministerio Público', label: 'Ministerio Público (2025–2026)', dims: ['departamento'] },
  ];

  const ACOSO_DIM_LABELS = {
    total_anual: 'Serie anual (total_anual)',
    departamento: 'Por departamento',
    causa_acoso: 'Por causa de acoso (2022–2024)',
    estado_causa: 'Por vía / estado (2022–2023)',
    cargo_denunciante: 'Por cargo de denunciante (2018–2024)',
  };

  defineView(main, 'acosoFuente', '#ind-acoso-fuente', () =>
    Inputs.select(ACOSO_SOURCES, {
      label: 'Fuente institucional',
      format: (d) => d.label,
      value: ACOSO_SOURCES[0],
    })
  );

  defineView(
    main,
    'acosoDim',
    '#ind-acoso-dim',
    (src) =>
      Inputs.select(src.dims, {
        label: 'Dimensión válida',
        format: (d) => ACOSO_DIM_LABELS[d] || d,
        value: src.dims[0],
      }),
    ['acosoFuente']
  );

  defineChart(
    main,
    'acosoStatus',
    '#ind-acoso-status',
    (data, src, dim) => {
      const el = document.createElement('div');
      const rows = data.acoso.filter(
        (r) => r.fuente_institucional === src.key && r.dimension === dim
      );
      const total = rows.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const years = [...new Set(rows.map((r) => toNum(r.anio)))].sort((a, b) => a - b);
      el.textContent = `${src.key} · ${ACOSO_DIM_LABELS[dim] || dim} (${years[0]}–${years[years.length - 1]}): ${fmtInt(total)} denuncias (fuente aislada, sin suma entre registros).`;
      return el;
    },
    ['indData', 'acosoFuente', 'acosoDim']
  );

  defineChart(
    main,
    'acosoChart',
    '#ind-acoso-chart',
    (data, src, dim, width) => {
      const w = halfWidth(width);
      const rows = data.acoso.filter(
        (r) => r.fuente_institucional === src.key && r.dimension === dim
      );

      if (dim === 'total_anual') {
        const series = rows
          .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) ?? 0 }))
          .sort((a, b) => a.anio - b.anio);
        const xTicks =
          w < 420
            ? buildIntegerYearTicks(
                series.map((d) => d.anio),
                true
              ).map(String)
            : undefined;
        return Plot.plot({
          width: w,
          height: 270,
          marginTop: 20,
          marginRight: 16,
          marginBottom: 34,
          marginLeft: 46,
          style: PLOT_STYLE,
          x: { label: 'Año', type: 'band', ...(xTicks ? { ticks: xTicks } : {}) },
          y: { label: 'Denuncias', grid: true, zero: true },
          marks: [
            Plot.barY(series, {
              x: (d) => String(d.anio),
              y: 'valor',
              fill: src.key === 'ACOBOL' ? PALETTE.cyan : PALETTE.green,
              rx: 3,
              tip: true,
              title: (d) => `${src.key} (${d.anio}): ${fmtInt(d.valor)} denuncias`,
            }),
            Plot.text(series, {
              x: (d) => String(d.anio),
              y: 'valor',
              text: (d) => fmtInt(d.valor),
              dy: -8,
              fontSize: 10.5,
              fill: PALETTE.dark,
            }),
          ],
        });
      }

      const grouped = new Map();
      for (const r of rows) {
        const qty = toNum(r.cantidad) ?? 0;
        let key;
        let label;
        if (dim === 'departamento') {
          key = r.codigo_ine_departamento;
          label = DEPT_NAMES[key] || r.categoria_raw;
        } else if (dim === 'causa_acoso') {
          key = r.categoria_canonica;
          label = data.labels.causasAcoso.get(key) || r.categoria_raw;
        } else if (dim === 'estado_causa') {
          key = r.categoria_canonica;
          label = data.labels.estados.get(key) || r.categoria_raw;
        } else {
          key = r.categoria_canonica;
          label = data.labels.cargosAutoridad.get(key) || r.categoria_raw;
        }
        const prev = grouped.get(key) || { key, label, valor: 0 };
        prev.valor += qty;
        grouped.set(key, prev);
      }

      const compact = w < 440;
      const marginLeft = compact ? 136 : 212;
      const maxChars = calcMaxChars(marginLeft, compact);
      const items = [...grouped.values()]
        .filter((d) => d.valor > 0)
        .sort((a, b) => b.valor - a.valor)
        .slice(0, 12);
      const labelByKey = buildUniqueShortLabels(items, maxChars, compact, (d) => d.key, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.valor), 1);

      return Plot.plot({
        width: w,
        height: Math.max(240, items.length * 25 + 48),
        marginTop: 12,
        marginRight: 48,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Denuncias', grid: true, domain: [0, maxVal * 1.22] },
        y: {
          label: null,
          domain: items.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'valor',
            y: 'key',
            fill:
              src.key === 'ACOBOL'
                ? PALETTE.cyan
                : src.key === 'OEP'
                ? PALETTE.green
                : PALETTE.primary,
            rx: 3,
            tip: true,
            title: (d) => `${d.label}\nCódigo: ${d.key}\nDenuncias: ${fmtInt(d.valor)}`,
          }),
          Plot.text(items, {
            x: 'valor',
            y: 'key',
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 10.5,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['indData', 'acosoFuente', 'acosoDim', 'width']
  );

  // =========================================================================
  // FE07.3: Trata y Tráfico Ley N° 263 (2026)
  // =========================================================================
  defineView(main, 'trataView', '#ind-trata-view', () =>
    Inputs.select(
      [
        { key: 'delito', label: 'Por delito' },
        { key: 'departamento', label: 'Por departamento' },
      ],
      { label: 'Vista', format: (d) => d.label }
    )
  );

  defineChart(
    main,
    'trataStatus',
    '#ind-trata-status',
    (data, view) => {
      const el = document.createElement('div');
      const total = data.trata.reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      el.textContent = `Total 2026: ${fmtInt(total)} casos · ${view.label}.`;
      return el;
    },
    ['indData', 'trataView']
  );

  defineChart(
    main,
    'trataChart',
    '#ind-trata-chart',
    (data, view, width) => {
      const w = halfWidth(width);
      const grouped = new Map();
      for (const r of data.trata) {
        const qty = toNum(r.cantidad) ?? 0;
        const key = view.key === 'delito' ? r.delito_cod : r.codigo_ine_departamento;
        const label =
          view.key === 'delito'
            ? data.labels.delitos.get(r.delito_cod) || r.delito_raw
            : DEPT_NAMES[r.codigo_ine_departamento] || r.departamento_raw;
        const prev = grouped.get(key) || { key, label, valor: 0 };
        prev.valor += qty;
        grouped.set(key, prev);
      }
      const compact = w < 440;
      const marginLeft = compact ? 136 : 190;
      const maxChars = calcMaxChars(marginLeft, compact);
      const items = [...grouped.values()].sort((a, b) => b.valor - a.valor);
      const labelByKey = buildUniqueShortLabels(items, maxChars, compact, (d) => d.key, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.valor), 1);

      return Plot.plot({
        width: w,
        height: Math.max(240, items.length * 28 + 48),
        marginTop: 12,
        marginRight: 52,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Casos (2026)', grid: true, domain: [0, maxVal * 1.2] },
        y: {
          label: null,
          domain: items.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'valor',
            y: 'key',
            fill: PALETTE.accent,
            rx: 2,
            tip: true,
            title: (d) => `${d.label}: ${fmtInt(d.valor)} casos`,
          }),
          Plot.text(items, {
            x: 'valor',
            y: 'key',
            text: (d) => fmtInt(d.valor),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['indData', 'trataView', 'width']
  );

  const AUD_METRICS = [
    { key: 'actuaciones_realizadas', label: 'Actuaciones realizadas' },
    { key: 'servidores_resp_disciplinaria', label: 'Responsabilidad disciplinaria' },
    { key: 'servidores_resp_penal', label: 'Responsabilidad penal' },
  ];

  defineView(main, 'audMetric', '#ind-aud-metric', () =>
    Inputs.select(AUD_METRICS, {
      label: 'Indicador',
      format: (d) => d.label,
      value: AUD_METRICS[0],
    })
  );

  defineChart(
    main,
    'audStatus',
    '#ind-aud-status',
    (data, metric) => {
      const el = document.createElement('div');
      const deptSum = data.auditorias
        .filter((r) => r.nivel_territorial === 'departamento')
        .reduce((s, r) => s + (toNum(r[metric.key]) ?? 0), 0);
      const nacSum = data.auditorias
        .filter((r) => r.nivel_territorial === 'nacional')
        .reduce((s, r) => s + (toNum(r[metric.key]) ?? 0), 0);
      el.textContent = `Total 2021: ${fmtInt(deptSum + nacSum)} (${fmtInt(deptSum)} en departamentos y ${fmtInt(nacSum)} en Oficina Nacional).`;
      return el;
    },
    ['indData', 'audMetric']
  );

  defineChart(
    main,
    'audNacCard',
    '#ind-aud-nac-card',
    (data) => {
      const div = document.createElement('div');
      div.className = 'ind-nac-callout';
      const nacRows = data.auditorias.filter((r) => r.nivel_territorial === 'nacional');
      const act = nacRows.reduce((s, r) => s + (toNum(r.actuaciones_realizadas) ?? 0), 0);
      const disc = nacRows.reduce((s, r) => s + (toNum(r.servidores_resp_disciplinaria) ?? 0), 0);
      const pen = nacRows.reduce((s, r) => s + (toNum(r.servidores_resp_penal) ?? 0), 0);
      div.innerHTML = `<span class="badge badge-accent">Oficina Nacional</span>
        <span><strong>${fmtInt(act)}</strong> actuación · <strong>${fmtInt(disc)}</strong> resp. disciplinaria · <strong>${fmtInt(pen)}</strong> resp. penal</span>`;
      return div;
    },
    ['indData']
  );

  defineChart(
    main,
    'audChart',
    '#ind-aud-chart',
    (data, metric, width) => {
      const w = halfWidth(width);
      const deptRows = data.auditorias
        .filter((r) => r.nivel_territorial === 'departamento')
        .map((r) => ({
          departamento: DEPT_NAMES[r.codigo_ine_departamento] || r.territorio_raw,
          tipo:
            r.tipo_actuacion === 'auditoria_juridica'
              ? 'Auditoría jurídica'
              : 'Control y fiscalización',
          valor: toNum(r[metric.key]) ?? 0,
        }));

      const deptTotals = new Map();
      for (const r of deptRows) {
        deptTotals.set(r.departamento, (deptTotals.get(r.departamento) || 0) + r.valor);
      }
      const order = [...deptTotals.entries()]
        .sort((a, b) => b[1] - a[1])
        .map(([d]) => d);
      const maxVal = Math.max(...deptTotals.values(), 1);

      return Plot.plot({
        width: w,
        height: 280,
        marginTop: 12,
        marginRight: 42,
        marginBottom: 34,
        marginLeft: 96,
        style: PLOT_STYLE,
        color: {
          legend: true,
          domain: ['Auditoría jurídica', 'Control y fiscalización'],
          range: [PALETTE.primary, PALETTE.cyan],
        },
        x: { label: '9 departamentos (excluye Oficina Nacional)', grid: true, domain: [0, maxVal * 1.18] },
        y: { label: null, domain: order },
        marks: [
          Plot.barX(
            deptRows,
            Plot.stackX({
              x: 'valor',
              y: 'departamento',
              fill: 'tipo',
              rx: 2,
              tip: true,
              title: (d) => `${d.departamento} · ${d.tipo}: ${fmtInt(d.valor)}`,
            })
          ),
        ],
      });
    },
    ['indData', 'audMetric', 'width']
  );

  // =========================================================================
  // FE07.5: Capacitaciones EJE (2016–2021) — Coverage Rate
  // =========================================================================
  defineView(main, 'ejeView', '#ind-eje-view', () =>
    Inputs.select(
      [
        { key: 'anual', label: 'Evolución anual y tasa de cobertura %' },
        { key: 'cargo', label: 'Desglose acumulado por cargo judicial' },
      ],
      { label: 'Vista', format: (d) => d.label }
    )
  );

  main.define('ejeComputed', ['indData'], (data) => {
    const capRows = data.eje.filter((r) => r.dimension === 'personal_capacitado');
    const funRows = data.eje.filter((r) => r.dimension === 'personal_en_funciones');

    const byYear = new Map();
    const byCargo = new Map();
    for (const r of capRows) {
      const y = toNum(r.anio);
      const v = toNum(r.cantidad) ?? 0;
      const ys = byYear.get(y) || { anio: y, cap: 0, fun: 0 };
      ys.cap += v;
      byYear.set(y, ys);

      const cs = byCargo.get(r.cargo_judicial_cod) || {
        code: r.cargo_judicial_cod,
        label: r.cargo_judicial_raw,
        cap: 0,
        fun: 0,
      };
      cs.cap += v;
      byCargo.set(r.cargo_judicial_cod, cs);
    }
    for (const r of funRows) {
      const y = toNum(r.anio);
      const v = toNum(r.cantidad) ?? 0;
      const ys = byYear.get(y) || { anio: y, cap: 0, fun: 0 };
      ys.fun += v;
      byYear.set(y, ys);

      const cs = byCargo.get(r.cargo_judicial_cod) || {
        code: r.cargo_judicial_cod,
        label: r.cargo_judicial_raw,
        cap: 0,
        fun: 0,
      };
      cs.fun += v;
      byCargo.set(r.cargo_judicial_cod, cs);
    }

    const anual = [...byYear.values()]
      .sort((a, b) => a.anio - b.anio)
      .map((d) => ({ ...d, tasa: d.fun > 0 ? (d.cap / d.fun) * 100 : 0 }));
    const cargos = [...byCargo.values()]
      .sort((a, b) => b.cap - a.cap)
      .map((d) => ({ ...d, tasa: d.fun > 0 ? (d.cap / d.fun) * 100 : 0 }));
    return { anual, cargos };
  });

  defineChart(
    main,
    'ejeStatus',
    '#ind-eje-status',
    (ejeC) => {
      const el = document.createElement('div');
      const totalCap = ejeC.anual.reduce((s, d) => s + d.cap, 0);
      const peak = ejeC.anual.reduce((b, d) => (d.cap > b.cap ? d : b), ejeC.anual[0]);
      el.textContent = `Total capacitados 2016–2021: ${fmtInt(totalCap)} · Pico en ${peak.anio}: ${fmtInt(peak.cap)}/${fmtInt(peak.fun)} (${fmtPct(peak.tasa, 2)} cobertura sobre suma por cargos; +10 Vocales vs wdtable_29).`;
      return el;
    },
    ['ejeComputed']
  );

  defineChart(
    main,
    'ejeChart',
    '#ind-eje-chart',
    (ejeC, view, width) => {
      const w = halfWidth(width);
      if (view.key === 'anual') {
        return Plot.plot({
          width: w,
          height: 270,
          marginTop: 24,
          marginRight: 18,
          marginBottom: 34,
          marginLeft: 50,
          style: PLOT_STYLE,
          x: { label: 'Año', type: 'band' },
          y: { label: 'Tasa de cobertura (%)', grid: true, zero: true, domain: [0, 48] },
          marks: [
            Plot.barY(ejeC.anual, {
              x: (d) => String(d.anio),
              y: 'tasa',
              fill: PALETTE.green,
              rx: 3,
              tip: true,
              title: (d) =>
                `Año ${d.anio}\nCapacitados: ${fmtInt(d.cap)}\nEn funciones: ${fmtInt(d.fun)}\nCobertura: ${fmtPct(d.tasa, 2)}`,
            }),
            Plot.text(ejeC.anual, {
              x: (d) => String(d.anio),
              y: 'tasa',
              text: (d) => `${fmtPct(d.tasa, 1)} (${fmtInt(d.cap)})`,
              dy: -8,
              fontSize: 10,
              fill: PALETTE.dark,
            }),
          ],
        });
      }

      const compact = w < 440;
      const marginLeft = compact ? 134 : 180;
      const maxChars = calcMaxChars(marginLeft, compact);
      const items = ejeC.cargos;
      const labelByKey = buildUniqueShortLabels(items, maxChars, compact, (d) => d.code, (d) => d.label);
      const maxVal = Math.max(...items.map((d) => d.cap), 1);
      return Plot.plot({
        width: w,
        height: 250,
        marginTop: 14,
        marginRight: compact ? 68 : 78,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Personal capacitado (2016–2021)', grid: true, domain: [0, maxVal * 1.25] },
        y: {
          label: null,
          domain: items.map((d) => d.code),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(items, {
            x: 'cap',
            y: 'code',
            fill: PALETTE.green,
            rx: 3,
            tip: true,
            title: (d) =>
              `${d.label}\nCapacitados: ${fmtInt(d.cap)}\nCobertura anual prom.: ${fmtPct(d.tasa, 2)}`,
          }),
          Plot.text(items, {
            x: 'cap',
            y: 'code',
            text: (d) => `${fmtInt(d.cap)} (${fmtPct(d.tasa, 1)})`,
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 9.5 : 10.5,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['ejeComputed', 'ejeView', 'width']
  );

  // =========================================================================
  // FE07.6: Personal TCP (2022) — Gender Parity Diverging Bar
  // =========================================================================
  defineChart(
    main,
    'tcpStatus',
    '#ind-tcp-status',
    (data) => {
      const el = document.createElement('div');
      const f = data.tcp
        .filter((r) => r.sexo_cod === 'SEXO:F')
        .reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const m = data.tcp
        .filter((r) => r.sexo_cod === 'SEXO:M')
        .reduce((s, r) => s + (toNum(r.cantidad) ?? 0), 0);
      const tot = f + m;
      el.textContent = `14 cargos TCP (2022) · Total: ${fmtInt(tot)} personas · Mujeres: ${fmtInt(f)} (${fmtPct((f / tot) * 100, 2)}) · Varones: ${fmtInt(m)} (${fmtPct((m / tot) * 100, 2)}).`;
      return el;
    },
    ['indData']
  );

  defineChart(
    main,
    'tcpChart',
    '#ind-tcp-chart',
    (data, width) => {
      const w = halfWidth(width);
      const compact = w < 440;
      const marginLeft = compact ? 132 : 176;
      const maxChars = calcMaxChars(marginLeft, compact);
      const totalsByCode = new Map();
      const labelMetaByCode = new Map();
      const rows = data.tcp.map((r) => {
        const code = r.cargo_tcp_cod;
        const label = data.labels.cargosTcp.get(code) || r.cargo_tcp_raw;
        const qty = toNum(r.cantidad) ?? 0;
        totalsByCode.set(code, (totalsByCode.get(code) || 0) + qty);
        labelMetaByCode.set(code, { key: code, label });
        return {
          code,
          cargo: label,
          sexo: r.sexo_cod === 'SEXO:F' ? 'Mujeres (SEXO:F)' : 'Varones (SEXO:M)',
          cantidad: qty,
          signed: r.sexo_cod === 'SEXO:F' ? -qty : qty,
        };
      });

      const orderedItems = [...totalsByCode.entries()]
        .sort((a, b) => b[1] - a[1])
        .map(([code]) => labelMetaByCode.get(code));
      const labelByKey = buildUniqueShortLabels(
        orderedItems,
        maxChars,
        compact,
        (d) => d.key,
        (d) => d.label
      );
      const maxAbs = Math.max(...rows.map((r) => r.cantidad), 1);

      return Plot.plot({
        width: w,
        height: 360,
        marginTop: 14,
        marginRight: 24,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        color: {
          legend: true,
          domain: ['Mujeres (SEXO:F)', 'Varones (SEXO:M)'],
          range: [PALETTE.purple, PALETTE.primary],
        },
        x: {
          label: '← Mujeres | Varones →',
          grid: true,
          domain: [-maxAbs * 1.15, maxAbs * 1.15],
          tickFormat: (d) => String(Math.abs(d)),
        },
        y: {
          label: null,
          domain: orderedItems.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.ruleX([0], { stroke: PALETTE.slate, strokeWidth: 1.2 }),
          Plot.barX(rows, {
            x: 'signed',
            y: 'code',
            fill: 'sexo',
            rx: 2,
            tip: true,
            title: (d) => `${d.cargo}\n${d.sexo}: ${fmtInt(d.cantidad)}`,
          }),
        ],
      });
    },
    ['indData', 'width']
  );
}
