# SEPA Price Monitor

Pipeline *end-to-end* de ingeniería de datos, orquestación y monitoreo de precios minoristas basado en los datos abiertos del **Sistema Electrónico de Publicidad de Precios Argentinos (SEPA)**. El sistema ingesta diariamente los paquetes publicados en el portal nacional, filtra productos de una canasta testigo y sucursales de **CABA, Gran Buenos Aires (GBA), La Plata y Mar del Plata**, almacena el histórico particionado en **Google BigQuery** y dispara alertas automáticas ante anomalías de precios o fallos de ejecución.

---

## Arquitectura del pipeline

1. **Descarga y orquestación (`workflows/`):** un workflow de **n8n** consulta el catálogo CKAN de datos abiertos, detecta qué paquetes diarios faltan, descarga los `.zip` en `data/` y ejecuta el cargador por cada fecha pendiente.
2. **Transformación y carga (`scripts/sepa_loader.py`):** recibe el zip diario ya descargado (no consulta el catálogo ni descarga nada), lee los zips internos de cada comercio sin extraer el paquete completo a disco, normaliza comercios, sucursales y precios vigentes para las zonas y EANs objetivo (`config/canasta_ean.csv`), calcula indicadores promocionales (`tiene_promo`, `descuento_promo1_pct`) y carga el resultado en BigQuery.
3. **Almacenamiento analítico (`sql/schema.sql`):** carga idempotente en el dataset `sepa_monitor` de **BigQuery Sandbox** bajo un esquema estrella particionado por `fecha_paquete` y clusterizado por `ean`, `id_comercio` e `id_bandera`, junto con trazabilidad operativa en `run_log`.
4. **Alertas (`workflows/`):** notificaciones por **Gmail (OAuth2)** ante anomalías de precios o fallos de ejecución.
5. **Explotación BI:** consumo de vistas analíticas en BigQuery desde **Power BI Desktop** para el seguimiento de dispersión de precios entre cadenas, dinámica promocional y evolución temporal de la canasta.

---

## Estructura del repositorio

```text
sepa-price-monitor/
├── config/
│   └── canasta_ean.csv              # Catálogo maestro de productos (EANs y categorías)
├── docs/
│   ├── data-dictionary.md           # Diccionario de datos de los CSV de SEPA
│   ├── log.md                       # Bitácora técnica por etapas
│   └── runbook.md                   # Qué hacer ante avisos de error y cómo reprocesar un día
├── powerbi/
│   ├── sepa_price_monitor.pbix      # Reporte (importación desde BigQuery; 4 páginas visibles)
│   ├── medidas.tmdl                 # Script TMDL con las 67 medidas DAX
│   ├── theme.json                   # Tema visual "SEPA Monitor Ejecutivo"
│   └── modelo-y-medidas.md          # Modelo, páginas y catálogo de medidas
├── scripts/
│   └── sepa_loader.py               # Lectura del zip diario, filtrado y carga a BigQuery
├── sql/
│   ├── quality_checks.sql           # Consultas de control de calidad sobre fact_precios
│   ├── schema.sql                   # DDL de tablas dimensionales, hechos y auditoría
│   └── views.sql                    # Vistas regenerables para Power BI
├── workflows/
│   ├── sepa-price-monitor.json      # Workflow principal de ingesta, limpieza y alertas
│   └── sepa-error-handler.json      # Workflow centralizado de captura de errores
├── .dockerignore
├── .gitignore
├── Dockerfile                       # Imagen de n8n extendida con Python y google-cloud-bigquery
├── docker-compose.yml               # Definición del servicio local n8n y volúmenes
├── LICENSE
├── requirements.txt                 # Dependencias Python del contenedor
└── README.md
```

---

## Modelo de datos en BigQuery (`sepa_monitor`)

| Tabla | Tipo | Partición / Clustering | Descripción |
| :--- | :--- | :--- | :--- |
| `fact_precios` | Hechos | Partición: `fecha_paquete`<br>Cluster: `ean`, `id_comercio`, `id_bandera` | Precios de lista, precios de referencia y hasta dos promociones por producto, sucursal y fecha. |
| `dim_productos` | Dimensión | — | Maestro canónico de productos (`ean`, `categoria`, `producto_canonico`, `marca`, contenido y unidad). |
| `dim_comercios` | Dimensión | Partición: `fecha_paquete` | Razón social, CUIT y bandera comercial de cada cadena informante. |
| `dim_sucursales` | Dimensión | Partición: `fecha_paquete` | Ubicación geográfica (`latitud`, `longitud`, `localidad`, `provincia`, `subzona`) de las bocas filtradas. |
| `run_log` | Auditoría | — | Registro por archivo procesado con filas leídas/guardadas, tamaño, duración y estado de ejecución. |
| `vw_fact_precios`, `vw_dim_sucursales`, `vw_dim_productos` | Vistas | — | Capa analítica para Power BI (`sql/views.sql`), regenerable con `CREATE OR REPLACE VIEW`. |

---

## Orquestación y alertas automáticas (Docker + n8n)

La automatización corre localmente en `http://localhost:5678` sobre un contenedor **n8n** con un entorno virtual de Python embebido (`Dockerfile`).

### Workflows (`workflows/`)

1. **`sepa-price-monitor.json` (Ingesta, limpieza y alertas de precios)**
   * **Disparadores:** ejecución diaria a las **13:00 (ART)** (`Schedule Trigger`), posterior a la publicación diaria del paquete en el portal, y al iniciar la instancia (`n8n Trigger`), recuperando automáticamente días pendientes tras reinicios del equipo.
   * **Ingesta idempotente:** consulta la API CKAN de SEPA (`datos.produccion.gob.ar`), detecta fechas faltantes frente a las particiones de los últimos 14 días en `fact_precios`, descarga únicamente los `.zip` pendientes en `data/` y ejecuta `scripts/sepa_loader.py` por cada fecha, leyendo luego el resumen en `run_log`. Si el catálogo no devuelve ninguna fecha (cambio de formato o portal caído), el workflow falla de forma explícita y dispara el aviso de error en lugar de terminar sin avisar.
   * **Retención local (`N = 7` días):** en rama paralela desde los disparadores, elimina de `data/` los archivos `.zip` con 7 o más días de antigüedad (alineado con la ventana móvil del portal) sin alterar el histórico en BigQuery.
   * **Alerta de variaciones atípicas:** tras cada ingesta, compara `precio_lista` vigente contra el día anterior en `fact_precios` (cruzando con `dim_productos`, `dim_comercios` y `dim_sucursales`) y envía un resumen por **Gmail** si detecta **bajas del 50% o más** (reducción a la mitad) o **subas del 100% o más** (duplicación del precio).

2. **`sepa-error-handler.json` (Manejo centralizado de fallos)**
   * Vinculado como *Error Workflow* de `sepa-price-monitor`; captura excepciones mediante `Error Trigger` y notifica por **Gmail** el workflow afectado, el último nodo ejecutado, el mensaje de error y el enlace directo a la ejecución.

Qué hacer ante un aviso de error y cómo reprocesar un día: ver [`docs/runbook.md`](docs/runbook.md).

---

## Configuración y ejecución local

### 1. Credenciales (fuera del repositorio)
* **Google Cloud (BigQuery):** guardar la clave JSON de la cuenta de servicio fuera del repo, en `%USERPROFILE%\.gcp\sepa-price-monitor.json`. El `docker-compose.yml` la monta en modo solo lectura (`:ro`) en `/workspace/config/gcp_key.json`. **El compose usa la variable `${USERPROFILE}` (Windows)**; en Linux o macOS hay que reemplazarla por `${HOME}`.
* **Gmail (OAuth2):** configurar las credenciales OAuth2 directamente en la interfaz de n8n (`http://localhost:5678`); los tokens se almacenan cifrados en el volumen persistente `n8n_data` y nunca se exportan en `workflows/*.json`.

### 2. Levantar el entorno orquestado

```bash
docker compose up -d
```

### 3. Ejecución manual del cargador (opcional)

La forma recomendada es dentro del contenedor, donde ya están Python, las dependencias y la clave:

```bash
docker exec n8n python -u /workspace/scripts/sepa_loader.py --fecha 2026-12-08 --zip /workspace/data/sepa_2026-12-08.zip
```

El comando es idempotente: volver a correr una fecha reemplaza su partición sin duplicar filas.

---

### 4. Primera puesta en marcha

1. **BigQuery:** crear el proyecto y el dataset `sepa_monitor` en el Sandbox, y ejecutar en el editor `sql/schema.sql` y después `sql/views.sql`. Si usás otro nombre de proyecto, cambiar `PROJECT_ID` en `scripts/sepa_loader.py`.
2. **Cuenta de servicio:** crearla con los roles *BigQuery Data Editor* y *BigQuery Job User*, y guardar su clave como se indica en la sección 1.
3. **n8n:** con el contenedor levantado, importar primero `workflows/sepa-error-handler.json` y después `workflows/sepa-price-monitor.json` (menú del workflow → *Import from File*).
4. **Credencial de Gmail:** asignarla en los dos nodos de Gmail (`Send a message` y `Enviar alerta de precios`) y cambiar el correo de destino.
5. **Error Workflow:** en los ajustes de `sepa-price-monitor`, seleccionar `sepa-error-handler`. Los IDs que traen los JSON son los de la instancia original.
6. **Activar** ambos workflows.

---

## Decisiones de diseño y limitaciones

* **Precios de góndola declarados:** los datos son precios informados por los comercios, no ventas. No permiten medir demanda ni cantidades.
* **Canasta fija:** el filtro por EAN (`config/canasta_ean.csv`) se aplica en el origen. Como los `.zip` se eliminan a los 7 días y el portal conserva solo los últimos 7 días, no es posible reconstruir el historial de EANs que se agreguen después.
* **Historia acotada:** el histórico empieza cuando se cargó el primer día (7 días de backfill más lo acumulado desde entonces), por lo que el análisis no sostiene conclusiones de tendencia.
* **BigQuery Sandbox:** no admite sentencias DML y las tablas, vistas y particiones vencen a los 60 días. El proyecto se mantiene en el Sandbox y se acepta el vencimiento: el reporte de Power BI (modo importación) conserva una instantánea de los datos y la estructura se puede recrear con `sql/schema.sql` y `sql/views.sql`, pero la historia vencida no se recupera, porque el portal conserva solo 7 días. El cargador usa jobs de carga con reemplazo de partición, por lo que no necesita DML. Con facturación habilitada se puede quitar la expiración y conservar el histórico completo.
* **Entorno local:** el pipeline se ejecuta en una PC, no en un servidor. Si el equipo está apagado en el horario del trigger, el disparador de inicio completa los días pendientes (dentro de la ventana de 7 días del portal) al levantar el contenedor.
