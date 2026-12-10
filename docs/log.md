# Bitácora técnica: sepa-price-monitor (Etapas 0 a 2)

- **Repositorio:** `https://github.com/Marco-D-Sosa/sepa-price-monitor`
- **Actualizada:** 2026-12-09
- **Estado:** Etapas 0, 1 y 2 cerradas.

---

## Etapa 0: Definición y preparación (2026-11-17)

### Decisiones de diseño

| Decisión | Resultado |
| :--- | :--- |
| Proyecto | Monitor de precios y promociones de góndola con datos abiertos de SEPA (Precios Claros), en lugar del observatorio de vacantes (alternativa descartada). |
| Pregunta de negocio | ¿Cómo compiten las cadenas en precio y promociones? ¿Qué tan dispersos están los precios del mismo producto entre sucursales? ¿Qué tan frecuentes y profundas son las promociones? |
| Zona | La Plata, GBA y Mar del Plata (además de CABA, que queda dentro del filtro del AMBA). |
| Orquestación | n8n local con Docker Compose en Windows. n8n Cloud queda descartado por el tamaño del paquete diario (~325 MB comprimidos, varios GB descomprimidos). |
| Almacenamiento | Se previó SQLite al inicio y se cambió a **BigQuery** (se priorizó sumarlo al CV; no cambia nada práctico para el proyecto). |
| Ritmo de trabajo | Proyecto propio, sin tablero de GitHub Projects ni plazos obligatorios. Trabajo dividido en etapas, cada una con su propio asistente de IA y un traspaso entre etapas. |

### Ejecución
- Instalación de Docker Desktop y del contenedor de n8n; creación de la cuenta local.
- Creación del repo `sepa-price-monitor` en GitHub, vinculado a la carpeta local.
- Descarga manual del paquete SEPA del lunes 2026-11-16 para inspeccionar su estructura: carpeta por día con una carpeta comprimida por comercio, cada una con tres CSV (`comercio`, `productos`, `sucursales`).
- Verificación de que el portal conserva solo los últimos 7 días, por lo que la historia empieza cuando se empieza a cargar.

---

## Etapa 1: Preparación de datos y carga a BigQuery

- **Período:** inicio aproximado el 2026-12-01. Fue un proceso de varios días de decisiones y estructuración de la idea antes de empezar a construir. Cierre posterior al paquete de referencia `2026-12-04` y anterior al 2026-12-07.

### 1. Diccionario de datos (`docs/data-dictionary.md`, v1.0)
- **Estructura del paquete:** 16 zips internos válidos por día (11 `sepa_1` y 5 `sepa_2` el 2026-12-04) más un archivo vacío de 0 KB que el cargador tolera. `sepa_1` y `sepa_2` son dos cortes horarios del mismo día; si un comercio aparece en ambos, prevalece `sepa_2`.
- **Parseo:** separador `|`, codificación mixta (`utf-8` y `utf-8-sig`, detectada leyendo los primeros bytes), decimales con punto (algunas cadenas omiten el cero inicial), pie de archivo que se descarta, IDs siempre como `STRING` para conservar ceros a la izquierda y timestamps normalizados a `-03:00`.
- **Claves:** unidad de competencia = bandera (`id_comercio` + `id_bandera`); precio diario a nivel `(fecha_paquete, id_comercio, id_bandera, id_sucursal, ean)`; productos comparables entre cadenas solo con `productos_ean = '1'`.
- **Vigencia:** `productos.csv` no trae fecha por fila; la fecha del precio es `fecha_paquete`. Se marca `datos_vigentes` cuando la última actualización del comercio no supera los 7 días respecto del paquete, para aislar comercios congelados (comercio 11 desde 2021, comercio 47 desde 2025).

### 2. Reglas de zona y canasta
- **Zona:** provincias `AR-B` y `AR-C` más cajas de coordenadas para AMBA + Gran La Plata y para Mar del Plata, con subzonas derivadas (`CABA`, `GBA`, `La Plata`, `Mar del Plata`).
- **Canasta:** 23 EAN curados en `config/canasta_ean.csv`, en 4 categorías (lácteos, almacén básico, bebidas sin alcohol y limpieza). Solo productos con EAN estándar, que son los comparables entre cadenas.

### 3. Modelo en BigQuery (`sql/schema.sql`, dataset `sepa_monitor`)
- `fact_precios` (partición por `fecha_paquete`, cluster por `ean`, `id_comercio`, `id_bandera`), `dim_productos`, `dim_comercios` y `dim_sucursales` (particionadas por `fecha_paquete`) y `run_log` (auditoría por archivo).
- Control de calidad en `sql/quality_checks.sql`.

### 4. Cargador (`scripts/sepa_loader.py`)
- Lee los zips internos en streaming, sin extraer el paquete a disco; filtra primero por zona y después por canasta.
- Calcula `tiene_promo` y `descuento_promo1_pct`; aplica la regla de precedencia `sepa_2` sobre `sepa_1`.
- Carga idempotente: las tablas de hechos y dimensiones se reemplazan por partición (`WRITE_TRUNCATE`), de modo que reprocesar una fecha no duplica filas; `run_log` se agrega (`WRITE_APPEND`).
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
- **Alerta de anomalías (v1.1):** compara `precio_lista` vigente entre el último día y el anterior y avisa por correo ante bajas mayores al 15 % o subas mayores al 30 %. Prueba 2026-12-07 contra 2026-12-08: 0 anomalías.
- **Documentación:** `README.md` inicial.

### 2.3. Revisión y ajustes posteriores (2026-12-08 y 2026-12-09)
- **Revisión del repo completo** con estas correcciones:
  - **Falla silenciosa del catálogo:** el nodo `Detectar fechas faltantes` ahora lanza un error si el catálogo no devuelve ninguna fecha, lo que dispara el aviso. Probado: la salida vacía es normal cuando todas las fechas ya están cargadas (10 fechas, del 29/11 al 08/12).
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
| Correo en los workflows | Se mantiene en el repo: ya es público en el perfil de GitHub. |
| Vencimiento del sandbox | BigQuery Sandbox: tablas, vistas y particiones vencen a los 60 días y no admite DML. Se pospone hasta terminar el proyecto. Para pasar a facturación, la tarjeta de Mercado Pago fue rechazada y PayPal no está disponible en Argentina. |

---

## Mediciones

| Métrica | Valor | Fuente |
| :--- | :--- | :--- |
| Tamaño del paquete diario (2026-12-04) | 325.261 KB comprimidos, 16 zips válidos + 1 vacío | Diccionario de datos |
| Filas leídas, paquete 2026-12-04 | 14.736.611 | Diccionario de datos |
| Corrida del cargador, paquete 2026-12-08 | 16 zips, ≈ 14,1 millones de filas leídas, **31.622 precios guardados** (≈ 0,22 %) | Reproceso manual |
| Tiempo de procesamiento del cargador | **≈ 70 s** (suma de los tiempos por zip) | Reproceso manual |
| Zips más pesados | comercio 15: 3.897.502 filas en 19,75 s; comercio 10: 3.518.830 filas en 19,67 s | Reproceso manual |
| Resumen de la carga 2026-12-08 | 28 comercios, 1.613 sucursales, 31.622 precios, 16 filas de log | Reproceso manual |
| Corrida diaria completa (del disparo al correo) | **≈ 3 min** | Medición propia |
| Resto de la corrida (por diferencia) | ≈ 2 min: descarga del zip, carga final a BigQuery, consultas y envío del correo | Cálculo a partir de las dos filas anteriores |

---

## Limitaciones y riesgos abiertos

- **Vencimiento a 60 días del sandbox:** el backfill empieza a vencer a fines de enero de 2027.
- **Canasta fija:** como los zips se borran a los 7 días y el portal conserva solo 7, no se puede reconstruir historia de EANs agregados más adelante.
