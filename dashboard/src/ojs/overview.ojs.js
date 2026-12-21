import boliviaDeptosRaw from '../data/bolivia-deptos.json';
import {
  PALETTE,
  PLOT_STYLE,
  createOjsModule,
  defineChart,
  defineResponsiveWidth,
  defineView,
  fetchCsvRaw,
  fetchJson,
  fmtDec,
  fmtInt,
  fmtSignedPct,
  rewindForD3Geo,
  toNum,
} from './runtime.js';

const rootEl = document.querySelector('#resumen-root');

if (rootEl) {
  const boliviaDeptos = rewindForD3Geo(boliviaDeptosRaw);
  const { main, Plot, Inputs, d3 } = createOjsModule();

  defineResponsiveWidth(main, '#resumen-root', 300, 1280);

  const buildIntegerYearTicks = (rawYears, compact = false) => {
    const unique = [
      ...new Set(rawYears.map((y) => Math.round(Number(y))).filter((y) => Number.isFinite(y))),
    ].sort((a, b) => a - b);
    if (unique.length <= 1) return unique;
    const maxTicks = compact ? 6 : 14;
    if (unique.length <= maxTicks) return unique;
    const step = Math.ceil((unique.length - 1) / (maxTicks - 1));
    const ticks = [];
    for (let i = 0; i < unique.length; i += step) ticks.push(unique[i]);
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

  main.define('overviewData', async () => {
    const [compJson, huerfanosRaw, acosoRaw] = await Promise.all([
      fetchJson('computations.json'),
      fetchCsvRaw('datasets/huerfanos_feminicidio.csv'),
      fetchCsvRaw('datasets/acoso_politico.csv'),
    ]);

    const compBySlug = Object.fromEntries(
      (compJson.computations || []).map((c) => [c.slug, c]),
    );

    const recon = (compBySlug.reconciliar_feminicidios_ley348?.rows || []).map((r) => ({
      anio: toNum(r.anio),
      fem_dash_nac: toNum(r.fem_dash_nac),
      ley348_total: toNum(r.ley348_total),
      infanticidios_nac: toNum(r.anio) >= 2014 ? toNum(r.infanticidios_nac) : null,
    }));

    const huerfanosAnual = huerfanosRaw
      .filter((r) => r.dimension === 'total_anual')
      .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) }))
      .filter((d) => d.anio !== null && d.valor !== null)
      .sort((a, b) => a.anio - b.anio);

    const acosoAcobol = acosoRaw
      .filter((r) => r.fuente_institucional === 'ACOBOL' && r.dimension === 'total_anual')
      .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) }))
      .filter((d) => d.anio !== null && d.valor !== null)
      .sort((a, b) => a.anio - b.anio);

    const acosoOep = acosoRaw
      .filter((r) => r.fuente_institucional === 'OEP' && r.dimension === 'total_anual')
      .map((r) => ({ anio: toNum(r.anio), valor: toNum(r.cantidad) }))
      .filter((d) => d.anio !== null && d.valor !== null)
      .sort((a, b) => a.anio - b.anio);

    const indDeptRows = compBySlug.indicadores_por_departamento_ine_dpa?.rows || [];
    const densDeptRows = compBySlug.densidad_servicios_atencion_vs_denuncias?.rows || [];

    const densByIne = new Map(
      densDeptRows
        .filter((r) => /^0[1-9]$/.test(String(r.codigo_ine || '')))
        .map((r) => [String(r.codigo_ine), r]),
    );

    const deptRanking = indDeptRows
      .filter((r) => /^0[1-9]$/.test(String(r.codigo_ine || '')))
      .map((r) => {
        const ine = String(r.codigo_ine);
        const dens = densByIne.get(ine) || {};
        return {
          codigo_ine: ine,
          departamento: r.departamento,
          poblacion_2024: toNum(r.poblacion_2024),
          ley348: toNum(r.ley348),
          tasa_ley348_acum_100k: toNum(r.tasa_ley348_acum_100k),
          feminicidios: toNum(dens.feminicidios) ?? toNum(r.fem_series),
          feminicidios_por_100k_hab: toNum(dens.feminicidios_por_100k_hab),
          oficinas_fisicas: toNum(dens.oficinas_fisicas),
          oficinas_por_100k_hab: toNum(dens.oficinas_por_100k_hab),
        };
      });

    return {
      recon,
      huerfanosAnual,
      acosoAcobol,
      acosoOep,
      deptRanking,
    };
  });

  // Panel 1: Evolución
  const SERIES_OPTIONS = [
    { key: 'feminicidios', label: 'Feminicidios (2013–2026)', color: PALETTE.danger },
    { key: 'ley348', label: 'Violencia de género — Ley 348 (2013–2026)', color: PALETTE.primary },
    { key: 'infanticidios', label: 'Infanticidios (2014–2026)', color: PALETTE.accent },
    { key: 'huerfanos', label: 'Huérfanos (2020–2026)', color: PALETTE.purple },
    { key: 'acobol', label: 'Acoso político — ACOBOL (2018–2024)', color: PALETTE.cyan },
    { key: 'oep', label: 'Acoso político — OEP (2016–2024)', color: PALETTE.green },
    { key: 'multiserie', label: 'Comparativo general (base 100)', color: PALETTE.primary },
  ];

  defineView(main, 'evoSeries', '#ov-evo-series', () =>
    Inputs.select(SERIES_OPTIONS, {
      label: 'Tema',
      format: (d) => d.label,
      value: SERIES_OPTIONS[0],
    }),
  );

  defineView(main, 'evoWindow', '#ov-evo-window', () =>
    Inputs.select(
      [
        { label: '2013–2026', minYear: 2013 },
        { label: '2019–2026', minYear: 2019 },
        { label: '2020–2026', minYear: 2020 },
      ],
      {
        label: 'Periodo',
        format: (d) => d.label,
      },
    ),
  );

  main.define('evoPoints', ['overviewData', 'evoSeries', 'evoWindow'], (data, seriesOpt, winOpt) => {
    const minY = winOpt.minYear;
    const filterWin = (arr) => arr.filter((d) => d.anio >= minY && d.valor !== null);

    const mapSeries = {
      feminicidios: data.recon.map((r) => ({ anio: r.anio, valor: r.fem_dash_nac })),
      ley348: data.recon.map((r) => ({ anio: r.anio, valor: r.ley348_total })),
      infanticidios: data.recon.map((r) => ({ anio: r.anio, valor: r.infanticidios_nac })),
      huerfanos: data.huerfanosAnual,
      acobol: data.acosoAcobol,
      oep: data.acosoOep,
    };

    if (seriesOpt.key === 'multiserie') {
      const specs = [
        { name: 'Feminicidios', rows: filterWin(mapSeries.feminicidios) },
        { name: 'Violencia (Ley 348)', rows: filterWin(mapSeries.ley348) },
        { name: 'Infanticidios', rows: filterWin(mapSeries.infanticidios) },
        { name: 'Huérfanos', rows: filterWin(mapSeries.huerfanos) },
      ];
      const normalized = [];
      for (const sp of specs) {
        const baseRow = sp.rows.find((r) => r.valor > 0);
        if (!baseRow) continue;
        for (const r of sp.rows) {
          normalized.push({
            anio: r.anio,
            serie: sp.name,
            valor: r.valor,
            indice: (r.valor / baseRow.valor) * 100,
            baseYear: baseRow.anio,
          });
        }
      }
      return { mode: 'multi', points: normalized, seriesOpt };
    }

    const pts = filterWin(mapSeries[seriesOpt.key] || []);
    return { mode: 'single', points: pts, seriesOpt };
  });

  defineChart(
    main,
    'evoStatus',
    '#ov-evo-status',
    (evo) => {
      const el = document.createElement('div');
      if (!evo.points.length) {
        el.textContent = 'Sin registros para este periodo.';
        return el;
      }
      if (evo.mode === 'multi') {
        const years = evo.points.map((d) => d.anio);
        el.textContent = `Comparativo ${Math.min(...years)}–${Math.max(...years)} (primer año con datos = 100).`;
        return el;
      }
      const total = evo.points.reduce((s, d) => s + d.valor, 0);
      const peak = evo.points.reduce((best, d) => (d.valor > best.valor ? d : best), evo.points[0]);
      const first = evo.points[0];
      const last = evo.points[evo.points.length - 1];
      const delta = first.valor > 0 ? ((last.valor - first.valor) / first.valor) * 100 : null;
      el.textContent = `Total ${first.anio}–${last.anio}: ${fmtInt(total)} · Máximo: ${fmtInt(peak.valor)} (${peak.anio}) · Variación: ${fmtSignedPct(delta)}.`;
      return el;
    },
    ['evoPoints'],
  );

  defineChart(
    main,
    'evoChart',
    '#ov-evo-chart',
    (evo, width) => {
      const w = Math.max(280, Math.min(width - 48, 1220));
      const compact = w < 520;
      if (!evo.points.length) {
        const p = document.createElement('p');
        p.className = 'ojs-status';
        p.textContent = 'No hay datos disponibles para esta selección.';
        return p;
      }

      if (evo.mode === 'multi') {
        const ticks = buildIntegerYearTicks(evo.points.map((d) => d.anio), compact);
        return Plot.plot({
          width: w,
          height: 310,
          marginTop: 18,
          marginRight: 24,
          marginBottom: 34,
          marginLeft: 52,
          style: { ...PLOT_STYLE, fontSize: compact ? '10.5px' : '11.5px' },
          color: {
            legend: true,
            domain: ['Feminicidios', 'Violencia (Ley 348)', 'Infanticidios', 'Huérfanos'],
            range: [PALETTE.danger, PALETTE.primary, PALETTE.accent, PALETTE.purple],
          },
          x: {
            label: null,
            ticks,
            tickFormat: (d) => String(Math.round(d)),
          },
          y: {
            label: 'Índice (base 100)',
            grid: true,
            zero: true,
          },
          marks: [
            Plot.ruleY([100], { stroke: PALETTE.muted, strokeDasharray: '4,4' }),
            Plot.lineY(evo.points, {
              x: 'anio',
              y: 'indice',
              stroke: 'serie',
              strokeWidth: 2.2,
              curve: 'monotone-x',
            }),
            Plot.dot(evo.points, {
              x: 'anio',
              y: 'indice',
              fill: 'serie',
              r: 3.5,
              tip: true,
              title: (d) =>
                `${d.serie} (${d.anio})\nCasos: ${fmtInt(d.valor)}\nÍndice: ${fmtDec(d.indice, 1)}`,
            }),
          ],
        });
      }

      const maxVal = Math.max(...evo.points.map((d) => d.valor), 1);
      const ticks = buildIntegerYearTicks(evo.points.map((d) => d.anio), compact);

      return Plot.plot({
        width: w,
        height: 300,
        marginTop: 22,
        marginRight: 22,
        marginBottom: 34,
        marginLeft: maxVal >= 10000 ? 64 : 48,
        style: { ...PLOT_STYLE, fontSize: compact ? '10.5px' : '11.5px' },
        x: {
          label: null,
          ticks,
          tickFormat: (d) => String(Math.round(d)),
        },
        y: {
          label: 'Casos',
          grid: true,
          domain: [0, maxVal * 1.14],
        },
        marks: [
          Plot.areaY(evo.points, {
            x: 'anio',
            y: 'valor',
            fill: evo.seriesOpt.color,
            fillOpacity: 0.08,
            curve: 'monotone-x',
          }),
          Plot.lineY(evo.points, {
            x: 'anio',
            y: 'valor',
            stroke: evo.seriesOpt.color,
            strokeWidth: 2.4,
            curve: 'monotone-x',
          }),
          Plot.dot(evo.points, {
            x: 'anio',
            y: 'valor',
            fill: evo.seriesOpt.color,
            r: 4,
            tip: true,
            title: (d) => `${evo.seriesOpt.label}\nAño ${d.anio}: ${fmtInt(d.valor)}`,
          }),
          ...(!compact
            ? [
                Plot.text(evo.points, {
                  x: 'anio',
                  y: 'valor',
                  text: (d) => fmtInt(d.valor),
                  dy: -11,
                  fontSize: 10.5,
                  fill: PALETTE.dark,
                }),
              ]
            : []),
        ],
      });
    },
    ['evoPoints', 'width'],
  );

  // Panel 2 & 3: Mapa + Departamentos
  const DEPT_METRICS = [
    {
      key: 'ley348',
      label: 'Denuncias de violencia (Ley 348)',
      fmt: (v) => fmtInt(v),
      color: PALETTE.primary,
      scheme: 'Blues',
      unit: 'Denuncias (2013–2026)',
    },
    {
      key: 'tasa_ley348_acum_100k',
      label: 'Tasa de denuncias por 100 mil hab.',
      fmt: (v) => fmtDec(v, 1),
      color: PALETTE.primaryDark,
      scheme: 'Blues',
      unit: 'Por 100 mil habitantes',
    },
    {
      key: 'feminicidios',
      label: 'Feminicidios',
      fmt: (v) => fmtInt(v),
      color: PALETTE.danger,
      scheme: 'OrRd',
      unit: 'Casos (2013–2026)',
    },
    {
      key: 'feminicidios_por_100k_hab',
      label: 'Tasa de feminicidios por 100 mil hab.',
      fmt: (v) => fmtDec(v, 2),
      color: PALETTE.danger,
      scheme: 'OrRd',
      unit: 'Por 100 mil habitantes',
    },
    {
      key: 'oficinas_fisicas',
      label: 'Oficinas de atención',
      fmt: (v) => fmtInt(v),
      color: PALETTE.green,
      scheme: 'Greens',
      unit: 'Oficinas presenciales',
    },
    {
      key: 'oficinas_por_100k_hab',
      label: 'Oficinas por 100 mil hab.',
      fmt: (v) => fmtDec(v, 2),
      color: PALETTE.green,
      scheme: 'Greens',
      unit: 'Por 100 mil habitantes',
    },
  ];

  defineView(main, 'deptMetric', '#ov-dept-metric', () =>
    Inputs.select(DEPT_METRICS, {
      label: 'Indicador',
      format: (d) => d.label,
      value: DEPT_METRICS[0],
    }),
  );

  defineChart(
    main,
    'mapChart',
    '#ov-map-chart',
    (data, metric, width) => {
      const w =
        width >= 960
          ? Math.max(280, Math.min(540, Math.floor((width - 96) / 2)))
          : Math.max(280, Math.min(520, width - 48));

      const byIne = new Map(data.deptRanking.map((r) => [r.codigo_ine, r]));
      const byName = new Map(
        data.deptRanking.map((r) => [String(r.departamento || '').toLowerCase(), r]),
      );

      const features = (boliviaDeptos.features || []).map((f) => {
        const ine = String(f.properties?.codigo_ine || f.properties?.id || '');
        const rawName = String(f.properties?.departamento || f.properties?.name || '');
        const row = byIne.get(ine) || byName.get(rawName.toLowerCase());
        const val = row ? (row[metric.key] ?? 0) : 0;
        const [cx, cy] = d3.geoCentroid(f);
        return {
          ...f,
          properties: {
            ...f.properties,
            nombre: row?.departamento || rawName,
            valor: val,
            cx,
            cy,
          },
        };
      });

      const maxVal = Math.max(...features.map((f) => f.properties.valor), 1);

      return Plot.plot({
        width: w,
        height: 360,
        marginTop: 8,
        marginBottom: 8,
        marginLeft: 18,
        marginRight: 12,
        style: PLOT_STYLE,
        projection: {
          type: 'mercator',
          domain: boliviaDeptos,
        },
        color: {
          type: 'linear',
          scheme: metric.scheme,
          domain: [0, maxVal],
          legend: true,
          label: metric.unit,
        },
        marks: [
          Plot.geo(features, {
            fill: (d) => d.properties.valor,
            stroke: '#FFFFFF',
            strokeWidth: 1.4,
            tip: true,
            title: (d) => `${d.properties.nombre}\n${metric.label}: ${metric.fmt(d.properties.valor)}`,
          }),
          Plot.text(features, {
            x: (d) => d.properties.cx,
            y: (d) => d.properties.cy,
            text: (d) => `${d.properties.nombre}\n${metric.fmt(d.properties.valor)}`,
            fontSize: w < 380 ? 8.5 : 9.5,
            fontWeight: 600,
            fill: (d) => (d.properties.valor > maxVal * 0.52 ? '#FFFFFF' : '#16181A'),
            stroke: (d) => (d.properties.valor > maxVal * 0.52 ? 'rgba(22,24,26,0.45)' : 'rgba(255,255,255,0.75)'),
            strokeWidth: 2,
            paintOrder: 'stroke',
          }),
        ],
      });
    },
    ['overviewData', 'deptMetric', 'width'],
  );

  defineChart(
    main,
    'deptStatus',
    '#ov-dept-status',
    (data, metric) => {
      const el = document.createElement('div');
      const sorted = [...data.deptRanking].sort(
        (a, b) => (b[metric.key] ?? 0) - (a[metric.key] ?? 0),
      );
      const top = sorted[0];
      const low = sorted[sorted.length - 1];
      el.textContent = `Mayor: ${top.departamento} (${metric.fmt(top[metric.key])}) · Menor: ${low.departamento} (${metric.fmt(low[metric.key])}).`;
      return el;
    },
    ['overviewData', 'deptMetric'],
  );

  defineChart(
    main,
    'deptChart',
    '#ov-dept-chart',
    (data, metric, width) => {
      const w =
        width >= 960
          ? Math.max(280, Math.floor((width - 96) / 2))
          : Math.max(280, width - 48);
      const rows = [...data.deptRanking].sort(
        (a, b) => (b[metric.key] ?? 0) - (a[metric.key] ?? 0),
      );
      const maxVal = Math.max(...rows.map((r) => r[metric.key] ?? 0), 1);
      const compact = w < 440;

      return Plot.plot({
        width: w,
        height: 340,
        marginTop: 12,
        marginRight: 64,
        marginBottom: 34,
        marginLeft: compact ? 88 : 98,
        style: { ...PLOT_STYLE, fontSize: compact ? '10.5px' : '11.5px' },
        x: {
          label: metric.unit,
          grid: true,
          domain: [0, maxVal * 1.18],
        },
        y: {
          label: null,
          domain: rows.map((r) => r.departamento),
        },
        marks: [
          Plot.barX(rows, {
            x: metric.key,
            y: 'departamento',
            fill: metric.color,
            rx: 2,
            tip: true,
            title: (d) =>
              `${d.departamento}\n${metric.label}: ${metric.fmt(d[metric.key])}\nPoblación: ${fmtInt(d.poblacion_2024)}\nOficinas: ${fmtInt(d.oficinas_fisicas)}`,
          }),
          Plot.text(rows, {
            x: metric.key,
            y: 'departamento',
            text: (d) => metric.fmt(d[metric.key]),
            textAnchor: 'start',
            dx: 6,
            fontSize: compact ? 10 : 11,
            fill: PALETTE.dark,
          }),
        ],
      });
    },
    ['overviewData', 'deptMetric', 'width'],
  );
}
