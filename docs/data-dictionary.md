# Diccionario de datos: SEPA minoristas (v1.1)

**Estado:** cerrado y verificado contra el backfill completo de 7 días en BigQuery.
**Fuentes:** paquetes diarios SEPA (`datos.gob.ar` / Precios Claros; paquete de referencia `2026-12-04`: 16 zips con dato, 325.261 KB comprimidos, 14.736.611 filas leídas) + Anexo II Disposición 55/2016.

---

## 1. Estructura del paquete y diferencia `sepa_1` vs `sepa_2`

- **Ruta interna en el zip diario:** `AAAA-MM-DD/sepa_{1|2}_comercio-sepa-{id_comercio}_{AAAA-MM-DD}_{hh-mm-ss}.zip`. El `id_comercio` y el grupo (`sepa_1` o `sepa_2`) se extraen del nombre del archivo sin descomprimirlo.
- **Composición típica diaria:** entre 15 y 17 zips internos con dato por jornada (medido en run_log sobre los paquetes del 2026-11-29 al 2026-12-13); el 2026-12-04 fueron 16 (11 sepa_1 y 5 sepa_2), guardados sin recomprimir dentro del zip diario. Un zip de 0 KB apareció solo en 3 jornadas (29/11, 30/11 y 01/12); el cargador lo tolera y lo registra como VACIO en run_log.
- **Diferencia entre `sepa_1` y `sepa_2`:** mismo esquema de archivos y misma versión (`comercio_version_sepa = 1.0`). Corresponden a dos cortes horarios de publicación:
  - `sepa_1` (timestamp `09-05-10` en el nombre, modificado ~06:08 local): corte temprano con novedades enviadas hasta ~05:02 hora local.
  - `sepa_2` (timestamp `01-05-08` en el nombre, modificado ~10:05 local): corte rectificatorio/tardío con envíos hasta ~09:30 hora local.
- **Regla de precedencia:** si un mismo `id_comercio` aparece en ambos grupos en el mismo día, prevalece `sepa_2`.

| Grupo | id_comercio | Tamaño (KB) | Codificación | ultima_actualizacion (2026-12-04) | Filas prod. | % EAN=1 |
|---|---|---:|---|---|---:|---:|
| sepa_1 | 3 | 72 | utf-8-sig | 2026-12-03T16:00:02-03:00 | 8.915 | 82,8% |
| sepa_1 | 4 | 7 | utf-8-sig | 2026-12-03T16:00:04-03:00 | 255 | 82,7% |
| sepa_1 | 8 | 876 | utf-8-sig | 2026-12-03T16:30:32-03:00 | 41.870 | 97,6% |
| sepa_1 | 9 | 6.746 | utf-8-sig | 2026-12-04T05:02:40-03:00 | 1.260.463 | 98,5% |
| sepa_1 | 12 | 8.601 | utf-8 | 2026-12-04T01:12:51-03:00 | 1.081.908 | 93,1% |
| sepa_1 | 13 | 16.605 | utf-8 | 2026-12-04T04:00:07-03:00 | 713.855 | 99,7% |
| sepa_1 | 15 | 97.463 | utf-8 | 2026-12-04T03:30:38-03:00 | 4.318.804 | 100,0% |
| sepa_1 | 20 | 92 | utf-8-sig | 2026-12-03T18:46:12-03:00 | 7.527 | 98,3% |
| sepa_1 | 21 | 901 | utf-8-sig | 2026-12-04T05:00:28-03:00 | 37.771 | 95,2% |
| sepa_1 | 23 | 46 | utf-8 | 2026-12-04T04:00:00-0300 | 6.451 | 99,8% |
| sepa_1 | 47 | 484 | utf-8 | 2025-06-11T21:00:01-03:00 | 19.272 | 100,0% |
| sepa_2 | 2 | 23.270 | utf-8-sig | 2026-12-04T03:59:58-03:00 | 1.027.076 | 99,2% |
| sepa_2 | 5 | 96 | utf-8-sig | 2026-12-04T09:00:03-03:00 | 18.599 | 97,3% |
| sepa_2 | 6 | 483 | utf-8-sig | 2026-12-04T09:30:00-03:00 | 18.356 | 100,0% |
| sepa_2 | 10 | 125.549 | utf-8-sig | 2026-12-04T08:30:02-03:00 | 3.516.110 | 98,1% |
| sepa_2 | 11 | 43.975 | utf-8 | 2021-04-03T12:53:43-03:00 | 2.652.310 | 100,0% |

---

## 2. Formato y reglas de parseo

| Aspecto | Especificación verificada |
|---|---|
| Separador de campos | `\|` (pipe) |
| Encabezado | Primera línea de cada CSV |
| Pie de archivo | Línea en blanco + `Ultima actualización: <ISO 8601>` (variantes con/sin tilde y mayúsculas). Se descarta toda fila cuya cantidad de campos difiera del encabezado. |
| Codificación | Mixta: `utf-8-sig` (con BOM) y `utf-8` (sin BOM). Se detecta leyendo los primeros 4.096 bytes antes de abrir el stream. Si los bytes no son UTF-8 válido, el cargador cae a cp1252. |
| Decimales | Punto (`.`). Algunas cadenas omiten el cero inicial (`.60`, `.01`). |
| IDs y texto | `id_comercio`, `id_bandera`, `id_sucursal` e `id_producto` se almacenan siempre como `STRING` para conservar ceros a la izquierda (`0000077949677`). Se aplica `.strip()` y `''` pasa a `NULL`. |
| Timestamps | ISO 8601 con offset `-03:00` o `-0300` sin dos puntos (comercio 23), normalizado a `-03:00`. |

---

## 3. Claves y granularidad

| Entidad | Clave primaria | Nota |
|---|---|---|
| Cadena / Bandera | `(fecha_paquete, id_comercio, id_bandera)` | Unidad de análisis de competencia. Ej.: Cencosud (9) tiene 3 banderas (Vea, Disco, Jumbo); INC S.A. (10) tiene 4 (Hipermercado Carrefour, Maxi, Market, Express). |
| Sucursal | `(fecha_paquete, id_comercio, id_bandera, id_sucursal)` | Clave compuesta para evitar colisiones de `id_sucursal` entre cadenas. |
| Precio diario | `(fecha_paquete, id_comercio, id_bandera, id_sucursal, ean)` | Grano de `fact_precios`. |
| Producto comparable | `id_producto` (EAN de 13 dígitos) | Comparable entre cadenas **únicamente** cuando `productos_ean = '1'`. |

---

## 4. Esquema de los CSV fuente

**Cómo leer las tablas:** "Tipo BQ" es el tipo con que se interpreta cada columna. Las columnas marcadas como "Excluida de BigQuery" se leen o se descartan en el cargador, pero **no se guardan** en ninguna tabla. Los nombres de las columnas que sí se guardan, y los campos derivados, están en la sección 6.

### `comercio.csv` (8 columnas)

| # | Columna | Tipo BQ | Ejemplo | Observación |
|---:|---|---|---|---|
| 1 | `id_comercio` | STRING | `10` | Identificador del comercio |
| 2 | `id_bandera` | STRING | `1` | Identificador de bandera dentro del comercio |
| 3 | `comercio_cuit` | STRING | `30687310434` | 11 dígitos sin guiones |
| 4 | `comercio_razon_social` | STRING | `INC S.A.` | Razón social legal |
| 5 | `comercio_bandera_nombre` | STRING | `Hipermercado Carrefour` | Nombre comercial de la bandera |
| 6 | `comercio_bandera_url` | STRING | `www.carrefour.com.ar` | Puede venir vacío |
| 7 | `comercio_ultima_actualizacion` | TIMESTAMP | `2026-12-04T08:30:02-03:00` | Puede traer fechas de años previos en comercios congelados (ej. comercio 11: `2021-04-03`, comercio 47: `2025-06-11`) |
| 8 | `comercio_version_sepa` | STRING | `1.0` | Versión del formato. Excluida de BigQuery. |

### `sucursales.csv` (21 columnas)

| # | Columna | Tipo BQ | Observación |
|---:|---|---|---|
| 1-3 | `id_comercio`, `id_bandera`, `id_sucursal` | STRING | Clave compuesta de sucursal |
| 4 | `sucursales_nombre` | STRING | Nombre de fantasía de la tienda |
| 5 | `sucursales_tipo` | STRING | `Supermercado`, `Autoservicio`, `Hipermercado` |
| 6 | `sucursales_calle` | STRING | Puede incluir altura duplicada (ej. `Cacheuta 4419`) |
| 7 | `sucursales_numero` | STRING | `0` cuando no aplica |
| 8 | `sucursales_latitud` | FLOAT64 | Decimal estándar (`-34.612145`) |
| 9 | `sucursales_longitud` | FLOAT64 | Decimal estándar (`-58.480997`) |
| 10 | `sucursales_observaciones` | STRING | Excluida de BigQuery |
| 11 | `sucursales_barrio` | STRING | Excluida de BigQuery (incompleta entre cadenas) |
| 12 | `sucursales_codigo_postal` | STRING | Código postal |
| 13 | `sucursales_localidad` | STRING | Texto libre no normalizado (`CAPITAL FEDERAL` vs `Ciudad Autónoma de Buenos Aires`) |
| 14 | `sucursales_provincia` | STRING | Código ISO 3166-2 (`AR-B`, `AR-C`). Contiene errores de carga (ej. sucursal 504 de Córdoba en Carrefour marcada como `AR-C`). |
| 15-21 | `sucursales_{lunes..domingo}_horario_atencion` | STRING | Excluidas de BigQuery |

### `productos.csv` (17 columnas)

| # | Columna | Tipo BQ | Observación |
|---:|---|---|---|
| 1-3 | `id_comercio`, `id_bandera`, `id_sucursal` | STRING | Clave de sucursal |
| 4 | `id_producto` | STRING | EAN-13 cuando `productos_ean = '1'`, código interno cuando es `'0'`. Se guarda como `ean` solo si pertenece a la canasta. |
| 5 | `productos_ean` | STRING | `'1'` = EAN/UPC estándar; `'0'` = código interno del comercio. Se usa solo como filtro (se descartan las filas con `'0'`); no se guarda. |
| 6 | `productos_descripcion` | STRING | Descripción libre informada por la cadena |
| 7 | `productos_cantidad_presentacion` | FLOAT64 | Ej. `1`, `1.00`. Excluida de BigQuery. |
| 8 | `productos_unidad_medida_presentacion` | STRING | No normalizada (`UNI`, `lt.`, `Kg`, `kgm`, `unidad`). Excluida de BigQuery. |
| 9 | `productos_marca` | STRING | Puede venir vacía o como `SIN MARCA`. Excluida de BigQuery: la marca de `dim_productos` sale de `config/canasta_ean.csv`. |
| 10 | `productos_precio_lista` | FLOAT64 | Precio regular de góndola |
| 11 | `productos_precio_referencia` | FLOAT64 | Precio por unidad de medida de referencia. Como `productos_cantidad_referencia` no se guarda, este valor se interpreta solo junto con `unidad_referencia` y no es comparable entre cadenas sin conocer la cantidad. |
| 12 | `productos_cantidad_referencia` | FLOAT64 | Ej. `40`, `400`, `1`. Excluida de BigQuery. |
| 13 | `productos_unidad_medida_referencia` | STRING | `GRM`, `CM3`, `kgm`, `LTR` |
| 14 | `productos_precio_unitario_promo1` | FLOAT64 | Precio unitario final con promoción general aplicada |
| 15 | `productos_leyenda_promo1` | STRING | Texto libre con vigencia/condición (ej. `DEL 30/11/2026 AL 06/12/2026`) |
| 16 | `productos_precio_unitario_promo2` | FLOAT64 | Segunda promoción (puede estar condicionada a medio de pago o fidelidad; no comparable con `promo1`) |
| 17 | `productos_leyenda_promo2` | STRING | Texto libre con condición de `promo2` |

---

## 5. Reglas de negocio, cobertura verificada (7 días) y calidad

- **Fecha del dato y vigencia:** `productos.csv` no incluye fecha por fila; la fecha del precio es `fecha_paquete` (`AAAA-MM-DD`). Se calcula `datos_vigentes = TRUE` cuando `DATE(ultima_actualizacion) >= DATE_SUB(fecha_paquete, INTERVAL 7 DAY)`, aislando comercios con datos congelados (comercio 11 de `2021-04-03` y comercio 47 de `2025-06-11`).
- **Filtro geográfico:** `sucursales_provincia IN ('AR-B', 'AR-C')` **y** coordenadas dentro de:
  - **AMBA + Gran La Plata:** `lat BETWEEN -35.10 AND -34.25` AND `lon BETWEEN -59.00 AND -57.80` (subzonas derivadas: `CABA`, `GBA`, `La Plata`).
  - **Mar del Plata:** `lat BETWEEN -38.20 AND -37.85` AND `lon BETWEEN -57.80 AND -57.45` (subzona derivada: `Mar del Plata`).
- **Canasta:** 23 EAN curados en `config/canasta_ean.csv` repartidos en 4 categorías (`Lácteos`, `Almacén básico`, `Bebidas sin alcohol`, `Limpieza`).
- **Hallazgos del backfill semanal (7 particiones):**
  - Cobertura de sucursales en zona: `1.822` a `1.831` sucursales/día en 6 jornadas y `1.613` en la jornada donde un comercio llegó vacío.
  - Entre `29` y `64` sucursales/día en zona (formatos chicos/cercanía) informan catálogo sin ninguno de los 23 EAN de la canasta.
  - Promociones: `48.360` filas con promoción en los 7 días (`1.928` a `9.300` por día), con `0` precios inválidos y `0` promociones fuera de rango (`precio_promo1 >= precio_lista`).

---

## 6. Correspondencia con BigQuery y campos derivados

### 6.1. Columnas del CSV que se guardan y cómo se llaman

| CSV | Columna de origen | Tabla de BigQuery | Columna destino |
|---|---|---|---|
| `comercio.csv` | `comercio_cuit` | `dim_comercios` | `cuit` |
| `comercio.csv` | `comercio_razon_social` | `dim_comercios` | `razon_social` |
| `comercio.csv` | `comercio_bandera_nombre` | `dim_comercios` | `bandera_nombre` |
| `comercio.csv` | `comercio_bandera_url` | `dim_comercios` | `bandera_url` |
| `comercio.csv` | `comercio_ultima_actualizacion` | `dim_comercios` | `ultima_actualizacion` |
| `sucursales.csv` | `sucursales_nombre`, `sucursales_tipo`, `sucursales_calle`, `sucursales_numero` | `dim_sucursales` | `nombre`, `tipo`, `calle`, `numero` |
| `sucursales.csv` | `sucursales_latitud`, `sucursales_longitud` | `dim_sucursales` | `latitud`, `longitud` |
| `sucursales.csv` | `sucursales_codigo_postal`, `sucursales_localidad`, `sucursales_provincia` | `dim_sucursales` | `codigo_postal`, `localidad`, `provincia` |
| `productos.csv` | `id_producto` (si `productos_ean = '1'` y está en la canasta) | `fact_precios` | `ean` |
| `productos.csv` | `productos_descripcion` | `fact_precios` | `descripcion_cadena` |
| `productos.csv` | `productos_precio_lista` | `fact_precios` | `precio_lista` |
| `productos.csv` | `productos_precio_referencia`, `productos_unidad_medida_referencia` | `fact_precios` | `precio_referencia`, `unidad_referencia` |
| `productos.csv` | `productos_precio_unitario_promo1`, `productos_leyenda_promo1` | `fact_precios` | `precio_promo1`, `leyenda_promo1` |
| `productos.csv` | `productos_precio_unitario_promo2`, `productos_leyenda_promo2` | `fact_precios` | `precio_promo2`, `leyenda_promo2` |

Las claves `id_comercio`, `id_bandera` e `id_sucursal` se guardan con el mismo nombre en todas las tablas. `dim_productos` no sale de los CSV de SEPA: se carga completa desde `config/canasta_ean.csv` en cada corrida.

### 6.2. Campos derivados en las tablas

| Campo | Tabla | Regla |
|---|---|---|
| `fecha_paquete` | todas, salvo `dim_productos` | Fecha del paquete diario procesado; es la columna de partición. |
| `subzona` | `dim_sucursales` | `CABA`, `GBA`, `La Plata` o `Mar del Plata`, según provincia y cajas de coordenadas (sección 5). Las sucursales fuera de la zona no se guardan. |
| `datos_vigentes` | `dim_comercios`, `fact_precios` | `TRUE` si la última actualización de la bandera no es anterior a 7 días respecto de `fecha_paquete` (sección 5). En `fact_precios` se hereda de la bandera. |
| `ultima_actualizacion_comercio` | `fact_precios` | `ultima_actualizacion` de la bandera, copiada a cada fila. |
| `tiene_promo` | `fact_precios` | `TRUE` si hay `precio_promo1` o `precio_promo2` mayor que 0, o alguna de las dos leyendas informada. Incluye `promo2`, por lo que no equivale a la promoción general. |
| `descuento_promo1_pct` | `fact_precios` | `(1 − precio_promo1 / precio_lista) × 100`, redondeado a 2 decimales. Solo se calcula si `0 < precio_promo1 < precio_lista`; en otro caso queda vacío. |

### 6.3. Campos derivados en las vistas (`sql/views.sql`)

| Vista | Campo | Regla |
|---|---|---|
| `vw_dim_sucursales` | `sucursal_key` | `id_comercio-id_bandera-id_sucursal` |
| `vw_dim_sucursales` | `bandera_key` | `id_comercio-id_bandera`; unidad de análisis de competencia. |
| `vw_dim_sucursales` | `fecha_ultima_foto` | `fecha_paquete` del último registro vigente de la sucursal. |
| `vw_fact_precios` | `sucursal_key` | Igual que en `vw_dim_sucursales`; es la clave de relación. |
| `vw_fact_precios` | `tiene_promo1` | `TRUE` si `precio_promo1` no es nulo. |
| `vw_fact_precios` | `tiene_promo2` | `TRUE` si `precio_promo2` no es nulo. |
| `vw_dim_productos` | `banderas_con_dato` | Banderas distintas con al menos un precio del EAN en la zona. |
| `vw_dim_productos` | `dias_con_dato` | Días (paquetes) distintos con precio del EAN. |
| `vw_dim_productos` | `es_canasta_comparable` | `TRUE` si `banderas_con_dato >= 12` y `dias_con_dato` es igual al total de días de `vw_fact_precios`. |

`vw_fact_precios` solo incluye filas con `datos_vigentes = TRUE` en hechos y comercios, `precio_lista > 0` y sucursal dentro de la zona.

### 6.4. Bitácora de ejecución (`run_log`)

Una fila por zip interno en cada corrida del cargador.

| Campo | Descripción |
|---|---|
| `fecha_ejecucion` | Momento de la corrida (UTC); es igual para todos los zips de una misma corrida. |
| `fecha_paquete` | Fecha del paquete diario. |
| `archivo` | Nombre del zip interno. |
| `id_comercio`, `grupo_sepa` | Extraídos del nombre del archivo (`sepa_1` o `sepa_2`). |
| `tamano_bytes` | Tamaño del zip interno. |
| `filas_leidas` | Filas leídas de los tres CSV del zip, sin contar las descartadas por no tener la cantidad de campos del encabezado. En los zips sin sucursales en la zona (SIN_SUCURSALES_ZONA) no se lee productos.csv, así que solo cuentan los otros dos CSV. |
| `filas_guardadas` | Filas de precios que quedaron en `fact_precios`. |
| `duracion_seg` | Segundos de procesamiento del zip. |
| `estado` | `OK`, `SIN_SUCURSALES_ZONA`, `OMITIDO_SEPA2`, `VACIO` o `ERROR_ZIP`. |
| `error` | En `ERROR_ZIP`, el detalle del error (hasta 500 caracteres); en `VACIO` y `OMITIDO_SEPA2`, el motivo; vacío en `OK` y `SIN_SUCURSALES_ZONA`. |
