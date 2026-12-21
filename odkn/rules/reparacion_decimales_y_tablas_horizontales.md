---
type: Rule
title: 'Regla: Reparación de Errores de Millar, Tablas Horizontales y Exclusiones'
description: Registro normativo de todas las reparaciones numéricas verificadas, desempaquetado de tablas horizontales y exclusión de páginas rotas o no editoriales.
status: draft
tags:
- rule
- calidad-datos
- reparacion-numerica
- exclusiones
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_portal
  title: Observatorio de Justicia y Género — Órgano Judicial de Bolivia
  resource: https://obs.organojudicial.gob.bo/
  author: org:organo-judicial-bo
x-odkn:
  relations:
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/infanticidios.md
  - predicate: skos:related
    path: /datasets/capacitaciones_eje.md
  - predicate: skos:related
    path: /datasets/auditorias_juridicas.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
---

# Regla: Reparación de Errores de Millar, Tablas Horizontales y Exclusiones

Documenta las reglas deterministas aplicadas durante la transformación y registradas en `data/processed/reconciliation_report.json`:

1. **Reparación de errores decimales/truncamiento en Ley N° 348 (7 anomalías):** `9.22 -> 9,220` (La Paz 2017, `chart_90`), `691 -> 6,910` (Cochabamba 2017, `chart_90`), `1.84 -> 1,840` (Chuquisaca 2018, `chart_101`), `17 -> 1,702` (Beni 2020, `chart_123`), `1.33 -> 1,330` (Oruro 2021, `chart_134`), `2.54 -> 2,540` (Chuquisaca 2022, `chart_285`) y `185 -> 1,850` (Bolivia Violación 2014, `chart_39`), más 4 reconciliaciones de suma nacional (`chart_67`, `chart_111`, `chart_122`, `chart_133`).
2. **Separadores españoles de millar en EJE (`wdtable_29`):** 6 reparaciones `'1.178' -> 1178` (2016–2021), manteniendo documentada la suma de cargos activos `1,188` en 2017–2021.
3. **Tablas horizontales y encabezados duplicados:** segmentación posicional de subtablas empaquetadas en `wdtable_25` (Infanticidios) y `wdtable_26`/`27` (Acoso Político), y desambiguación de columnas duplicadas en `wdtable_28` (Auditorías Jurídicas).
4. **Exclusiones y saneamiento:** se excluyen 11 rutas rotas o de prueba (`/indicadores-personal-tcp/`, `/indicador-violencia-sexual/`, etc.), 3,718 entradas de noticias y 17 entradas promocionales externas ajenas al Observatorio; se depuran 32 bloques promocionales inyectados en publicaciones.html y las 5 fichas self_linked DLP y se sanean caracteres invisibles y prefijos de fórmula en `biblioteca_juridica`.

Fuente institucional de referencia[^obs_portal].
