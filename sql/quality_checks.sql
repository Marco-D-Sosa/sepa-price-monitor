-- 1. Cobertura diaria y separación de comercios vigentes vs congelados (ej. comercio 11 de 2021)
SELECT
  fecha_paquete,
  datos_vigentes,
  COUNT(DISTINCT CONCAT(id_comercio, '-', id_bandera)) AS banderas,
  COUNT(DISTINCT CONCAT(id_comercio, '-', id_bandera, '-', id_sucursal)) AS sucursales,
  COUNT(*) AS filas_precios,
  COUNTIF(tiene_promo) AS filas_con_promo
FROM `sepa-price-monitor.sepa_monitor.fact_precios`
GROUP BY 1, 2
ORDER BY 1 DESC, 2 DESC;

-- 2. Chequeo de duplicados en la clave primaria de fact_precios (esperado: 0 filas)
SELECT
  fecha_paquete,
  id_comercio,
  id_bandera,
  id_sucursal,
  ean,
  COUNT(*) AS repeticiones
FROM `sepa-price-monitor.sepa_monitor.fact_precios`
GROUP BY 1, 2, 3, 4, 5
HAVING COUNT(*) > 1;

-- 3. Precios de lista nulos, <= 0 o anómalos (> 3x o < 0.3x de la mediana diaria del producto)
WITH medianas AS (
  SELECT DISTINCT
    fecha_paquete,
    ean,
    PERCENTILE_CONT(precio_lista, 0.5) OVER (PARTITION BY fecha_paquete, ean) AS mediana_dia
  FROM `sepa-price-monitor.sepa_monitor.fact_precios`
  WHERE datos_vigentes = TRUE AND precio_lista > 0
)
SELECT
  f.fecha_paquete,
  f.id_comercio,
  f.id_bandera,
  f.ean,
  p.producto_canonico,
  f.precio_lista,
  ROUND(m.mediana_dia, 2) AS mediana_dia,
  ROUND(f.precio_lista / m.mediana_dia, 2) AS ratio_vs_mediana
FROM `sepa-price-monitor.sepa_monitor.fact_precios` f
JOIN medianas m USING (fecha_paquete, ean)
JOIN `sepa-price-monitor.sepa_monitor.dim_productos` p USING (ean)
WHERE f.datos_vigentes = TRUE
  AND (
    f.precio_lista IS NULL
    OR f.precio_lista <= 0
    OR f.precio_lista > m.mediana_dia * 3.0
    OR f.precio_lista < m.mediana_dia * 0.3
  )
ORDER BY ratio_vs_mediana DESC
LIMIT 50;

-- 4. Promociones mal cargadas (promo1 <= 0 o mayor/igual al precio de lista)
SELECT
  fecha_paquete,
  id_comercio,
  id_bandera,
  ean,
  precio_lista,
  precio_promo1,
  leyenda_promo1
FROM `sepa-price-monitor.sepa_monitor.fact_precios`
WHERE precio_promo1 IS NOT NULL
  AND (precio_promo1 <= 0 OR precio_promo1 >= precio_lista)
LIMIT 50;

-- 5. Sucursales de la zona sin ningún precio de la canasta en fact_precios
SELECT
  s.fecha_paquete,
  s.id_comercio,
  s.id_bandera,
  s.subzona,
  COUNT(*) AS sucursales_sin_precios
FROM `sepa-price-monitor.sepa_monitor.dim_sucursales` s
LEFT JOIN (
  SELECT DISTINCT fecha_paquete, id_comercio, id_bandera, id_sucursal
  FROM `sepa-price-monitor.sepa_monitor.fact_precios`
) f USING (fecha_paquete, id_comercio, id_bandera, id_sucursal)
WHERE f.id_sucursal IS NULL
GROUP BY 1, 2, 3, 4
ORDER BY 1 DESC, 5 DESC;

-- 6. Duplicados en la clave de dim_comercios (esperado: 0 filas)
SELECT fecha_paquete, id_comercio, id_bandera, COUNT(*) AS repeticiones
FROM `sepa-price-monitor.sepa_monitor.dim_comercios`
GROUP BY 1, 2, 3
HAVING COUNT(*) > 1;

-- 7. Duplicados en la clave de dim_sucursales (esperado: 0 filas)
SELECT fecha_paquete, id_comercio, id_bandera, id_sucursal, COUNT(*) AS repeticiones
FROM `sepa-price-monitor.sepa_monitor.dim_sucursales`
GROUP BY 1, 2, 3, 4
HAVING COUNT(*) > 1;
