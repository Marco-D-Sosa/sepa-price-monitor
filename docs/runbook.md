# Runbook de operación

Guía para cuando llega un aviso de error o algo no se cargó. Los comandos asumen que el contenedor se llama `n8n` (definido en `docker-compose.yml`) y que Docker Desktop está corriendo.

---

## 1. Qué avisos llegan

| Aviso | Quién lo envía | Qué significa |
| :--- | :--- | :--- |
| Error de workflow | `sepa-error-handler` (Gmail) | Falló algún nodo de `sepa-price-monitor`: portal caído, catálogo sin fechas, error en el cargador, etc. El correo trae el último nodo ejecutado, el mensaje y el enlace a la ejecución. |
| Alerta de precios | `sepa-price-monitor` (Gmail) | La ingesta terminó bien y hay variaciones atípicas de `precio_lista` (bajas de 50 % o más o subas de 100 % o más) respecto del día anterior. No es un error. |

---

## 2. Diagnóstico en orden

1. **Abrí el enlace del correo** (o la pestaña *Executions* de n8n en `http://localhost:5678`) y mirá qué nodo falló y con qué mensaje.
2. **Consultá `run_log`** para ver qué pasó con cada zip del día afectado:

```sql
SELECT fecha_ejecucion, archivo, id_comercio, grupo_sepa, estado,
       filas_leidas, filas_guardadas, ROUND(duracion_seg, 1) AS seg, error
FROM `sepa-price-monitor.sepa_monitor.run_log`
WHERE fecha_paquete = DATE '2026-12-08'   -- cambiar por la fecha afectada
ORDER BY fecha_ejecucion DESC, archivo;
```

3. **Interpretá el estado de cada archivo:**

| `estado` | Qué significa | Acción |
| :--- | :--- | :--- |
| `OK` | Procesado y cargado. | Ninguna. |
| `SIN_SUCURSALES_ZONA` | El comercio no tiene sucursales en la zona filtrada. | Normal, ninguna. |
| `OMITIDO_SEPA2` | El comercio estaba en `sepa_1` y en `sepa_2`; prevalece `sepa_2`. | Normal, ninguna. |
| `VACIO` | El zip interno pesa 0 KB. | Normal si es un caso aislado; se registra y se omite. |
| `ERROR_ZIP` | Falló el procesamiento de ese zip interno (ver columna `error`). | Reprocesar el día (sección 3). |

---

## 3. Reprocesar un día

Un día con `ERROR_ZIP` queda **parcialmente cargado** y el workflow **no lo reintenta solo**, porque considera "cargada" cualquier fecha con filas en `fact_precios`. Hay que reprocesarlo a mano. El cargador es idempotente: reemplaza la partición de esa fecha, así que no duplica filas.

1. Verificá que el zip siga en `data/` con el nombre `sepa_AAAA-MM-DD.zip`. Se eliminan a los 7 días; si ya no está, se puede volver a bajar desde el portal mientras esté dentro de su ventana de 7 días.
2. Corré el cargador dentro del contenedor, reemplazando la fecha:

```bash
docker exec n8n python -u /workspace/scripts/sepa_loader.py --fecha AAAA-MM-DD --zip /workspace/data/sepa_AAAA-MM-DD.zip
```

3. Un código de salida 0 indica que todo terminó bien; 1 indica que hubo algún error (el detalle sale por pantalla).
4. Repetí la consulta de la sección 2 y confirmá que los archivos de la última `fecha_ejecucion` están en `OK`. Si el problema persiste, el mensaje de la columna `error` indica el zip y la causa.

Para correr un control de calidad completo sobre lo cargado, usar `sql/quality_checks.sql`.

---

## 4. Casos frecuentes

| Síntoma | Causa probable | Qué hacer |
| :--- | :--- | :--- |
| Error "El catálogo CKAN no devolvió fechas" | Cambió el formato de la descripción de los recursos del portal o el portal está caído. | Abrir el nodo `Obtener catalogo SEPA`, revisar la respuesta y ajustar la expresión regular del nodo `Detectar fechas faltantes` si cambió el texto. |
| No llega ningún correo (ni de error ni de alerta) | Vencimiento de la autorización OAuth de Gmail (ver sección 5) o Docker apagado. | Revisar la credencial de Gmail en n8n y que el contenedor esté corriendo (`docker ps`). |
| El workflow no corrió a la hora del trigger | La PC o Docker Desktop estaban apagados. | Al levantar el contenedor, el disparador de inicio completa los días pendientes dentro de la ventana de 7 días. |
| Un día falta en `fact_precios` y ya pasaron más de 7 días | El portal solo conserva los últimos 7 días. | No es recuperable; documentar el hueco. |
| Fallan consultas o falta historia antigua en BigQuery | Vencimiento de 60 días del BigQuery Sandbox (aceptado; ver `README.md`, sección de limitaciones). | El reporte de Power BI conserva la instantánea importada. Para seguir cargando después del vencimiento, ejecutar antes `sql/schema.sql` y `sql/views.sql`, de modo que las tablas vuelvan con su partición y clustering. La historia vencida no se recupera. |

---

## 5. Autorización de Gmail (OAuth2)

Si la app OAuth de Google Cloud está en estado **Testing**, las autorizaciones y sus refresh tokens **vencen a los 7 días**, y a partir de ahí los correos de alerta y de error dejan de enviarse justo cuando hacen falta.

Para evitarlo:

1. En Google Cloud Console, en *Google Auth Platform → Audience*, pasar la app a **In production** (botón *Publish app*). Para uso personal con tu propia cuenta no hace falta completar la verificación, solo aceptar la pantalla de "app no verificada" al autorizar.
2. En n8n, **reconectar la credencial de Gmail una vez** después de publicar, porque el token emitido antes sigue siendo de tipo Testing.
3. Probar con un envío manual desde el workflow de errores.
