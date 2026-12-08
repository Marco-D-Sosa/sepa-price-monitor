# SEPA Price Monitor

Pipeline *end-to-end* de ingeniería de datos, orquestación y monitoreo de precios minoristas basado en los datos abiertos del **Sistema Electrónico de Publicidad de Precios Argentinos (SEPA)**. El sistema ingesta diariamente los paquetes publicados en el portal nacional, filtra productos de una canasta testigo y sucursales de **La Plata, Gran Buenos Aires (GBA) y Mar del Plata**, almacena el histórico particionado en **Google BigQuery** y dispara alertas automáticas ante anomalías de precios o fallos de ejecución.

---

## Arquitectura del pipeline

1. **Extracción y transformación (`scripts/sepa_loader.py`):** consulta el catálogo CKAN de datos abiertos, descarga los paquetes `.zip` diarios, normaliza comercios, sucursales y precios vigentes para las zonas y EANs objetivo (`config/canasta_ean.csv`), y calcula indicadores promocionales (`tiene_promo`, `descuento_promo1_pct`).
2. **Almacenamiento analítico (`sql/schema.sql`):** carga idempotente en el dataset `sepa_monitor` de **BigQuery Sandbox** bajo un esquema estrella particionado por `fecha_paquete` y clusterizado por `ean`, `id_comercio` e `id_bandera`, junto con trazabilidad operativa en `run_log`.
3. **Orquestación y alertas (`workflows/`):** instancia local de **n8n** desplegada con **Docker Compose** que automatiza la ingesta diaria, la limpieza de archivos locales y el envío de notificaciones por **Gmail (OAuth2)**.
4. **Explotación BI (Etapa 3):** consumo de vistas analíticas en BigQuery desde **Power BI Desktop** para el seguimiento de dispersión de precios entre cadenas, dinámica promocional y evolución temporal de la canasta.

---

## Estructura del repositorio

```text
sepa-price-monitor/
├── config/
│   └── canasta_ean.csv              # Catálogo maestro de productos (EANs y categorías)
├── docs/                            # Diccionario de datos y documentación técnica
├── scripts/
│   └── sepa_loader.py               # ETL de extracción, filtrado y carga a BigQuery
├── sql/
│   └── schema.sql                   # DDL de tablas dimensionales, hechos y auditoría
├── workflows/
│   ├── sepa-price-monitor.json      # Workflow principal de ingesta, limpieza y alertas
│   └── sepa-error-handler.json      # Workflow centralizado de captura de errores
├── .dockerignore
├── .gitignore
├── Dockerfile                       # Imagen de n8n extendida con Python y google-cloud-bigquery
├── docker-compose.yml               # Definición del servicio local n8n y volúmenes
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

---

## Orquestación y alertas automáticas (Docker + n8n)

La automatización corre localmente en `http://localhost:5678` sobre un contenedor **n8n** con un entorno virtual de Python embebido (`Dockerfile`).

### Workflows (`workflows/`)

1. **`sepa-price-monitor.json` (Ingesta, limpieza y alertas de precios)**
   * **Disparadores:** ejecución diaria a las **11:00 (ART)** (`Schedule Trigger`) y al iniciar la instancia (`n8n Trigger`), recuperando automáticamente días pendientes tras reinicios del equipo.
   * **Ingesta idempotente:** consulta la API CKAN de SEPA (`datos.produccion.gob.ar`), detecta fechas faltantes frente a las particiones de los últimos 14 días en `fact_precios`, descarga únicamente los `.zip` pendientes en `data/` y ejecuta `scripts/sepa_loader.py`, verificando el cierre en `run_log`.
   * **Retención local (`N = 7` días):** en rama paralela desde los disparadores, elimina de `data/` los archivos `.zip` con 7 o más días de antigüedad (alineado con la ventana móvil del portal) sin alterar el histórico en BigQuery.
   * **Alerta de variaciones atípicas:** tras cada ingesta exitosa, compara `precio_lista` vigente contra el día anterior en `fact_precios` (cruzando con `dim_productos`, `dim_comercios` y `dim_sucursales`) y envía un resumen por **Gmail** si detecta **bajas mayores al 15%** o **subas mayores al 30%**.

2. **`sepa-error-handler.json` (Manejo centralizado de fallos)**
   * Vinculado como *Error Workflow* de `sepa-price-monitor`; captura excepciones mediante `Error Trigger` y notifica por **Gmail** el workflow afectado, el último nodo ejecutado, el mensaje de error y el enlace directo a la ejecución.

---

## Configuración y ejecución local

### 1. Credenciales (fuera del repositorio)
* **Google Cloud (BigQuery):** ubicar la clave JSON de la cuenta de servicio (`gcp_key.json`) en la ruta local montada en modo solo lectura (`:ro`) dentro de `docker-compose.yml` hacia `/workspace/config/gcp_key.json`.
* **Gmail (OAuth2):** configurar las credenciales OAuth2 directamente en la interfaz de n8n (`http://localhost:5678`); los tokens se almacenan cifrados en el volumen persistente `n8n_data` y nunca se exportan en `workflows/*.json`.

### 2. Levantar el entorno orquestado

```bash
docker compose up -d
```

### 3. Ejecución manual del cargador (opcional)

```bash
python scripts/sepa_loader.py --fecha 2026-12-08 --zip data/sepa_2026-12-08.zip
```