import boliviaDeptosRaw from '../data/bolivia-deptos.json';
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
  getBaseUrl,
  rewindForD3Geo,
  safeHref,
  splitSafeUrls,
  toNum,
} from './runtime.js';

const rootEl = document.querySelector('#territorio-root');

if (rootEl) {
  const boliviaDeptos = rewindForD3Geo(boliviaDeptosRaw);
  const { main, Plot, Inputs } = createOjsModule();

  defineResponsiveWidth(main, '#territorio-root', 300, 1180);

  const fullWidth = (width) => Math.max(280, Math.min(width - 56, 1120));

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
    getKey = (d) => d.key,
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

  main.define('terData', async () => {
    const [
      compJson,
      femSeries,
      ley348,
      infanticidios,
      acoso,
      femSt,
      cwMun,
      directorio,
    ] = await Promise.all([
      fetchJson('computations.json'),
      fetchCsvRaw('datasets/feminicidios_series.csv'),
      fetchCsvRaw('datasets/delitos_ley348.csv'),
      fetchCsvRaw('datasets/infanticidios.csv'),
      fetchCsvRaw('datasets/acoso_politico.csv'),
      fetchCsvRaw('datasets/feminicidios_microdatos_st.csv'),
      fetchCsvRaw('crosswalks/obs_municipios_a_ine_dpa.csv'),
      fetchCsvRaw('datasets/directorio_atencion.csv'),
    ]);

    const compBySlug = Object.fromEntries(
      (compJson.computations || []).map((c) => [c.slug, c])
    );

    const indDept = (compBySlug.indicadores_por_departamento_ine_dpa?.rows || []).filter(
      (r) => /^0[1-9]$/.test(String(r.codigo_ine || ''))
    );
    const indByIne = new Map(indDept.map((r) => [String(r.codigo_ine), r]));

    const densDept = (compBySlug.densidad_servicios_atencion_vs_denuncias?.rows || [])
      .filter((r) => /^0[1-9]$/.test(String(r.codigo_ine || '')))
      .map((r) => {
        const ine = String(r.codigo_ine);
        const ind = indByIne.get(ine) || {};
        return {
          codigo_ine: ine,
          departamento: r.departamento,
          sigla: ind.sigla || ine,
          poblacion_2024: toNum(r.poblacion_2024) ?? 0,
          total_puntos: toNum(r.total_puntos) ?? 0,
          oficinas_fisicas: toNum(r.oficinas_fisicas) ?? 0,
          lineas_gratuitas: toNum(r.lineas_gratuitas) ?? 0,
          delitos_ley348: toNum(r.delitos_ley348) ?? 0,
          feminicidios: toNum(r.feminicidios) ?? 0,
          oficinas_por_100k_hab: toNum(r.oficinas_por_100k_hab) ?? 0,
          denuncias_ley348_por_oficina: toNum(r.denuncias_ley348_por_oficina) ?? 0,
          feminicidios_por_100k_hab: toNum(r.feminicidios_por_100k_hab) ?? 0,
          tasa_ley348_acum_100k: toNum(ind.tasa_ley348_acum_100k) ?? 0,
        };
      });

    // Aggregate Ley 348 by (anio, dept) using ONLY nivel_territorial === 'departamento'
    const ley348DeptMap = new Map();
    for (const r of ley348) {
      if (r.nivel_territorial !== 'departamento') continue;
      const ine = r.codigo_ine_departamento;
      if (!DEPT_NAMES[ine]) continue;
      const y = toNum(r.anio);
      const v = toNum(r.cantidad) ?? 0;
      const k = `${ine}|${y}`;
      const prev = ley348DeptMap.get(k) || { codigo_ine: ine, departamento: DEPT_NAMES[ine], anio: y, valor: 0 };
      prev.valor += v;
      ley348DeptMap.set(k, prev);
    }

    const extractDeptSeries = (rows, filterFn) =>
      rows
        .filter(filterFn)
        .filter((r) => DEPT_NAMES[r.codigo_ine_departamento])
        .map((r) => ({
          codigo_ine: r.codigo_ine_departamento,
          departamento: DEPT_NAMES[r.codigo_ine_departamento],
          anio: toNum(r.anio),
          valor: toNum(r.cantidad) ?? 0,
        }))
        .filter((d) => d.anio !== null);

    const seriesByKey = {
      feminicidios: extractDeptSeries(femSeries, (r) => r.dimension === 'departamento'),
      ley348: [...ley348DeptMap.values()],
      infanticidios: extractDeptSeries(infanticidios, (r) => r.dimension === 'departamento'),
      acoso_acobol: extractDeptSeries(
        acoso,
        (r) => r.dimension === 'departamento' && r.fuente_institucional === 'ACOBOL'
      ),
      acoso_oep: extractDeptSeries(
        acoso,
        (r) => r.dimension === 'departamento' && r.fuente_institucional === 'OEP'
      ),
      acoso_mp: extractDeptSeries(
        acoso,
        (r) => r.dimension === 'departamento' && r.fuente_institucional === 'Ministerio Público'
      ),
    };

    // Build combined municipal index (feminicidios_series 2022–2026 + st/v1 2022–2023)
    const munCombined = new Map();
    for (const r of femSeries) {
      if (r.dimension !== 'municipio') continue;
      const qty = toNum(r.cantidad) ?? 0;
      const isMapped = Boolean(r.codigo_ine_municipio);
      const key = isMapped ? r.codigo_ine_municipio : `1:0:${r.categoria_raw}`;
      const prev = munCombined.get(key) || {
        key,
        municipio: r.categoria_canonica || r.categoria_raw,
        codigo_ine_municipio: r.codigo_ine_municipio || '',
        codigo_ine_departamento: r.codigo_ine_departamento || '',
        departamento: DEPT_NAMES[r.codigo_ine_departamento] || 'Sin departamento',
        casos_series: 0,
        casos_st: 0,
        estado_mapeo: isMapped ? 'ine-dpa' : '1:0',
      };
      prev.casos_series += qty;
      munCombined.set(key, prev);
    }

    for (const r of femSt) {
      if (r.es_registro_cuarentena !== 'false' || !r.codigo_ine_municipio) continue;
      const qty = toNum(r.cantidad) ?? 0;
      const key = r.codigo_ine_municipio;
      const prev = munCombined.get(key) || {
        key,
        municipio: r.municipio_raw || key,
        codigo_ine_municipio: key,
        codigo_ine_departamento: r.codigo_ine_departamento || '',
        departamento: DEPT_NAMES[r.codigo_ine_departamento] || r.departamento_raw || 'Sin departamento',
        casos_series: 0,
        casos_st: 0,
        estado_mapeo: 'ine-dpa',
      };
      prev.casos_st += qty;
      munCombined.set(key, prev);
    }

    const munRows = [...munCombined.values()].filter(
      (d) => d.casos_series > 0 || d.casos_st > 0
    );

    const dirRows = directorio.map((r) => {
      const latNum = toNum(r.lat);
      const lonNum = toNum(r.lon);
      return {
        ...r,
        latNum,
        lonNum,
        hasCoords: latNum !== null && lonNum !== null,
      };
    });

    return {
      densDept,
      seriesByKey,
      munRows,
      cwMun,
      dirRows,
    };
  });

  // =========================================================================
  // FE08A: 3×3 Faceted Departmental Trajectories
  // =========================================================================
  const TRAJ_INDICATORS = [
    { key: 'feminicidios', label: 'Feminicidios (2013–2026)', color: PALETTE.danger },
    { key: 'ley348', label: 'Delitos Ley N° 348 (2013–2026)', color: PALETTE.primary },
    { key: 'infanticidios', label: 'Infanticidios (2014–2026)', color: PALETTE.purple },
    { key: 'acoso_acobol', label: 'Acoso Político — ACOBOL (2019–2024)', color: PALETTE.cyan },
    { key: 'acoso_oep', label: 'Acoso Político — OEP (2016–2024)', color: PALETTE.green },
    { key: 'acoso_mp', label: 'Acoso Político — Ministerio Público (2025–2026)', color: PALETTE.accent },
  ];

  defineView(main, 'trajInd', '#ter-traj-indicator', () =>
    Inputs.select(TRAJ_INDICATORS, {
      label: 'Indicador departamental',
      format: (d) => d.label,
      value: TRAJ_INDICATORS[0],
    })
  );

  defineView(main, 'trajScale', '#ter-traj-scale', () =>
    Inputs.select(
      [
        { key: 'abs', label: 'Absolutos (casos)' },
        { key: 'index', label: 'Índice (primer año > 0 = 100)' },
      ],
      { label: 'Escala', format: (d) => d.label }
    )
  );

  main.define('trajComputed', ['terData', 'trajInd', 'trajScale'], (data, ind, scale) => {
    const raw = data.seriesByKey[ind.key] || [];
    const totals = new Map();
    for (const r of raw) {
      totals.set(r.codigo_ine, (totals.get(r.codigo_ine) || 0) + r.valor);
    }
    const orderedCodes = Object.keys(DEPT_NAMES).sort(
      (a, b) => (totals.get(b) || 0) - (totals.get(a) || 0)
    );
    const posByCode = new Map(
      orderedCodes.map((code, idx) => [
        code,
        { deptIdx: idx, fx: idx % 3, fy: Math.floor(idx / 3), total: totals.get(code) || 0 },
      ])
    );

    const byCode = new Map();
    for (const r of raw) {
      const arr = byCode.get(r.codigo_ine) || [];
      arr.push(r);
      byCode.set(r.codigo_ine, arr);
    }

    const points = [];
    const labels = [];
    for (const code of orderedCodes) {
      const pos = posByCode.get(code);
      const arr = (byCode.get(code) || []).sort((a, b) => a.anio - b.anio);
      const firstPos = arr.find((d) => d.valor > 0);
      labels.push({
        codigo_ine: code,
        departamento: DEPT_NAMES[code],
        deptIdx: pos.deptIdx,
        fx: pos.fx,
        fy: pos.fy,
        total: pos.total,
        baseYear: firstPos ? firstPos.anio : null,
        titleText: `${DEPT_NAMES[code]} (${fmtInt(pos.total)})`,
      });
      for (const d of arr) {
        const yVal =
          scale.key === 'index'
            ? firstPos
              ? (d.valor / firstPos.valor) * 100
              : null
            : d.valor;
        if (yVal === null) continue;
        points.push({
          ...d,
          deptIdx: pos.deptIdx,
          fx: pos.fx,
          fy: pos.fy,
          yVal,
          baseYear: firstPos ? firstPos.anio : null,
        });
      }
    }

    const grandTotal = [...totals.values()].reduce((s, v) => s + v, 0);
    const years = [...new Set(raw.map((r) => r.anio))].sort((a, b) => a - b);
    return { points, labels, grandTotal, years, ind, scale };
  });

  defineChart(
    main,
    'trajStatus',
    '#ter-traj-status',
    (tc) => {
      const el = document.createElement('div');
      const span = tc.years.length ? `${tc.years[0]}–${tc.years[tc.years.length - 1]}` : '—';
      el.textContent = `${tc.ind.label.split(' (')[0]} (${span}): ${fmtInt(tc.grandTotal)} casos en 9 departamentos (grilla 3×3 ordenada por acumulado) · Escala: ${tc.scale.label}.`;
      return el;
    },
    ['trajComputed']
  );

  defineChart(
    main,
    'trajChart',
    '#ter-traj-chart',
    (tc, width) => {
      const w = fullWidth(width);
      const compact = w < 540;
      const years = tc.years;
      const tickVals =
        years.length <= 4
          ? years
          : [years[0], years[Math.floor(years.length / 2)], years[years.length - 1]];

      const maxYVal = Math.max(...tc.points.map((p) => p.yVal), 0);
      const marginLeft = maxYVal >= 10000 ? 60 : maxYVal >= 1000 ? 54 : 48;
      const facetCh = compact ? { fy: 'deptIdx' } : { fx: 'fx', fy: 'fy' };

      return Plot.plot({
        width: w,
        height: compact ? 920 : 490,
        marginTop: 18,
        marginRight: 16,
        marginBottom: 34,
        marginLeft,
        style: PLOT_STYLE,
        ...(compact ? {} : { fx: { axis: null, padding: 0.1 } }),
        fy: { axis: null, padding: compact ? 0.18 : 0.1 },
        x: {
          label: 'Año',
          ticks: tickVals,
          tickFormat: (d) => String(d),
          insetLeft: compact ? 12 : 14,
          insetRight: compact ? 12 : 14,
        },
        y: {
          label: tc.scale.key === 'index' ? 'Índice (base 100)' : 'Casos',
          grid: true,
          zero: true,
        },
        marks: [
          Plot.frame({ stroke: PALETTE.light }),
          ...(tc.scale.key === 'index'
            ? [Plot.ruleY([100], { stroke: PALETTE.muted, strokeDasharray: '3,2' })]
            : []),
          Plot.areaY(tc.points, {
            x: 'anio',
            y: 'yVal',
            ...facetCh,
            fill: tc.ind.color,
            fillOpacity: 0.09,
          }),
          Plot.lineY(tc.points, {
            x: 'anio',
            y: 'yVal',
            ...facetCh,
            stroke: tc.ind.color,
            strokeWidth: 2,
          }),
          Plot.dot(tc.points, {
            x: 'anio',
            y: 'yVal',
            ...facetCh,
            fill: tc.ind.color,
            r: 3,
            tip: true,
            title: (d) =>
              `${d.codigo_ine} ${d.departamento} (${d.anio})\nAbsoluto: ${fmtInt(d.valor)}${
                tc.scale.key === 'index'
                  ? `\nÍndice: ${fmtDec(d.yVal, 1)} (base ${d.baseYear}=100)`
                  : ''
              }`,
          }),
          Plot.text(tc.labels, {
            ...facetCh,
            text: 'titleText',
            frameAnchor: 'top-left',
            dx: 6,
            dy: 6,
            fontSize: compact ? 10 : 11,
            fontWeight: 600,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['trajComputed', 'width']
  );

  // =========================================================================
  // FE08B: Service Density vs Complaints Bubble Scatter
  // =========================================================================
  const DENS_Y_METRICS = [
    {
      key: 'tasa_ley348_acum_100k',
      label: 'Tasa Ley N° 348 acumulada / 100k hab.',
      fmt: (v) => fmtDec(v, 1),
    },
    {
      key: 'denuncias_ley348_por_oficina',
      label: 'Denuncias Ley N° 348 por oficina física',
      fmt: (v) => fmtDec(v, 1),
    },
    {
      key: 'feminicidios_por_100k_hab',
      label: 'Tasa Feminicidios acumulada / 100k hab.',
      fmt: (v) => fmtDec(v, 2),
    },
  ];

  defineView(main, 'densY', '#ter-dens-y', () =>
    Inputs.select(DENS_Y_METRICS, {
      label: 'Indicador eje vertical (Y)',
      format: (d) => d.label,
      value: DENS_Y_METRICS[0],
    })
  );

  defineChart(
    main,
    'densStatus',
    '#ter-dens-status',
    (data, yMetric) => {
      const el = document.createElement('div');
      const rows = data.densDept;
      const maxCarga = rows.reduce((b, d) =>
        d.denuncias_ley348_por_oficina > b.denuncias_ley348_por_oficina ? d : b
      );
      const maxDens = rows.reduce((b, d) =>
        d.oficinas_por_100k_hab > b.oficinas_por_100k_hab ? d : b
      );
      el.textContent = `Mayor carga por oficina: ${maxCarga.departamento} (${fmtDec(maxCarga.denuncias_ley348_por_oficina, 1)} denuncias/oficina) · Mayor cobertura: ${maxDens.departamento} (${fmtDec(maxDens.oficinas_por_100k_hab, 2)} oficinas/100k hab.).`;
      return el;
    },
    ['terData', 'densY']
  );

  defineChart(
    main,
    'densChart',
    '#ter-dens-chart',
    (data, yMetric, width) => {
      const w = fullWidth(width);
      const rows = data.densDept;
      const yMax = Math.max(...rows.map((r) => r[yMetric.key]), 1);
      const xMax = Math.max(...rows.map((r) => r.oficinas_por_100k_hab), 1);

      return Plot.plot({
        width: w,
        height: 360,
        marginTop: 28,
        marginRight: 28,
        marginBottom: 42,
        marginLeft: 66,
        style: PLOT_STYLE,
        x: {
          label: 'Oficinas físicas de atención por 100 mil hab. →',
          grid: true,
          domain: [0.4, xMax * 1.15],
        },
        y: {
          label: `↑ ${yMetric.label}`,
          grid: true,
          domain: [0, yMax * 1.18],
        },
        r: { range: [7, 26] },
        color: {
          type: 'linear',
          scheme: 'YlOrRd',
          legend: true,
          label: 'Denuncias Ley 348 / oficina',
        },
        marks: [
          Plot.dot(rows, {
            x: 'oficinas_por_100k_hab',
            y: yMetric.key,
            r: 'delitos_ley348',
            fill: 'denuncias_ley348_por_oficina',
            stroke: PALETTE.dark,
            strokeWidth: 1,
            fillOpacity: 0.85,
            tip: true,
            title: (d) =>
              `${d.codigo_ine} ${d.departamento}\nOficinas físicas: ${fmtInt(d.oficinas_fisicas)} (${fmtDec(d.oficinas_por_100k_hab, 2)} / 100k hab.)\nDenuncias Ley 348: ${fmtInt(d.delitos_ley348)}\nCarga por oficina: ${fmtDec(d.denuncias_ley348_por_oficina, 1)}\n${yMetric.label}: ${yMetric.fmt(d[yMetric.key])}`,
          }),
          Plot.text(rows, {
            x: 'oficinas_por_100k_hab',
            y: yMetric.key,
            text: (d) => (w < 500 ? d.sigla : d.departamento),
            dy: -14,
            fontSize: 11,
            fontWeight: 600,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['terData', 'densY', 'width']
  );

  // =========================================================================
  // FE09: Municipal Coverage Explorer (scoped strictly inside municipal-section)
  // =========================================================================
  const MUN_DEPTS = [
    { key: 'all', label: 'Todos los departamentos' },
    ...Object.entries(DEPT_NAMES).map(([code, name]) => ({
      key: code,
      label: name,
    })),
  ];

  main.define('munView', () => ({ key: 'series' }));

  defineView(main, 'munDept', '#ter-mun-dept', () =>
    Inputs.select(MUN_DEPTS, {
      label: 'Departamento',
      format: (d) => d.label,
      value: MUN_DEPTS[0],
    })
  );

  defineView(main, 'munSearch', '#ter-mun-search', () =>
    Inputs.text({
      label: 'Buscar',
      placeholder: 'Ej: El Alto, Santa Cruz, Sucre…',
      value: '',
    })
  );

  defineView(main, 'munTopN', '#ter-mun-topn', () =>
    Inputs.select([15, 25, 50], {
      label: 'Mostrar',
      value: 15,
    })
  );

  main.define(
    'munFiltered',
    ['terData', 'munView', 'munDept', 'munSearch'],
    (data, _view, dept, search) => {
      const q = String(search || '').trim().toLowerCase();
      let rows = data.munRows;
      if (dept.key !== 'all') {
        rows = rows.filter((r) => r.codigo_ine_departamento === dept.key);
      }
      if (q) {
        rows = rows.filter(
          (r) =>
            r.municipio.toLowerCase().includes(q) ||
            r.departamento.toLowerCase().includes(q)
        );
      }
      rows = [...rows].sort(
        (a, b) => b.casos_series - a.casos_series || b.casos_st - a.casos_st
      );
      return { mode: 'series', rows };
    }
  );

  defineChart(
    main,
    'munStatus',
    '#ter-mun-status',
    (res) => {
      const el = document.createElement('div');
      const sumSeries = res.rows.reduce((s, r) => s + r.casos_series, 0);
      el.textContent = `${fmtInt(res.rows.length)} municipios · ${fmtInt(sumSeries)} casos registrados (2022–2026).`;
      return el;
    },
    ['munFiltered']
  );

  defineChart(
    main,
    'munChart',
    '#ter-mun-chart',
    (res, topN, width) => {
      const w = fullWidth(width);
      const compact = w < 480;
      if (res.mode === 'unmapped') {
        const byRule = new Map();
        for (const r of res.rows) {
          const rule = r.rule_ref || 'Sin regla';
          byRule.set(rule, (byRule.get(rule) || 0) + 1);
        }
        const items = [...byRule.entries()].map(([rule, count]) => ({
          key: rule,
          rule: rule.replace('/rules/', ''),
          count,
        }));
        if (!items.length) {
          const p = document.createElement('p');
          p.className = 'ojs-status';
          p.textContent = 'Sin coincidencias en localidades 1:0 para la búsqueda actual.';
          return p;
        }
        const marginLeft = compact ? 148 : 250;
        const maxChars = calcMaxChars(marginLeft, compact);
        const labelByKey = buildUniqueShortLabels(items, maxChars, (d) => d.key, (d) => d.rule);
        return Plot.plot({
          width: w,
          height: Math.max(150, items.length * 42 + 48),
          marginTop: 12,
          marginRight: 48,
          marginBottom: 32,
          marginLeft,
          style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
          x: { label: 'Entradas 1:0 por regla ODKN', grid: true },
          y: {
            label: null,
            domain: items.map((d) => d.key),
            tickFormat: (k) => labelByKey.get(k) || k,
          },
          marks: [
            Plot.barX(items, {
              x: 'count',
              y: 'key',
              fill: PALETTE.accent,
              rx: 3,
              tip: true,
              title: (d) => `${d.rule}: ${fmtInt(d.count)} entradas 1:0`,
            }),
            Plot.text(items, {
              x: 'count',
              y: 'key',
              text: (d) => fmtInt(d.count),
              textAnchor: 'start',
              dx: 6,
              fontSize: compact ? 10 : 11,
              fill: PALETTE.dark,
            }),
          ],
        });
      }

      if (!res.rows.length) {
        const div = document.createElement('div');
        div.className = 'alert info';
        div.textContent = 'No se encontraron municipios para los filtros seleccionados.';
        return div;
      }

      const slice = res.rows.slice(0, topN).map((r) => ({
        ...r,
        label: r.departamento && r.departamento !== 'Sin departamento'
          ? `${r.municipio} (${r.departamento})`
          : r.municipio,
      }));
      const marginLeft = compact ? 138 : 220;
      const maxChars = calcMaxChars(marginLeft, compact);
      const labelByKey = buildUniqueShortLabels(slice, maxChars, (d) => d.key, (d) => d.label);
      const maxVal = Math.max(...slice.map((d) => d.casos_series), 1);

      return Plot.plot({
        width: w,
        height: Math.max(240, slice.length * 24 + 48),
        marginTop: 12,
        marginRight: 54,
        marginBottom: 34,
        marginLeft,
        style: { ...PLOT_STYLE, fontSize: compact ? '10px' : '11px' },
        x: { label: 'Casos registrados (2022–2026)', grid: true, domain: [0, maxVal * 1.18] },
        y: {
          label: null,
          domain: slice.map((d) => d.key),
          tickFormat: (k) => labelByKey.get(k) || k,
        },
        marks: [
          Plot.barX(slice, {
            x: 'casos_series',
            y: 'key',
            fill: PALETTE.primary,
            rx: 2,
            tip: true,
            title: (d) =>
              `${d.municipio} (${d.departamento})\nCasos (2022–2026): ${fmtInt(d.casos_series)}`,
          }),
          Plot.text(slice, {
            x: 'casos_series',
            y: 'key',
            text: (d) => fmtInt(d.casos_series),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 10.5,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['munFiltered', 'munTopN', 'width']
  );

  defineChart(
    main,
    'munTable',
    '#ter-mun-table',
    (res) => {
      const wrap = document.createElement('div');
      const base = getBaseUrl();

      if (res.mode === 'unmapped') {
        if (!res.rows.length) {
          wrap.innerHTML =
            '<div class="alert info">No hay entradas 1:0 que coincidan con la búsqueda.</div>';
          return wrap;
        }
        const trs = res.rows
          .map((r) => {
            const nodeHref = `${base}conocimiento/?node=${encodeURIComponent(r.rule_ref)}`;
            return `<tr>
              <td><strong>${escapeHtml(r.source_code)}</strong></td>
              <td><span class="badge badge-1-0">${escapeHtml(r.cardinality)}</span></td>
              <td><code>${escapeHtml(r.target_code || '(vacío)')}</code></td>
              <td>${
                r.rule_ref
                  ? `<a href="${escapeHtml(nodeHref)}"><code>${escapeHtml(r.rule_ref)}</code></a>`
                  : '—'
              }</td>
            </tr>`;
          })
          .join('');
        wrap.innerHTML = `<div class="ojs-table-wrap">
          <table class="inst-table">
            <thead>
              <tr>
                <th>Etiqueta / código fuente</th>
                <th>Cardinalidad</th>
                <th>Código INE destino</th>
                <th>Regla ODKN justificativa</th>
              </tr>
            </thead>
            <tbody>${trs}</tbody>
          </table>
        </div>`;
        return wrap;
      }

      if (!res.rows.length) {
        wrap.innerHTML =
          '<div class="alert info">Sin registros municipales que mostrar con el filtro actual.</div>';
        return wrap;
      }

      const PAGE_SIZE = 20;
      let page = 1;
      let sortCol = 'casos_series';
      let sortDir = 'desc';

      const render = () => {
        const sorted = [...res.rows].sort((a, b) => {
          const mul = sortDir === 'asc' ? 1 : -1;
          if (typeof a[sortCol] === 'number') return (a[sortCol] - b[sortCol]) * mul;
          return String(a[sortCol] || '').localeCompare(String(b[sortCol] || ''), 'es') * mul;
        });
        const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
        if (page > totalPages) page = totalPages;
        const slice = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

        const th = (col, label, isNum = false) => {
          const aria =
            sortCol === col
              ? sortDir === 'asc'
                ? 'ascending'
                : 'descending'
              : 'none';
          return `<th class="${isNum ? 'num' : ''}" aria-sort="${aria}">
            <button type="button" class="sort-btn" data-sort="${col}">${label}</button>
          </th>`;
        };

        const trs = slice
          .map(
            (r) => `<tr>
              <td>${escapeHtml(r.municipio)}</td>
              <td>${escapeHtml(r.departamento)}</td>
              <td class="num">${fmtInt(r.casos_series)}</td>
            </tr>`
          )
          .join('');

        wrap.innerHTML = `
          <div class="ojs-table-wrap">
            <table class="inst-table">
              <thead>
                <tr>
                  ${th('municipio', 'Municipio')}
                  ${th('departamento', 'Departamento')}
                  ${th('casos_series', 'Casos (2022–2026)', true)}
                </tr>
              </thead>
              <tbody>${trs}</tbody>
            </table>
          </div>
          ${
            totalPages > 1
              ? `<div class="pagination-bar">
                  <button type="button" class="btn-action" data-nav="prev" ${page <= 1 ? 'disabled' : ''}>← Anterior</button>
                  <span>Página ${page} de ${totalPages} (${fmtInt(sorted.length)} municipios)</span>
                  <button type="button" class="btn-action" data-nav="next" ${page >= totalPages ? 'disabled' : ''}>Siguiente →</button>
                </div>`
              : ''
          }
        `;

        wrap.querySelectorAll('button.sort-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            const col = btn.dataset.sort;
            if (sortCol === col) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
            else {
              sortCol = col;
              sortDir = col.startsWith('casos_') ? 'desc' : 'asc';
            }
            page = 1;
            render();
          });
        });
        const prevBtn = wrap.querySelector('[data-nav="prev"]');
        const nextBtn = wrap.querySelector('[data-nav="next"]');
        if (prevBtn) prevBtn.addEventListener('click', () => { page -= 1; render(); });
        if (nextBtn) nextBtn.addEventListener('click', () => { page += 1; render(); });
      };

      render();
      return wrap;
    },
    ['munFiltered']
  );

  const DIR_INST_META = [
    { key: 'INST_FELCV', name: 'FELCV' },
    { key: 'INST_MP', name: 'Ministerio Público' },
    { key: 'INST_SEPDEP', name: 'SEPDEP' },
    { key: 'INST_SEPDAVI', name: 'SEPDAVI' },
  ];

  const DIR_DEPTS = [
    { key: 'all', label: 'Todos los departamentos' },
    ...Object.entries(DEPT_NAMES).map(([code, name]) => ({
      key: code,
      label: name,
    })),
    { key: 'NACIONAL', label: 'Nacional (Línea gratuita)' },
  ];

  const createKeyedSelect = (items, { label, id }) => {
    const byKey = new Map(items.map((item) => [item.key, item]));
    const form = document.createElement('form');
    form.className = 'inputs-3a86ea';
    form.addEventListener('submit', (e) => e.preventDefault());

    const lbl = document.createElement('label');
    lbl.setAttribute('for', id);
    lbl.textContent = label;

    const select = document.createElement('select');
    select.className = 'inputs-3a86ea-input';
    select.id = id;
    select.name = 'input';
    for (const item of items) {
      const opt = document.createElement('option');
      opt.value = item.key;
      opt.textContent = item.label;
      select.appendChild(opt);
    }
    select.value = items[0].key;
    let lastNotifiedKey = select.value;

    Object.defineProperty(form, 'value', {
      get: () => byKey.get(select.value) || items[0],
      set: (next) => {
        const nextKey = typeof next === 'string' ? next : next?.key;
        if (nextKey && byKey.has(nextKey)) {
          select.value = nextKey;
          lastNotifiedKey = select.value;
        }
      },
    });

    select.addEventListener('input', () => {
      lastNotifiedKey = select.value;
    });

    select.addEventListener('change', () => {
      if (select.value !== lastNotifiedKey) {
        lastNotifiedKey = select.value;
        form.dispatchEvent(new Event('input', { bubbles: true }));
      }
    });

    form.append(lbl, select);
    return form;
  };

  defineView(
    main,
    'dirInst',
    '#ter-dir-inst',
    (data) => {
      const rows = data.dirRows;
      const counts = new Map();
      for (const r of rows) {
        counts.set(r.institucion_code, (counts.get(r.institucion_code) || 0) + 1);
      }
      const items = [
        { key: 'all', label: `Todas (${fmtInt(rows.length)})` },
        ...DIR_INST_META.map((m) => ({
          key: m.key,
          label: `${m.name} (${fmtInt(counts.get(m.key) || 0)})`,
        })),
      ];
      return createKeyedSelect(items, { label: 'Institución', id: 'ter-dir-inst-select' });
    },
    ['terData']
  );

  defineView(main, 'dirDept', '#ter-dir-dept', () =>
    createKeyedSelect(DIR_DEPTS, { label: 'Departamento', id: 'ter-dir-dept-select' })
  );

  defineView(
    main,
    'dirTipo',
    '#ter-dir-tipo',
    (data) => {
      const rows = data.dirRows;
      const oficinas = rows.filter((r) => r.tipo_registro === 'oficina').length;
      const lineas = rows.filter((r) => r.tipo_registro === 'linea_gratuita').length;
      const items = [
        { key: 'all', label: `Todos (${fmtInt(rows.length)})` },
        { key: 'oficina', label: `Oficinas (${fmtInt(oficinas)})` },
        { key: 'linea_gratuita', label: `Líneas gratuitas (${fmtInt(lineas)})` },
      ];
      return createKeyedSelect(items, { label: 'Tipo', id: 'ter-dir-tipo-select' });
    },
    ['terData']
  );

  defineView(main, 'dirSearch', '#ter-dir-search', () =>
    Inputs.text({
      label: 'Buscar',
      placeholder: 'Ej: El Alto, Sucre, 800140348…',
      value: '',
    })
  );

  main.define(
    'dirFiltered',
    ['terData', 'dirInst', 'dirDept', 'dirTipo', 'dirSearch'],
    (data, inst, dept, tipo, search) => {
      const q = String(search || '').trim().toLowerCase();
      let rows = data.dirRows;
      if (inst.key !== 'all') {
        rows = rows.filter((r) => r.institucion_code === inst.key);
      }
      if (dept.key === 'NACIONAL') {
        rows = rows.filter((r) => !r.codigo_ine_departamento || r.departamento === 'Nacional');
      } else if (dept.key !== 'all') {
        rows = rows.filter((r) => r.codigo_ine_departamento === dept.key);
      }
      if (tipo.key !== 'all') {
        rows = rows.filter((r) => r.tipo_registro === tipo.key);
      }
      if (q) {
        rows = rows.filter((r) =>
          [
            r.nombre_oficina,
            r.institucion,
            r.departamento,
            r.municipio_raw,
            r.direccion,
            r.telefono,
          ]
            .join(' ')
            .toLowerCase()
            .includes(q)
        );
      }
      const geoPoints = rows.filter((r) => r.hasCoords);
      return { rows, geoPoints, totalAll: data.dirRows.length, selectedDept: dept.key };
    }
  );

  defineChart(
    main,
    'dirStatus',
    '#ter-dir-status',
    (res) => {
      const el = document.createElement('div');
      el.textContent = `${fmtInt(res.rows.length)} de ${fmtInt(res.totalAll)} puntos de atención (${fmtInt(res.geoPoints.length)} en el mapa).`;
      return el;
    },
    ['dirFiltered']
  );

  defineChart(
    main,
    'dirMapNote',
    '#ter-dir-map-note',
    (res) => {
      const el = document.createElement('div');
      if (res.rows.length === 0) {
        el.textContent = 'Sin oficinas para este filtro.';
      } else if (res.geoPoints.length === 0) {
        el.textContent = `${fmtInt(res.rows.length)} registros en tabla sin ubicación en mapa.`;
      } else {
        el.textContent = `${fmtInt(res.geoPoints.length)} oficinas ubicadas en el mapa.`;
      }
      return el;
    },
    ['dirFiltered']
  );

  defineChart(
    main,
    'dirMap',
    '#ter-dir-map',
    (res, width) => {
      const mapW = width >= 960 ? 410 : Math.max(260, Math.min(width - 76, 480));
      const mapH = Math.round(mapW * 1.05);

      const countsByDept = new Map();
      for (const r of res.rows) {
        if (r.codigo_ine_departamento) {
          countsByDept.set(
            r.codigo_ine_departamento,
            (countsByDept.get(r.codigo_ine_departamento) || 0) + 1
          );
        }
      }

      return Plot.plot({
        width: mapW,
        height: mapH,
        margin: 8,
        style: PLOT_STYLE,
        projection: {
          type: 'mercator',
          domain: boliviaDeptos,
          inset: 12,
        },
        color: {
          legend: false,
          domain: ['INST_FELCV', 'INST_SEPDEP', 'INST_SEPDAVI', 'INST_MP'],
          range: [PALETTE.primary, PALETTE.green, PALETTE.purple, PALETTE.accent],
        },
        marks: [
          Plot.geo(boliviaDeptos.features, {
            fill: (d) =>
              res.selectedDept === d.properties.codigo_ine ? '#D6E6F2' : '#ECEBE6',
            stroke: '#FFFFFF',
            strokeWidth: (d) =>
              res.selectedDept === d.properties.codigo_ine ? 1.8 : 1.2,
            title: (d) =>
              `${d.properties.departamento}\nPuntos de atención: ${fmtInt(countsByDept.get(d.properties.codigo_ine) || 0)}`,
          }),
          Plot.text(boliviaDeptos.features, {
            x: (d) => d.properties.centroid[0],
            y: (d) => d.properties.centroid[1],
            text: (d) => d.properties.sigla,
            fontSize: 10,
            fontWeight: 600,
            fill: '#5A626A',
          }),
          ...(res.geoPoints.length > 0
            ? [
                Plot.dot(res.geoPoints, {
                  x: 'lonNum',
                  y: 'latNum',
                  fill: 'institucion_code',
                  r: 5,
                  stroke: '#ffffff',
                  strokeWidth: 1.1,
                  fillOpacity: 0.9,
                  tip: true,
                  title: (d) =>
                    `${d.institucion} — ${d.nombre_oficina}\n${d.departamento} · ${d.municipio_raw || '—'}\nDir.: ${d.direccion || '—'}\nTel.: ${d.telefono || '—'}`,
                }),
              ]
            : []),
        ],
      });
    },
    ['dirFiltered', 'width']
  );

  defineChart(
    main,
    'dirTable',
    '#ter-dir-table',
    (res) => {
      const wrap = document.createElement('div');
      if (!res.rows.length) {
        wrap.innerHTML = `<div class="alert info">
          No existen oficinas ni líneas gratuitas para la combinación de filtros seleccionada.
          Pruebe ampliando el departamento o la institución.
        </div>`;
        return wrap;
      }

      const PAGE_SIZE = 20;
      let page = 1;
      let sortCol = 'departamento';
      let sortDir = 'asc';

      const render = () => {
        const sorted = [...res.rows].sort((a, b) => {
          const mul = sortDir === 'asc' ? 1 : -1;
          return String(a[sortCol] || '').localeCompare(String(b[sortCol] || ''), 'es') * mul;
        });
        const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
        if (page > totalPages) page = totalPages;
        const slice = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

        const th = (col, label) => {
          const aria =
            sortCol === col
              ? sortDir === 'asc'
                ? 'ascending'
                : 'descending'
              : 'none';
          return `<th aria-sort="${aria}">
            <button type="button" class="sort-btn" data-sort="${col}">${label}</button>
          </th>`;
        };

        const trs = slice
          .map((r) => {
            const mapsUrls = splitSafeUrls(r.google_maps_url);
            const waUrls = splitSafeUrls(r.whatsapp_url);
            const links = [];
            mapsUrls.forEach((href, idx) => {
              const lbl = mapsUrls.length > 1 ? `Maps ${idx + 1} ↗` : 'Maps ↗';
              links.push(
                `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${lbl}</a>`
              );
            });
            waUrls.forEach((href, idx) => {
              const lbl = waUrls.length > 1 ? `WhatsApp ${idx + 1} ↗` : 'WhatsApp ↗';
              links.push(
                `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${lbl}</a>`
              );
            });
            const tipoBadge =
              r.tipo_registro === 'linea_gratuita'
                ? '<span class="badge badge-1-0">Línea gratuita</span>'
                : '<span class="badge badge-1-1">Oficina</span>';

            return `<tr>
              <td><strong>${escapeHtml(r.institucion)}</strong></td>
              <td>${tipoBadge}</td>
              <td>${escapeHtml(r.nombre_oficina)}</td>
              <td>${escapeHtml(r.departamento)}</td>
              <td>${escapeHtml(r.municipio_raw || '—')}</td>
              <td>${escapeHtml(r.direccion || '—')}</td>
              <td class="num">${escapeHtml(r.telefono || '—')}</td>
              <td><div class="ter-links-cell">${links.length ? links.join(' ') : '—'}</div></td>
            </tr>`;
          })
          .join('');

        wrap.innerHTML = `
          <div class="ojs-table-wrap">
            <table class="inst-table">
              <thead>
                <tr>
                  ${th('institucion', 'Institución')}
                  ${th('tipo_registro', 'Tipo')}
                  ${th('nombre_oficina', 'Oficina / Servicio')}
                  ${th('departamento', 'Departamento')}
                  ${th('municipio_raw', 'Municipio')}
                  <th>Dirección</th>
                  <th>Teléfono</th>
                  <th>Enlaces</th>
                </tr>
              </thead>
              <tbody>${trs}</tbody>
            </table>
          </div>
          ${
            totalPages > 1
              ? `<div class="pagination-bar">
                  <button type="button" class="btn-action" data-nav="prev" ${page <= 1 ? 'disabled' : ''}>← Anterior</button>
                  <span>Página ${page} de ${totalPages} (${fmtInt(sorted.length)} registros)</span>
                  <button type="button" class="btn-action" data-nav="next" ${page >= totalPages ? 'disabled' : ''}>Siguiente →</button>
                </div>`
              : ''
          }
        `;

        wrap.querySelectorAll('button.sort-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            const col = btn.dataset.sort;
            if (sortCol === col) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
            else {
              sortCol = col;
              sortDir = 'asc';
            }
            page = 1;
            render();
          });
        });
        const prevBtn = wrap.querySelector('[data-nav="prev"]');
        const nextBtn = wrap.querySelector('[data-nav="next"]');
        if (prevBtn) prevBtn.addEventListener('click', () => { page -= 1; render(); });
        if (nextBtn) nextBtn.addEventListener('click', () => { page += 1; render(); });
      };

      render();
      return wrap;
    },
    ['dirFiltered']
  );
}
