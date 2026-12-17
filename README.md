# SEPA Price Monitor

Solución integral de **automatización de datos, inteligencia de negocios (BI) y monitoreo competitivo de precios** basada en los datos abiertos del **Sistema Electrónico de Publicidad de Precios Argentinos (SEPA)**.

El proyecto reemplaza la descarga y consolidación manual de millones de registros diarios por un flujo automatizado en **n8n** (con carga en **Google BigQuery**) y un tablero ejecutivo en **Power BI** orientado a responder preguntas concretas de *pricing* y estrategia comercial: **qué cadenas lideran en precios bajos, dónde existe mayor dispersión entre sucursales y cómo compiten los supermercados mediante promociones** en **CABA, Gran Buenos Aires (GBA), La Plata y Mar del Plata**.

> **Nota de lectura:** Esta primera parte presenta el enfoque de negocio, los principales hallazgos y las vistas del tablero en **Power BI**. La **arquitectura técnica, el modelo de datos, los flujos de n8n y la guía de instalación** se encuentran detallados en la segunda mitad del documento (a partir de [*Arquitectura y flujo automatizado*](#arquitectura-y-flujo-automatizado)).

---

## Qué resuelve el proyecto (y herramientas clave)

* **Automatización de punta a punta con n8n:** cada día a las 13:00 (ART), un flujo orquestado en **n8n** consulta el catálogo oficial de datos abiertos, identifica paquetes pendientes, descarga los archivos comprimidos (~325 MB diarios y más de 14 millones de filas brutas), filtra las sucursales de las 4 zonas objetivo y una canasta testigo de 23 productos de consumo masivo, actualiza **Google BigQuery**, limpia archivos antiguos y envía alertas automáticas por correo ante errores o variaciones extremas de precios.
* **Inteligencia de negocios y reporting ejecutivo con Power BI:** sobre el modelo analítico consolidado, se construyó un reporte de 4 páginas (con 67 medidas DAX y paleta semántica propia) que traduce registros diarios de góndola en indicadores accionables de posicionamiento relativo, dispersión territorial, dinámica promocional y auditoría de calidad de datos.
* **Stack principal:** **n8n** y **Power BI** (DAX / TMDL) como ejes de automatización y visualización, apoyados en **Python**, **SQL (Google BigQuery)** y **Docker**.

---

## Principales hallazgos de negocio

*Corte analizado: **15 paquetes diarios** (del 29/11/2026 al 13/12/2026), **500.114 observaciones válidas** de precios vigentes (`precio_lista > 0`) sobre **23 productos (EAN)** en **1.803 sucursales activas** de CABA, GBA, La Plata y Mar del Plata.*

### 1. Posicionamiento de precios entre cadenas (Índice Base 100)
* **En términos simples:** Para comprar la misma canasta básica, la cadena más cara de la muestra (Deheza, una tienda de estación de servicio) queda un ~52 % por encima de la más barata (Maxi Carrefour). Entre los supermercados tradicionales la diferencia es mucho menor: apenas 6 puntos del índice. Los formatos mayoristas/descuento lideran los precios bajos y las tiendas de conveniencia de estaciones de servicio se ubican muy por encima del mercado. 
* **Detalle analítico:** Evaluando un índice equiponderado Base 100 (donde 100 es el promedio entre cadenas sobre los 22 de 23 EAN con presencia comparable en 12 o más banderas y continuidad completa), la brecha alcanza **44,9 puntos** entre **Maxi Carrefour (`85,7`)** y **Deheza (`130,6`)**. El núcleo supermercadista tradicional (`Cooperativa Obrera` `96,0`, `DIA` `97,2`, `Hipermercado Carrefour` `97,2`, `Market` `97,3`, `COTO` `97,6`, `Vea` `98,1`, `Express` `99,2`, `Jumbo` `101,6`, `Disco` `101,8`, `La Anónima` `102,0`) se agrupa en un rango de apenas 6 puntos. Por categoría, **Almacén básico** presenta la mayor amplitud entre extremos (**55,4 puntos**, de `83,00` en Maxi a `138,43` en Deheza).

### 2. Liderazgo en precios mínimos y dispersión entre sucursales
* **En términos simples:** No alcanza con tener buen promedio si cada sucursal cobra distinto. Mientras algunas cadenas mantienen prácticamente el mismo precio en todos sus locales, otras muestran diferencias significativas según la ubicación, especialmente en bebidas.
* **Detalle analítico:** Al incorporar formatos de conveniencia (`Axion Energy`, `Estación Lima`, `Deheza`) y farmacias (`Farmacity`, `Simplicity`) con cobertura parcial de rubros, la **mediana del mercado** resulta más robusta que el promedio como referencia competitiva. Frente a esa mediana (`100%`), **Maxi** se posiciona **12,4 puntos porcentuales por debajo (`87,6%`)** y obtiene o empata el precio mínimo del mercado en el **72,7% de los EAN comparables** (16 de 22). La dispersión intra-cadena promedio (coeficiente de variación espacial entre sucursales propias) es baja (**1,47%**), pero **Toledo** alcanza un CV de **~4,6%**, frente a políticas de precio prácticamente uniformes en **DIA** o **Farmacity** (`~0%`). Por producto, la **gaseosa lima limón sin azúcar 1,5 L** lidera la dispersión geográfica (**CV 12,5%** y ratio **2,18x** entre la sucursal más cara y la más barata), seguida por el agua mineral con gas (`11,1%`) y el agua saborizada (`10,2%`), explicadas por el diferencial de canal entre hipermercados y tiendas de conveniencia; en cambio, productos básicos como manteca (`1,5%`) y harina 0000 (`2,1%`) muestran alta homogeneidad.

### 3. Estrategias promocionales: frecuencia vs. profundidad de descuento
* **En términos simples:** Las cadenas no promocionan igual: unas apuestan a tener ofertas todo el tiempo con descuentos moderados, mientras otras hacen menos promociones pero con rebajas mucho más agresivas.
* **Detalle analítico:** Aislando únicamente las promociones generales de góndola (`promo1`) y separando las promociones condicionadas a medios de pago o programas de fidelidad (`promo2`), el **10,1%** de los registros validados cuenta con oferta general activa (**50.750 observaciones**), con una **profundidad media de descuento del 26,2%** sobre el precio de lista y alcance sobre el **100% de los productos (23/23 EAN)**. Se distinguen tres estrategias claras:
  * **Estrategia de frecuencia:** **Cooperativa Obrera** lidera en alcance con ofertas en el **24,9%** de sus registros (y **20,4%** de descuento medio).
  * **Estrategia de profundidad:** **La Anónima** prioriza rebajas agresivas (**28,6%** de descuento medio con **9,3%** de frecuencia).
  * **Estrategia mixta:** **Supermercados DIA** combina alta frecuencia (**17,7%**) y alta profundidad (**27,1%**).
  * Por rubro, **Limpieza (`14,6%`)**, **Lácteos (`12,9%`)** y **Almacén básico (`12,8%`)** concentran la actividad promocional, mientras que **Bebidas sin alcohol (`1,0%`)** opera casi sin descuentos generales.

### 4. Confiabilidad operativa y calidad de los datos
* **En términos simples:** Un tablero solo sirve si los datos detrás son confiables. El sistema audita automáticamente cada archivo diario, descarta cadenas que dejaron de actualizar sus listas hace años y verifica que no haya errores de carga.
* **Detalle analítico:** La tabla de auditoría `run_log` registra **327 archivos** en las 15 jornadas (`21,6` archivos/día incluyendo re-ejecuciones; `15 a 17` archivos con dato por jornada única), con **3 archivos vacíos (0 KB) tolerados** sin interrumpir el pipeline y **0 errores de procesamiento**. La tasa de filtrado hacia la canasta testigo es del **0,23%** (`674,8 mil` registros guardados sobre `293,49 millones` de filas brutas leídas en el historial acumulado de ejecución), y el filtro de vigencia (`datos_vigentes = TRUE`, actualización dentro de los 7 días previos al paquete) aísla automáticamente comercios con catálogos congelados desde 2021 o 2025.

---

## Tablero ejecutivo en Power BI

El reporte (`powerbi/sepa_price_monitor.pbix`) está diseñado en lienzo de `1920 × 1080 px` con segmentadores sincronizados por **subzona**, **categoría** y **bandera**, títulos dinámicos que recalculan los hallazgos según el filtro activo y dos *tooltips* personalizados por bandera y producto. El detalle técnico del modelo estrella y el catálogo completo de las **67 medidas DAX** está documentado en [`powerbi/README.md`](powerbi/README.md).

### a. Índice de precios de la canasta por bandera (Base 100)
![Hoja a - Índice Base 100](docs/assets/Hoja%20a.%20%C3%8Dndice%20Base%20100.png)

### b. Competitividad frente a la mediana y dispersión espacial
![Hoja b - Competitividad y Dispersión](docs/assets/Hoja%20b.%20Competitividad%20y%20Dispersi%C3%B3n.png)

### c. Dinámica promocional: frecuencia y profundidad de descuento
![Hoja c - Promociones](docs/assets/Hoja%20c.%20Promociones.png)

### d. Frescura de datos y auditoría del pipeline ETL
![Hoja d - Frescura ETL](docs/assets/Hoja%20d.%20Frescura%20ETL.png)

---

## Arquitectura y flujo automatizado

```text
Portal SEPA (API CKAN)
        │
        ▼
┌──────────────────────────────────────────────────────────────┐
│  n8n (Docker) · Trigger diario 13:00 ART + inicio instancia  │
│  1. Consulta catálogo CKAN y compara vs. particiones en BQ   │
│  2. Descarga solo paquetes .zip faltantes en data/           │
│  3. Ejecuta scripts/sepa_loader.py (streaming en memoria)    │
│  4. Limpia .zip locales >= 7 días y alerta anomalías/errores │
└──────────────────────────────┬───────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────┐
│  Google BigQuery (dataset: sepa_monitor)                     │
│  • Tablas particionadas: fact_precios, dim_comercios,        │
│    dim_sucursales + dim_productos + auditoría run_log        │
│  • Vistas analíticas: vw_fact_precios, vw_dim_sucursales,    │
│    vw_dim_productos (sql/views.sql)                          │
└──────────────────────────────┬───────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────┐
│  Power BI Desktop (modo importación + 67 medidas DAX)        │
│  • 4 páginas analíticas y operativas + 2 tooltips            │
└──────────────────────────────────────────────────────────────┘
```

### Componentes principales

1. **Orquestación y alertas (`workflows/`):** un flujo principal en **n8n** (`sepa-price-monitor.json`) consulta la API CKAN de datos abiertos, detecta fechas faltantes frente a BigQuery, descarga los `.zip` pendientes en `data/`, ejecuta el cargador, limpia paquetes locales antiguos y dispara notificaciones por **Gmail (OAuth2)**. Un segundo flujo (`sepa-error-handler.json`) centraliza la captura de fallos.
2. **Transformación y carga (`scripts/sepa_loader.py`):** recibe el `.zip` diario ya descargado, lee los `.zip` internos de cada comercio en *streaming* sin extraer el paquete completo a disco, aplica precedencia de cortes (`sepa_2` sobre `sepa_1`), normaliza comercios, sucursales y precios vigentes para las zonas y EANs objetivo (`config/canasta_ean.csv`), calcula indicadores promocionales (`tiene_promo`, `descuento_promo1_pct`) y realiza una carga idempotente por partición diaria en BigQuery.
3. **Almacenamiento y vistas (`sql/`):** esquema estrella en el dataset `sepa_monitor` particionado por `fecha_paquete` y clusterizado por `ean`, `id_comercio` e `id_bandera`, junto con vistas regenerables (`sql/views.sql`) y controles de calidad (`sql/quality_checks.sql`).
4. **Explotación BI (`powerbi/`):** consumo de vistas analíticas desde **Power BI Desktop** en modo importación, acompañado del script reproducible de medidas (`powerbi/medidas.tmdl`) y el tema visual (`powerbi/theme.json`).

---

## Estructura del repositorio

```text
sepa-price-monitor/
├── config/
│   └── canasta_ean.csv              # Catálogo maestro de productos (23 EANs y 4 categorías)
├── docs/
│   ├── assets/                      # Capturas en alta resolución de las 4 vistas de Power BI
│   ├── data-dictionary.md           # Diccionario de datos de los CSV fuente y tablas/vistas BQ
│   ├── log.md                       # Bitácora técnica por etapas y decisiones de diseño
│   └── runbook.md                   # Diagnóstico ante alertas y procedimiento de reproceso
├── powerbi/
│   ├── README.md                    # Estructura del modelo estrella y catálogo de 67 medidas DAX
│   ├── medidas.tmdl                 # Script TMDL para recrear la tabla _medidas
│   ├── sepa_price_monitor.pbix      # Reporte completo (4 páginas visibles y 2 tooltips)
│   └── theme.json                   # Tema visual "SEPA Monitor Ejecutivo"
├── scripts/
│   └── sepa_loader.py               # Parseo en streaming, filtrado geográfico/canasta y carga a BQ
├── sql/
│   ├── quality_checks.sql           # Consultas de validación de duplicados, vigencia y outliers
│   ├── schema.sql                   # DDL de tablas dimensionales, hechos y bitácora run_log
│   └── views.sql                    # Vistas regenerables para Power BI
├── workflows/
│   ├── sepa-price-monitor.json      # Workflow principal de ingesta, retención y alertas de precio
│   └── sepa-error-handler.json      # Workflow centralizado de captura y notificación de errores
├── .dockerignore
├── .gitignore
├── Dockerfile                       # Imagen de n8n extendida con Python y google-cloud-bigquery
├── docker-compose.yml               # Definición del servicio local n8n (127.0.0.1:5678) y volúmenes
├── LICENSE
├── requirements.txt                 # Dependencias Python del contenedor
└── README.md
```

---

## Modelo de datos en BigQuery (`sepa_monitor`)

| Objeto | Tipo | Partición / Clustering | Descripción |
| :--- | :--- | :--- | :--- |
| `fact_precios` | Hechos | Partición: `fecha_paquete`<br>Cluster: `ean`, `id_comercio`, `id_bandera` | Precios de lista, precios de referencia y hasta dos promociones por producto, sucursal y fecha. |
| `dim_productos` | Dimensión | — | Maestro canónico de productos (`ean`, `categoria`, `producto_canonico`, `marca`, contenido y unidad). |
| `dim_comercios` | Dimensión | Partición: `fecha_paquete` | Razón social, CUIT, bandera comercial e indicador `datos_vigentes` de cada cadena informante. |
| `dim_sucursales` | Dimensión | Partición: `fecha_paquete` | Ubicación geográfica (`latitud`, `longitud`, `localidad`, `provincia`, `subzona`) de las bocas filtradas. |
| `run_log` | Auditoría | — | Registro por archivo procesado con filas leídas/guardadas, tamaño, duración y estado de ejecución. |
| `vw_fact_precios`, `vw_dim_sucursales`, `vw_dim_productos` | Vistas | — | Capa analítica para Power BI (`sql/views.sql`), regenerable mediante `CREATE OR REPLACE VIEW`. |

---

## Detalle de los workflows en n8n (`workflows/`)

La automatización corre localmente en `http://127.0.0.1:5678` sobre un contenedor **n8n** con entorno virtual de Python embebido (`Dockerfile`).

1. **`sepa-price-monitor.json` (Ingesta, retención y alertas de precios)**
   * **Disparadores:** ejecución diaria a las **13:00 (ART)** (`Schedule Trigger`), posterior a la publicación diaria del paquete en el portal, y al iniciar la instancia (`n8n Trigger`), recuperando automáticamente días pendientes tras reinicios del equipo.
   * **Ingesta idempotente:** consulta la API CKAN de SEPA (`datos.produccion.gob.ar`), detecta fechas faltantes frente a las particiones de los últimos 14 días en `fact_precios`, descarga únicamente los `.zip` pendientes en `data/` y ejecuta `scripts/sepa_loader.py` por cada fecha, leyendo luego el resumen en `run_log`. Si el catálogo no devuelve fechas (cambio de formato o portal caído), el workflow falla de forma explícita y dispara el aviso de error.
   * **Retención local (`N = 7` días):** en rama paralela desde los disparadores, elimina de `data/` los archivos `.zip` con 7 o más días de antigüedad (alineado con la ventana móvil del portal) sin alterar el histórico en BigQuery.
   * **Alerta de variaciones atípicas:** tras cada ingesta, compara `precio_lista` vigente contra el día anterior en `fact_precios` (cruzando con `dim_productos`, `dim_comercios` y `dim_sucursales`) y envía un resumen por **Gmail** si detecta **bajas del 50% o más** o **subas del 100% o más**.

2. **`sepa-error-handler.json` (Manejo centralizado de fallos)**
   * Vinculado como *Error Workflow* de `sepa-price-monitor`; captura excepciones mediante `Error Trigger` y notifica por **Gmail** el workflow afectado, el último nodo ejecutado, el mensaje de error y el enlace directo a la ejecución.

Para diagnóstico operativo y reproceso manual de fechas puntuales, consultar [`docs/runbook.md`](docs/runbook.md).

---

## Configuración y ejecución local

### 1. Credenciales (fuera del repositorio)
* **Google Cloud (BigQuery):** guardar la clave JSON de la cuenta de servicio fuera del repo, en `%USERPROFILE%\.gcp\sepa-price-monitor.json`. El archivo `docker-compose.yml` la monta en modo solo lectura (`:ro`) en `/workspace/config/gcp_key.json`. **Nota:** el compose utiliza `${USERPROFILE}` (Windows); en Linux o macOS debe reemplazarse por `${HOME}`.
* **Gmail (OAuth2):** configurar las credenciales OAuth2 directamente en la interfaz de n8n (`http://127.0.0.1:5678`); los tokens se almacenan cifrados en el volumen persistente `n8n_data` y nunca se exportan en `workflows/*.json`.

### 2. Levantar el entorno orquestado

```bash
docker compose up -d
```

### 3. Primera puesta en marcha

1. **BigQuery:** crear el proyecto y el dataset `sepa_monitor` en el Sandbox, y ejecutar en el editor `sql/schema.sql` y después `sql/views.sql` (si se usa otro ID de proyecto, actualizar `PROJECT_ID` en `scripts/sepa_loader.py`).
2. **Cuenta de servicio:** crearla con los roles *BigQuery Data Editor* y *BigQuery Job User*, y guardar su clave JSON según la sección 1.
3. **n8n:** con el contenedor levantado, importar primero `workflows/sepa-error-handler.json` y luego `workflows/sepa-price-monitor.json` (*Import from File*).
4. **Credencial de Gmail:** asignarla en ambos nodos de Gmail (`Send a message` y `Enviar alerta de precios`) y actualizar el correo destinatario.
5. **Error Workflow:** en los ajustes de `sepa-price-monitor`, vincular `sepa-error-handler` y activar ambos workflows.

### 4. Ejecución manual del cargador (opcional)

```bash
docker exec n8n python -u /workspace/scripts/sepa_loader.py --fecha 2026-12-08 --zip /workspace/data/sepa_2026-12-08.zip
```

El proceso es idempotente: reprocesar una fecha reemplaza únicamente su partición sin duplicar filas.

---

## Decisiones de diseño y limitaciones

* **Precios de góndola declarados:** los datos reflejan precios informados por las cadenas, no volúmenes de venta ni facturación. No permiten estimar demanda ni participación de mercado ponderada por ventas.
* **Canasta fija:** el filtro por EAN (`config/canasta_ean.csv`) se aplica en origen durante la ingesta. Como los `.zip` locales se purgan a los 7 días y el portal conserva solo los últimos 7 días, no es posible reconstruir el historial retroactivo de productos agregados con posterioridad.
* **Ventana temporal acotada:** el análisis cubre 15 paquetes diarios (29/11/2026 al 13/12/2026), por lo que constituye un corte transversal de posicionamiento y dispersión, sin inferencia de tendencias inflacionarias de largo plazo.
* **BigQuery Sandbox:** no admite sentencias DML y las tablas, vistas y particiones expiran a los 60 días. Se adopta esta restricción sin facturación activa: el reporte de Power BI (en modo importación) conserva una instantánea local de los datos y la estructura en la nube puede recrearse en segundos con `sql/schema.sql` y `sql/views.sql` (el cargador utiliza jobs de carga con reemplazo de partición, por lo que no requiere DML).
* **Entorno local:** el pipeline corre en una PC local y no en un servidor dedicado; si el equipo está apagado a las 13:00, el disparador de inicio de n8n recupera los días pendientes dentro de la ventana de 7 días del portal al iniciar el contenedor.
