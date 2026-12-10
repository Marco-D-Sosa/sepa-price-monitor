-- ============================================================================
-- Proyecto: sepa-price-monitor
-- Dataset:  sepa_monitor
-- Nota:     Vistas regenerables (CREATE OR REPLACE VIEW) por límite de 60 días
--           de BigQuery Sandbox.
-- ============================================================================

-- 1. Dimensión consolidada de sucursales y banderas (snapshot vigente más reciente)
CREATE OR REPLACE VIEW `sepa_monitor.vw_dim_sucursales` AS
SELECT
  CONCAT(s.id_comercio, '-', s.id_bandera, '-', s.id_sucursal) AS sucursal_key,
  CONCAT(s.id_comercio, '-', s.id_bandera) AS bandera_key,
  s.id_comercio,
  s.id_bandera,
  c.bandera_nombre,
  c.razon_social,
  s.id_sucursal,
  s.nombre AS sucursal_nombre,
  s.tipo AS sucursal_tipo,
  s.calle,
  s.numero,
  s.codigo_postal,
  s.localidad,
  s.provincia,
  s.subzona,
  s.latitud,
  s.longitud,
  s.fecha_paquete AS fecha_ultima_foto
FROM `sepa_monitor.dim_sucursales` AS s
INNER JOIN `sepa_monitor.dim_comercios` AS c
  ON s.fecha_paquete = c.fecha_paquete
  AND s.id_comercio = c.id_comercio
  AND s.id_bandera = c.id_bandera
WHERE
  c.datos_vigentes = TRUE
  AND s.subzona IN ('CABA', 'GBA', 'La Plata', 'Mar del Plata')
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY s.id_comercio, s.id_bandera, s.id_sucursal
  ORDER BY s.fecha_paquete DESC
) = 1;


-- 2. Tabla de hechos de precios diarios válidos
CREATE OR REPLACE VIEW `sepa_monitor.vw_fact_precios` AS
SELECT
  f.fecha_paquete,
  CONCAT(f.id_comercio, '-', f.id_bandera, '-', f.id_sucursal) AS sucursal_key,
  f.ean,
  f.descripcion_cadena,
  f.precio_lista,
  f.precio_referencia,
  f.unidad_referencia,
  f.precio_promo1,
  f.leyenda_promo1,
  f.precio_promo2,
  f.leyenda_promo2,
  f.tiene_promo,
  f.precio_promo1 IS NOT NULL AS tiene_promo1,
  f.precio_promo2 IS NOT NULL AS tiene_promo2,
  f.descuento_promo1_pct
FROM `sepa_monitor.fact_precios` AS f
INNER JOIN `sepa_monitor.dim_productos` AS p
  ON f.ean = p.ean
INNER JOIN `sepa_monitor.dim_comercios` AS c
  ON f.fecha_paquete = c.fecha_paquete
  AND f.id_comercio = c.id_comercio
  AND f.id_bandera = c.id_bandera
INNER JOIN `sepa_monitor.dim_sucursales` AS s
  ON f.fecha_paquete = s.fecha_paquete
  AND f.id_comercio = s.id_comercio
  AND f.id_bandera = s.id_bandera
  AND f.id_sucursal = s.id_sucursal
WHERE
  f.datos_vigentes = TRUE
  AND c.datos_vigentes = TRUE
  AND f.precio_lista IS NOT NULL
  AND f.precio_lista > 0
  AND s.subzona IN ('CABA', 'GBA', 'La Plata', 'Mar del Plata');


-- 3. Dimensión de productos con indicador dinámico de canasta comparable
CREATE OR REPLACE VIEW `sepa_monitor.vw_dim_productos` AS
WITH cobertura AS (
  SELECT
    f.ean,
    COUNT(DISTINCT s.bandera_key) AS banderas_con_dato,
    COUNT(DISTINCT f.fecha_paquete) AS dias_con_dato
  FROM `sepa_monitor.vw_fact_precios` AS f
  INNER JOIN `sepa_monitor.vw_dim_sucursales` AS s
    ON f.sucursal_key = s.sucursal_key
  GROUP BY f.ean
),
total_dias AS (
  SELECT COUNT(DISTINCT fecha_paquete) AS dias_totales
  FROM `sepa_monitor.vw_fact_precios`
)
SELECT
  p.ean,
  p.categoria,
  p.producto_canonico,
  p.marca,
  p.contenido_neto,
  p.unidad_medida,
  COALESCE(c.banderas_con_dato, 0) AS banderas_con_dato,
  COALESCE(c.dias_con_dato, 0) AS dias_con_dato,
  (
    COALESCE(c.banderas_con_dato, 0) >= 12
    AND COALESCE(c.dias_con_dato, 0) = td.dias_totales
  ) AS es_canasta_comparable
FROM `sepa_monitor.dim_productos` AS p
LEFT JOIN cobertura AS c
  ON p.ean = c.ean
CROSS JOIN total_dias AS td;