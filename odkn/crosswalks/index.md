# Correspondencias XKOS (`crosswalks/`)

8 tablas deterministas (`1:1`, `N:1` y `1:0` explícito; cero pesos `1:N` inventados) que enlazan el Observatorio con `datos-bo/ine-dpa`, `obscd` y clasificaciones canónicas internas.

- [Crosswalk: Etiquetas Departamentales OBS → INE-DPA (01-09)](./obs_departamentos_a_ine_dpa.md) (29 filas)
- [Crosswalk: Municipios y Localidades OBS → INE-DPA (6 Dígitos DDPPMM)](./obs_municipios_a_ine_dpa.md) (138 filas)
- [Crosswalk: Delitos de Género OBS → OBSCD (dim_delitos)](./obs_delitos_a_obscd.md) (37 filas)
- [Crosswalk Longitudinal: Ley N° 348 Esquema 2026 → Base 2013-2025](./obs_ley348_2013_2025_a_2026.md) (29 filas)
- [Crosswalk: Relación Víctima-Agresor OBS → OBSCD (dim_demografia REL:*)](./obs_relacion_agresor_a_obscd.md) (24 filas)
- [Crosswalk: Rangos Etarios OBS → OBSCD (dim_demografia EDAD:*)](./obs_edad_a_obscd.md) (31 filas)
- [Crosswalk Interno: Estados Procesales Crudos → estados_causa_judicial](./obs_estados_causa_canonico.md) (50 filas)
- [Crosswalk Interno: Causas de Muerte Crudas → causas_muerte_violenta](./obs_causa_muerte_canonico.md) (38 filas)
