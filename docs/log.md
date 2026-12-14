# Bitácora técnica: sepa-price-monitor (Etapas 0 a 3)

- **Repositorio:** `https://github.com/Marco-D-Sosa/sepa-price-monitor`
- **Actualizada:** 2026-12-14
- **Estado:** Etapas 0 a 3 cerradas.

---

## Etapa 0: Definición y preparación (2026-11-17)

### Decisiones de diseño

| Decisión | Resultado |
| :--- | :--- |
| Proyecto | Monitor de precios y promociones de góndola con datos abiertos de SEPA (Precios Claros), en lugar del observatorio de vacantes (alternativa descartada). |
| Pregunta de negocio | ¿Cómo compiten las cadenas en precio y promociones? ¿Qué tan dispersos están los precios del mismo producto entre sucursales? ¿Qué tan frecuentes y profundas son las promociones? |
| Zona | La Plata, GBA y Mar del Plata (además de CABA, que queda dentro del filtro del AMBA). |
| Orquestación | n8n local con Docker Compose en Windows. n8n Cloud queda descartado por el tamaño del paquete diario (~325 MB comprimidos, varios GB descomprimidos). |
| Almacenamiento | Se previó SQLite al inicio y se optó por **BigQuery** para modelar un esquema estrella particionado y clusterizado en la nube. |
| Estructura de desarrollo | Desarrollo incremental dividido en cuatro etapas: definición, ingesta y modelo en BigQuery, orquestación en n8n y visualización en Power BI. |

### Ejecución
- Instalación de Docker Desktop y del contenedor de n8n; creación de la cuenta local.
- Creación del repo `sepa-price-monitor` en GitHub, vinculado a la carpeta local.
- Descarga manual del paquete SEPA del lunes 2026-11-16 para inspeccionar su estructura: carpeta por día con una carpeta comprimida por comercio, cada una con tres CSV (`comercio`, `productos`, `sucursales`).
- Verificación de que el portal conserva solo los últimos 7 días, por lo que la historia empieza cuando se empieza a cargar.

---

## Etapa 1: Preparación de datos y carga a BigQuery

- **Período:** inicio aproximado el 2026-12-01. Fue un proceso de varios días de decisiones y estructuración de la idea antes de empezar a construir. Cierre posterior al paquete de referencia `2026-12-04` y anterior al 2026-12-07.

### 1. Diccionario de datos (`docs/data-dictionary.md`, v1.0)
Estructura del paquete: el 2026-12-04 el paquete tuvo 16 zips internos con dato (11 sepa_1 y 5 sepa_2); luego se midieron entre 15 y 17 por jornada, y un zip de 0 KB apareció solo en 3 jornadas (ver docs/data-dictionary.md). `sepa_1` y `sepa_2` son dos cortes horarios del mismo día; si un comercio aparece en ambos, prevalece `sepa_2`.
- **Parseo:** separador `|`, codificación mixta (`utf-8` y `utf-8-sig`, detectada leyendo los primeros bytes), decimales con punto (algunas cadenas omiten el cero inicial), pie de archivo que se descarta, IDs siempre como `STRING` para conservar ceros a la izquierda y timestamps normalizados a `-03:00`.
- **Claves:** unidad de competencia = bandera (`id_comercio` + `id_bandera`); precio diario a nivel `(fecha_paquete, id_comercio, id_bandera, id_sucursal, ean)`; productos comparables entre cadenas solo con `productos_ean = '1'`.
- **Vigencia:** `productos.csv` no trae fecha por fila; la fecha del precio es `fecha_paquete`. Se marca `datos_vigentes` cuando la última actualización del comercio no supera los 7 días respecto del paquete, para aislar comercios congelados (comercio 11 desde 2021, comercio 47 desde 2025).

### 2. Reglas de zona y canasta
- **Zona:** provincias `AR-B` y `AR-C` más cajas de coordenadas para AMBA + Gran La Plata y para Mar del Plata, con subzonas derivadas (`CABA`, `GBA`, `La Plata`, `Mar del Plata`).
- **Canasta:** 23 EAN curados en `config/canasta_ean.csv`, en 4 categorías (lácteos, almacén básico, bebidas sin alcohol y limpieza). Solo productos con EAN estándar, que son los comparables entre cadenas.

### 3. Modelo en BigQuery (`sql/schema.sql`, dataset `sepa_monitor`)
- `fact_precios` (partición por `fecha_paquete`, cluster por `ean`, `id_comercio`, `id_bandera`),`dim_comercios` y `dim_sucursales` (particionadas por `fecha_paquete`), `dim_productos` (sin partición, se recarga completa en cada corrida) y `run_log` (auditoría por archivo, sin partición).
- Control de calidad en `sql/quality_checks.sql`.

### 4. Cargador (`scripts/sepa_loader.py`)
- Lee los zips internos en streaming, sin extraer el paquete a disco; filtra primero por zona y después por canasta.
- Calcula `tiene_promo` y `descuento_promo1_pct`; aplica la regla de precedencia `sepa_2` sobre `sepa_1`.
- Carga idempotente: fact_precios, dim_comercios y dim_sucursales se reemplazan por partición (WRITE_TRUNCATE) y dim_productos se recarga completa, de modo que reprocesar una fecha no duplica filas; `run_log` se agrega (`WRITE_APPEND`).
- Registra un estado por zip (`OK`, `SIN_SUCURSALES_ZONA`, `OMITIDO_SEPA2`, `VACIO`, `ERROR_ZIP`) y termina con código de salida 1 si hubo errores.

### 5. Backfill y calidad (7 particiones)
- Paquete de referencia `2026-12-04`: 325.261 KB comprimidos y 14.736.611 filas leídas.
- Sucursales en zona: entre 1.822 y 1.831 por día en seis jornadas y 1.613 en la jornada en que un comercio llegó vacío.
- Entre 29 y 64 sucursales por día en zona (formatos chicos) no informan ninguno de los 23 EAN.
- Promociones: 48.360 filas con promoción en los 7 días (entre 1.928 y 9.300 por día), con 0 precios inválidos y 0 promociones fuera de rango.

---

## Etapa 2: Orquestación, mantenimiento y alertas (Docker + n8n)

- **Período:** 2026-12-07 (Etapa 2.1) y 2026-12-08 (Etapa 2.2).
- **Commits:** `2753086` (Etapa 2.1) y `683a1d4` (Etapa 2.2). Los ajustes de la sección 2.3 están integrados en `main` en un commit posterior.

### 2.1. Entorno dockerizado e ingesta incremental
- **Windows 11:** activación de `VirtualMachinePlatform` y WSL2; Docker Desktop con inicio manual.
- **Imagen extendida (`Dockerfile`, `requirements.txt`, `.dockerignore`):** base de n8n con versión fija, más Python 3 y un entorno virtual con `google-cloud-bigquery`, para ejecutar el cargador desde nodos `Execute Command`.
- **`docker-compose.yml`:** contenedor `n8n` en el puerto 5678, zona horaria `America/Argentina/Buenos_Aires`, reinicio automático, datos binarios en disco (`N8N_DEFAULT_BINARY_DATA_MODE=filesystem`), `NODES_EXCLUDE=[]` y acceso a archivos restringido a `/workspace/data`. Volúmenes: `n8n_data` (workflows y credenciales cifradas), `./data` para los zips y montajes de solo lectura para `scripts`, `config/canasta_ean.csv` y la clave de GCP.
- **Credenciales:** la clave JSON de la cuenta de servicio (`sepa-loader-local`, proyecto `sepa-price-monitor`) vive fuera del repo, en `%USERPROFILE%\.gcp\sepa-price-monitor.json`.
- **Workflow `sepa-price-monitor.json`:** dos disparadores (programado y al iniciar la instancia); consulta el catálogo CKAN de SEPA, calcula las fechas que faltan frente a `fact_precios` (ventana de 14 días), descarga solo los zips pendientes, ejecuta el cargador por fecha y lee el resumen en `run_log`.

### 2.2. Resiliencia, retención, alertas y documentación
- **Errores:** workflow `sepa-error-handler.json` (`Error Trigger` + Gmail con OAuth2) enlazado como *Error Workflow*; el correo informa el nodo, el mensaje y el enlace a la ejecución.
- **Retención local:** el nodo `Limpiar ZIPs antiguos` borra de `data/` los zips con 7 o más días, sin tocar el histórico en BigQuery.
- **Alerta de anomalías (v1.1):** compara `precio_lista` vigente entre el último día y el anterior y avisa por correo ante bajas mayores al 15 % o subas mayores al 30 %. Prueba 2026-12-07 contra 2026-12-08: 0 anomalías (umbrales ajustados el 2026-12-13 a bajas de 50 % o más y subas de 100 % o más; ver "Revisión previa a la publicación").
- **Documentación:** `README.md` inicial.

### 2.3. Revisión y ajustes posteriores (2026-12-08 y 2026-12-09)
- **Revisión del repo completo** con estas correcciones:
  - **Falla silenciosa del catálogo:** el nodo `Detectar fechas faltantes` ahora lanza un error si el catálogo no devuelve ninguna fecha, lo que dispara el aviso. Probado: la salida vacía es normal cuando todas las fechas del catálogo (7, una por día de la semana) ya están cargadas; en BigQuery había 10 fechas cargadas, del 29/11 al 08/12.
  - **`Leer resumen run_log`:** "Execute Once" activado y ventana del resumen ampliada, para evitar correos duplicados y resúmenes incompletos en cargas largas.
  - **Hora del trigger diario:** reprogramado a las 13:00 ART, después de la publicación diaria del paquete en el portal.
  - **`README.md` actualizado:** el cargador solo lee el zip y carga a BigQuery (la consulta al catálogo y la descarga las hace n8n); árbol de carpetas completo (`LICENSE`, `quality_checks.sql`, `docs/`); aclaración de `${USERPROFILE}` (solo Windows); sección de decisiones y limitaciones; ejecución manual con `docker exec`.
  - **Autorización de Gmail (OAuth):** app publicada (*In production*) y credencial reconectada en n8n, por lo que la autorización ya no vence a los 7 días.
  - **`docs/runbook.md`:** qué avisos llegan, diagnóstico con `run_log`, cómo reprocesar un día (`docker exec n8n python -u ...`), casos frecuentes y vencimiento de la autorización de Gmail.
- **Prueba de reproceso manual (paquete 2026-12-08):** el cargador funcionó. La salida apareció recién al final porque Python guarda la salida en un buffer sin terminal; la opción `-u` muestra el avance en vivo.

### Decisiones de esta etapa

| Tema | Decisión |
| :--- | :--- |
| Guarda por "día incompleto" | Descartada. El portal sube un único zip completo por día (hacia las 12:00, según una fuente), así que alcanza con atrasar la hora del trigger. |
| Correo en los workflows | Se mantiene el destinatario configurado en los JSON exportados; las credenciales OAuth2 se almacenan cifradas en el volumen de n8n. |
| Vencimiento del sandbox | BigQuery Sandbox: tablas, vistas y particiones vencen a los 60 días y no admite DML. Mitigación adoptada en la etapa 3: vistas regenerables (`sql/views.sql`) y reporte de Power BI en modo importación, que conserva una instantánea de los datos. |

---

## Etapa 3: Vistas analíticas y dashboard (BigQuery + Power BI Desktop)

- **Cierre:** 2026-12-12.
- **Herramientas:** SQL (BigQuery Sandbox), DAX y Power BI Desktop en modo importación.
- **Entregables:** `sql/views.sql`, `powerbi/sepa_price_monitor.pbix` (4 páginas visibles y 2 ocultas), `powerbi/medidas.tmdl`, `powerbi/theme.json` y `powerbi/README.md` (estructura del modelo y catálogo de 67 medidas).

### 3.1. Vistas en BigQuery y modelo en Power BI
- **Vistas regenerables (`sql/views.sql`):** se crean con `CREATE OR REPLACE VIEW`, para poder reconstruirlas ante el vencimiento a 60 días del sandbox, que además no admite DML. Esquema estrella en el dataset `sepa_monitor`:
  - `vw_dim_sucursales` (grano `sucursal_key`): último registro vigente (`datos_vigentes = TRUE`) de cada sucursal en CABA, GBA, La Plata y Mar del Plata, con `bandera_key`, nombre de bandera y razón social.
  - `vw_fact_precios` (grano `fecha_paquete` + `sucursal_key` + `ean`): precios con `precio_lista > 0` y registros vigentes tanto en hechos como en comercios.
  - `vw_dim_productos` (grano `ean`): los 23 productos de la canasta, con su cobertura por banderas, su continuidad temporal y `es_canasta_comparable`.
- **Por qué no una tabla única:** unir todo con un `INNER JOIN` habría descartado las sucursales de la zona que un día no informan ninguno de los 23 EAN (sesgando al alza la cobertura) y habría complicado las relaciones por claves compuestas en Power BI.
- **Chequeo de integridad inicial:** 23 EAN únicos, 1.802 sucursales únicas, 365.320 filas de hechos, 0 registros huérfanos y 0 precios inválidos.
- **Promociones (`promo1` frente a `promo2`):** la auditoría encontró 42.813 filas con `tiene_promo = TRUE` y `precio_promo1` vacío, que correspondían solo a `precio_promo2`, condicionada a un medio de pago o a fidelidad y no comparable con la promoción general. Se incorporaron `tiene_promo1` y `tiene_promo2` a `vw_fact_precios`, y los precios regulares siguen siendo el denominador. Sobre 398.755 filas válidas: 85.215 (21,37 %) con alguna promoción, de las cuales 37.824 (9,49 %) con `promo1` (48 de ellas también con `promo2`) y 47.391 solo con `promo2`.
- **Canasta comparable (`es_canasta_comparable`):** todos los EAN tienen continuidad del 100 % de los días. En cobertura transversal sobre 17 banderas activas, 22 EAN están presentes en 12 a 15 banderas y uno solo en 11 (`7791337010826`, yogur bebible frutilla botella 190 g). Criterio: presencia en 12 o más banderas y continuidad completa, lo que retiene 22 de 23 EAN en las 4 categorías. Los faltantes no se imputan: se omiten del promedio equiponderado.
- **Conexión y modelo:** conector nativo de Google BigQuery (OAuth) en modo importación, para conservar una instantánea local frente al vencimiento de 60 días. `dim_fecha` marcada como tabla de fechas, vinculada `1:*` (dirección única) con `vw_fact_precios`, junto con `vw_dim_sucursales` y `vw_dim_productos`.
- **Validación cruzada de SQL contra Power BI** (coincidencia exacta al segundo decimal):
  - **Caso 1** (2026-12-04, EAN `7790895000997`, CABA): 12 banderas y 920 observaciones. Las cadenas tradicionales con CV de 0,00 % ($6.350,00; Vea $6.290,00) frente a tiendas de conveniencia de estaciones de servicio con precios superiores (Axion con CV 1,92 %, Deheza con 2,16 %).
  - **Caso 2** (2026-12-04, La Plata): coincidencia exacta en 9 banderas, desde Supermercados DIA (97,10) hasta Disco (101,86) y Deheza (133,65), sobre 7 EAN.
  - **Caso 3** (2026-12-04, 4 subzonas): 1.803 sucursales activas, 1.555 con dato (86,25 %), 11,82 % con `promo1` y 16,08 % con `promo2`, con 248 sucursales sin productos de la canasta preservadas en el conteo.

### 3.2. Dashboard y auditoría de la ingesta
- **Sistema visual (lienzo de 1920 × 1080 px, tema `powerbi/theme.json`):** banda superior oscura (`#0F172A`) con la pregunta de negocio como título de página y navegación entre las 4 hojas visibles, barra de segmentadores desplegables con botón para restablecer y pie metodológico fijo (precios declarados, no ventas; ventana corta sin inferencia de tendencias). Paleta funcional: verde (`#0D9488`) para precios bajos y baja dispersión, gris (`#64748B`) para el rango neutro, coral (`#E11D48`) para sobreprecio y alta dispersión, y ámbar (`#D97706`) para promociones y alertas de la ingesta. Los títulos de los gráficos principales son dinámicos y calculan el hallazgo según los filtros activos.
- **Página a, Índice de precios de la canasta por bandera (Base 100):** 4 tarjetas KPI, ranking de banderas por `Indice Canasta Comparable` con línea en 100 y barras de error entre la categoría mínima y máxima de cada cadena, matriz `Bandera × Categoría` y tooltip personalizado de bandera.
  - Brecha de 44,9 puntos entre Maxi (85,8) y Deheza (130,7) sobre 22 de 23 EAN comparables y 1.748 de 1.803 sucursales (96,9 %).
  - Se detectó un sesgo de canal: tiendas de conveniencia de estaciones de servicio (de +25 % a +31 %) y farmacias con cobertura parcial de categorías, lo que motivó usar la mediana como referencia en la página b.
- **Página b, Competitividad y dispersión espacial:** 4 tarjetas KPI, gráfico de dispersión de `Precio Relativo Mediana %` (línea en 100 %) contra `CV Espacial Precio %` (línea del promedio en 1,48 %) con tamaño por `Sucursales con Dato`, ranking de dispersión por producto y tooltip personalizado de producto (360 × 230 px).
  - Maxi lidera frente a la mediana (87,7 %, 12,3 puntos por debajo) y tiene el menor precio del mercado en el 72,7 % de los EAN comparables. El núcleo supermercadista se ubica entre el 98 % y el 104 %.
  - Toledo registra la mayor dispersión entre sus propias sucursales (4,6 %). La gaseosa lima limón sin azúcar 1,5 L es el producto con mayor dispersión espacial (CV 12,5 % y ratio máximo/mínimo de 2,17).
  - Depuración de DAX: se corrigió un error de evaluación de `MAX()` sobre la columna booleana `es_canasta_comparable` y una transición de contexto faltante en `MEDIANX`, reemplazándolos por `CALCULATETABLE` con `KEEPFILTERS` y `ADDCOLUMNS` filtrado.
- **Página c, Promociones generales (`promo1`):** 4 tarjetas KPI, gráfico de dispersión de `Frecuencia promocional` contra `Profundidad media` con tamaño por `Participación de canasta`, gráfico combinado por categoría y matriz `Bandera × Categoría`.
  - Frecuencia general de 9,7 % (42.123 registros con `promo1` activa sobre 432.574 observaciones), profundidad media de descuento de 25,3 % sobre el precio de lista y participación del 100 % de los EAN monitoreados (23 de 23). Cifras medidas sobre 13 paquetes (29/11 al 11/12/2026).
  - Cooperativa Obrera lidera en frecuencia (25,1 %, con 20,1 % de profundidad), La Anónima destaca en profundidad (28,8 %) y Supermercados DIA combina frecuencia y profundidad altas (17,4 % y 25,8 %). Limpieza (13,9 %) y Lácteos (13,6 %) concentran la mayor frecuencia por categoría.
- **Página d, Frescura de los datos y auditoría de la ingesta:** `run_log` entra como tabla independiente (sin relaciones), con segmentadores propios de `Paquete` y `Estado`, para no cruzar la granularidad de archivos con las dimensiones comerciales.
  - 294 registros de archivos en 13 paquetes (29/11 al 11/12/2026); última corrida el 11/12 a las 17:37, con 71,3 s de duración.
  - 606.100 filas guardadas sobre 263,57 millones de filas crudas leídas (retención de 0,23 %), con 3 archivos `VACIO` (0 KB) tolerados y 0 errores.
  - Los picos de 32 y 48 registros en algunas jornadas corresponden a re-ejecuciones acumuladas en la bitácora; los totales de esta página las incluyen, mientras que el análisis de precios queda aislado de ellas por `datos_vigentes = TRUE`.
- **Documentación:** `powerbi/README.md` describe el modelo y las 67 medidas, y `powerbi/medidas.tmdl` permite recrear las medidas DAX con sus formatos desde *TMDL View*.

### 3.3. Ajustes posteriores (2026-12-13)
- **Pie de página:** se elimina la mención a la "ventana de ~10 días", porque la ventana crece con cada carga diaria y el valor quedaba desactualizado.
- **Página auxiliar de validación:** al inicio de la etapa se usó una página auxiliar para validar la cobertura y contrastar el modelo contra BigQuery; se eliminó al confirmar que los datos coincidían. `powerbi/README.md` describe ahora 4 páginas visibles y 2 ocultas.
- **Hallazgos de la página c:** contrastados con BigQuery sobre 13 paquetes (432.574 filas). La frecuencia general pasa de 9,5 % a 9,7 % (42.123 registros con `promo1`) y la profundidad media de 24,8 % a 25,3 %; Limpieza (13,9 %) pasa a liderar la frecuencia por categoría, por delante de Lácteos (13,6 %).
- **Vencimiento del sandbox:** se decide aceptarlo, porque no fue posible habilitar la facturación; `README.md` y `docs/runbook.md` se actualizan en consecuencia (ver "Limitaciones y riesgos abiertos").

### Decisiones de esta etapa

| Tema | Decisión |
| :--- | :--- |
| Vistas en lugar de tablas | Vistas regenerables, por el vencimiento de 60 días del sandbox y la ausencia de DML. |
| Tabla única plana | Descartada: el `INNER JOIN` eliminaría sucursales sin productos de la canasta y sesgaría la cobertura. |
| `promo1` y `promo2` | Separadas. El dashboard evalúa solo `promo1`; `promo2` queda como control porque depende del medio de pago o de la fidelidad. |
| Referencia de comparación | La mediana entre banderas, para no distorsionar la comparación con el sesgo de canal (estaciones de servicio y farmacias). |
| Modo de conexión | Importación, para conservar una instantánea local de los datos. |

---

## Mediciones

| Métrica | Valor | Fuente |
| :--- | :--- | :--- |
| Tamaño del paquete diario (2026-12-04) | 325.261 KB comprimidos, 16 zips con dato | Diccionario de datos |
| Filas leídas, paquete 2026-12-04 | 14.736.611 | Diccionario de datos |
| Corrida del cargador, paquete 2026-12-08 | 16 zips, ≈ 14,1 millones de filas leídas, **31.622 precios guardados** (≈ 0,22 %) | Reproceso manual |
| Tiempo de procesamiento del cargador | **≈ 70 s** (suma de los tiempos por zip) | Reproceso manual |
| Zips más pesados | comercio 15: 3.897.502 filas en 19,75 s; comercio 10: 3.518.830 filas en 19,67 s | Reproceso manual |
| Resumen de la carga 2026-12-08 | 28 comercios, 1.613 sucursales, 31.622 precios, 16 filas de log | Reproceso manual |
| Corrida diaria completa (del disparo al correo) | **≈ 3 min** | Medición propia |
| Resto de la corrida (por diferencia) | ≈ 2 min: descarga del zip, carga final a BigQuery, consultas y envío del correo | Diferencia entre corrida total y cargador |
| Modelo en Power BI (etapa 3) | 398.755 filas válidas de precios en el corte de la etapa 3.1, 22 de 23 EAN comparables y 1.803 sucursales activas (2026-12-04) | Etapa 3.1 |
| Filas de `vw_fact_precios` en BigQuery (13 paquetes, 29/11 al 11/12) | 432.574 | Consulta en BigQuery del 2026-12-12 |
| Bitácora `run_log` (13 paquetes, 29/11 al 11/12) | 294 registros, 606.100 filas guardadas y 263,57 millones leídas (sumas que incluyen re-ejecuciones); última corrida el 11/12 a las 17:37 en 71,3 s | Página d del dashboard |

---

## Limitaciones y riesgos abiertos

- **Vencimiento a 60 días del sandbox (decisión del 2026-12-13: se acepta):** el backfill empieza a vencer a fines de enero de 2027. No fue posible habilitar la facturación, por lo que el proyecto sigue en el Sandbox. El reporte de Power BI conserva una instantánea de los datos (modo importación); las tablas y vistas de BigQuery vencen y la historia vencida no se recupera. Con una cuenta con facturación se quitaría la expiración y se conservaría el histórico completo.
- **Historia corta:** el reporte cubre 15 paquetes diarios (del 29/11 al 13/12/2026), por lo que no sostiene conclusiones de tendencia.
- **Canasta fija:** como los zips se borran a los 7 días y el portal conserva solo 7, no se puede reconstruir historia de EANs agregados más adelante.

---

### Revisión previa a la publicación (2026-12-13)

Revisión completa del repo (cargador, SQL, workflows, medidas DAX y documentación) cruzando cada archivo con los demás. Correcciones:

- **Alerta de precios:** los umbrales pasan de bajas > 15 % y subas > 30 % a bajas de 50 % o más (reducción a la mitad) y subas de 100 % o más (duplicación). En Argentina las variaciones de precio de lista de ese orden no son raras y generaban avisos diarios que no correspondían a errores; ahora la alerta solo marca variaciones extremas. Se actualiza el workflow exportado.
- **Seguridad:** el puerto de n8n queda ligado a `127.0.0.1` en `docker-compose.yml`, porque `Execute Command` está habilitado.
- **Comando del cargador:** README y runbook usan `docker exec n8n python -u ...`, como en el resto de la documentación.
- **Nombre del tema:** `powerbi/theme.JSON` pasa a `powerbi/theme.json`, que es como lo citan `README.md` y este log.
- **README:** se agregan `sql/views.sql`, `docs/log.md` y `powerbi/` al árbol y las tres vistas a la tabla del modelo, se quita la mención a "Etapa 3" y se suma la sección "Primera puesta en marcha".
- **Diccionario de datos (v1.1):** se marcan como excluidas de BigQuery las columnas que el cargador no guarda y se agrega la sección 6 (correspondencia entre CSV y tablas, campos derivados, campos de las vistas y estructura de `run_log`).
- **Composición diaria del paquete:** según `run_log`, cada jornada trae entre 15 y 17 zips con dato, y un zip de 0 KB apareció solo el 29/11, el 30/11 y el 01/12. Dejó de ser cierta la referencia "16 con dato + 1 vacío": se corrigen el diccionario, `README.md`, la medida `ETL Ref Esperado SEPA` (ahora "Esperado: 15 a 17 por jornada") y las menciones de este log.
- **Power BI:** `% EAN Lider o Empate Minimo` pasa a formato porcentaje y `ETL Ref Desfase Dias` deja de usar `DATEVALUE`, para no depender de la configuración regional. Se actualizan `medidas.tmdl` y el `.pbix`.
- **Catálogo CKAN:** se comprobó contra el portal que lista 7 fechas (07/12 al 13/12) y que las 7 se pueden descargar, lo que confirma la ventana de 7 días. Se corrige la sección 2.3, donde las "10 fechas" eran las cargadas en BigQuery.
- **Capturas del dashboard:** se incorporan las 4 vistas principales (`1920 × 1080` px) en `docs/assets/`.
- **Actualización de corte del reporte:** se refresca el `.pbix` y `powerbi/README.md` al corte del `13/12/2026` (15 paquetes diarios, `500.114` filas válidas en `vw_fact_precios` y `327` registros en `run_log`).
