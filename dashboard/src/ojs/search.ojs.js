import { fetchJson, fmtInt, getBaseUrl, safeHref } from './runtime.js';

const FRIENDLY_TITLES = {
  feminicidios_series: 'Feminicidios',
  huerfanos_feminicidio: 'Huérfanos',
  feminicidios_microdatos_st: 'Detalle de feminicidios',
  delitos_ley348: 'Violencia de género (Ley 348)',
  infanticidios: 'Infanticidios',
  acoso_politico: 'Acoso político',
  trata_y_trafico: 'Trata y tráfico',
  auditorias_juridicas: 'Auditorías judiciales',
  capacitaciones_eje: 'Capacitaciones',
  personal_tcp: 'Personal del Tribunal Constitucional',
  biblioteca_juridica: 'Biblioteca jurídica',
  concurso_sentencias: 'Sentencias premiadas',
  jurisprudencia_tsj_tcp: 'Jurisprudencia',
  publicaciones_dlp: 'Publicaciones',
  directorio_atencion: 'Oficinas de atención',
};

const FEATURED_TABLES = [
  'delitos_ley348',
  'feminicidios_series',
  'infanticidios',
  'directorio_atencion',
  'biblioteca_juridica',
];

let cachedIndexPromise = null;

function normalizeText(value) {
  return String(value ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim();
}

function buildRoutes(base) {
  return [
    {
      kind: 'Sección',
      title: 'Resumen',
      subtitle: 'Panorama nacional de denuncias, feminicidios y atención a víctimas',
      href: `${base}`,
      searchText: normalizeText('Resumen inicio panorama nacional denuncias feminicidios mapa departamentos'),
      titleNorm: normalizeText('Resumen'),
      slugNorm: 'resumen',
      priority: 1,
    },
    {
      kind: 'Sección',
      title: 'Indicadores',
      subtitle: 'Feminicidios, violencia de género, infanticidios, acoso político y trata',
      href: `${base}indicadores/`,
      searchText: normalizeText(
        'Indicadores feminicidios huerfanos violencia ley 348 infanticidios acoso politico trata trafico auditorias capacitaciones personal',
      ),
      titleNorm: normalizeText('Indicadores'),
      slugNorm: 'indicadores',
      priority: 1,
    },
    {
      kind: 'Sección',
      title: 'Territorio',
      subtitle: 'Departamentos, municipios y mapa de oficinas de atención',
      href: `${base}territorio/`,
      searchText: normalizeText(
        'Territorio mapa Bolivia departamentos municipios oficinas directorio atencion felcv sepdavi sepdep fiscalia',
      ),
      titleNorm: normalizeText('Territorio'),
      slugNorm: 'territorio',
      priority: 1,
    },
    {
      kind: 'Sección',
      title: 'Documentos',
      subtitle: 'Biblioteca jurídica, jurisprudencia, sentencias y publicaciones',
      href: `${base}repositorios/`,
      searchText: normalizeText(
        'Documentos biblioteca juridica jurisprudencia sentencias publicaciones normas derechos humanos',
      ),
      titleNorm: normalizeText('Documentos'),
      slugNorm: 'documentos',
      priority: 1,
    },
    {
      kind: 'Sección',
      title: 'Datos',
      subtitle: 'Consulta, filtros, gráficos y descarga de las 15 tablas temáticas',
      href: `${base}datos/`,
      searchText: normalizeText('Datos tablas buscar filtrar ordenar descargar registros'),
      titleNorm: normalizeText('Datos'),
      slugNorm: 'datos',
      priority: 1,
    },
  ];
}

async function loadSearchIndex() {
  if (!cachedIndexPromise) {
    cachedIndexPromise = fetchJson('manifest.json')
      .then((manifest) => {
        const base = getBaseUrl();
        const routes = buildRoutes(base);

        const tables = (manifest?.tables || [])
          .filter((t) => t.category === 'dataset')
          .map((t) => {
            const title = FRIENDLY_TITLES[t.id] || t.title || t.id;
            const range = t.temporal_range ? ` · ${t.temporal_range}` : '';
            return {
              kind: 'Tabla',
              title,
              subtitle: `${fmtInt(t.rows)} registros${range}`,
              href: `${base}datos/?table=${encodeURIComponent(t.id)}`,
              searchText: normalizeText(`${title} ${t.title || ''} ${t.temporal_range || ''}`),
              titleNorm: normalizeText(title),
              slugNorm: normalizeText(title),
              tableId: t.id,
              priority: 2,
            };
          });

        const items = [...routes, ...tables];
        const tableById = new Map(tables.map((t) => [t.tableId, t]));
        const quickAccess = [
          ...routes,
          ...FEATURED_TABLES.map((id) => tableById.get(id)).filter(Boolean),
        ];

        return {
          items,
          quickAccess,
          counts: {
            routes: routes.length,
            tables: tables.length,
          },
        };
      })
      .catch((err) => {
        cachedIndexPromise = null;
        throw err;
      });
  }
  return cachedIndexPromise;
}

function scoreItem(item, fullQuery, tokens) {
  for (const tok of tokens) {
    if (!item.searchText.includes(tok)) return -1;
  }
  let score = 100 - item.priority * 10;
  if (item.titleNorm === fullQuery) score += 180;
  else if (item.titleNorm.startsWith(fullQuery)) score += 100;
  else if (item.titleNorm.includes(fullQuery)) score += 50;
  return score;
}

export function initGlobalSearch({ dialog, input, statusEl, resultsEl }) {
  if (!dialog || !input || !resultsEl) return;
  if (dialog.dataset.searchBound === 'true') return;
  dialog.dataset.searchBound = 'true';

  let indexData = null;
  let activeIdx = -1;
  let renderedLinks = [];

  const setActiveIndex = (nextIdx) => {
    if (renderedLinks.length === 0) {
      activeIdx = -1;
      return;
    }
    const clamped =
      ((nextIdx % renderedLinks.length) + renderedLinks.length) %
      renderedLinks.length;
    renderedLinks.forEach((link, idx) => {
      const isActive = idx === clamped;
      link.classList.toggle('is-active', isActive);
      if (isActive) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    });
    activeIdx = clamped;
    renderedLinks[activeIdx]?.scrollIntoView({ block: 'nearest' });
  };

  const renderListItems = (list) => {
    resultsEl.replaceChildren();
    renderedLinks = [];
    for (const item of list) {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.className = 'search-result-link';
      a.href = safeHref(item.href);

      const kind = document.createElement('span');
      kind.className = 'search-result-kind';
      kind.textContent = item.kind;

      const title = document.createElement('span');
      title.className = 'search-result-title';
      title.textContent = item.title;

      const sub = document.createElement('span');
      sub.className = 'search-result-sub';
      sub.textContent = item.subtitle;

      a.append(kind, title, sub);
      a.addEventListener('click', () => {
        if (dialog.open) dialog.close();
      });
      li.appendChild(a);
      resultsEl.appendChild(li);
      renderedLinks.push(a);
    }
  };

  const renderResults = (queryRaw) => {
    resultsEl.replaceChildren();
    renderedLinks = [];
    activeIdx = -1;
    if (!indexData) return;

    const trimmed = String(queryRaw ?? '').trim();
    const normQuery = normalizeText(trimmed);

    if (!trimmed) {
      if (statusEl) {
        statusEl.textContent = `${indexData.counts.routes} secciones y ${indexData.counts.tables} tablas disponibles.`;
      }
      renderListItems(indexData.quickAccess);
      return;
    }

    const tokens = normQuery.split(/\s+/).filter(Boolean);
    const matched = [];
    for (const item of indexData.items) {
      const score = scoreItem(item, normQuery, tokens);
      if (score >= 0) matched.push({ item, score });
    }
    matched.sort((a, b) => b.score - a.score || a.item.title.localeCompare(b.item.title, 'es'));

    if (matched.length === 0) {
      if (statusEl) statusEl.textContent = `Sin resultados para «${trimmed}».`;
      return;
    }

    const top = matched.slice(0, 18).map((m) => m.item);
    if (statusEl) {
      statusEl.textContent = `${fmtInt(matched.length)} resultado${matched.length === 1 ? '' : 's'}.`;
    }
    renderListItems(top);
    setActiveIndex(0);
  };

  dialog.addEventListener('obs:search-open', async () => {
    if (statusEl) statusEl.textContent = 'Cargando…';
    try {
      indexData = await loadSearchIndex();
      renderResults(input.value);
    } catch {
      if (statusEl) statusEl.textContent = 'No se pudo cargar el índice.';
    }
  });

  input.addEventListener('input', () => renderResults(input.value));

  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActiveIndex(activeIdx + 1);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActiveIndex(activeIdx - 1);
    } else if (event.key === 'Enter' && activeIdx >= 0 && renderedLinks[activeIdx]) {
      event.preventDefault();
      renderedLinks[activeIdx].click();
    }
  });
}
