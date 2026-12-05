-- Dataset: crear previamente en BigQuery Sandbox con nombre `sepa_monitor`

CREATE TABLE IF NOT EXISTS `sepa_monitor.dim_comercios` (
  fecha_paquete DATE NOT NULL,
  id_comercio STRING NOT NULL,
  id_bandera STRING NOT NULL,
  cuit STRING,
  razon_social STRING,
  bandera_nombre STRING,
  bandera_url STRING,
  ultima_actualizacion TIMESTAMP,
  datos_vigentes BOOL
)
PARTITION BY fecha_paquete;

CREATE TABLE IF NOT EXISTS `sepa_monitor.dim_sucursales` (
  fecha_paquete DATE NOT NULL,
  id_comercio STRING NOT NULL,
  id_bandera STRING NOT NULL,
  id_sucursal STRING NOT NULL,
  nombre STRING,
  tipo STRING,
  calle STRING,
  numero STRING,
  latitud FLOAT64,
  longitud FLOAT64,
  codigo_postal STRING,
  localidad STRING,
  provincia STRING,
  subzona STRING
)
PARTITION BY fecha_paquete;

CREATE TABLE IF NOT EXISTS `sepa_monitor.dim_productos` (
  ean STRING NOT NULL,
  categoria STRING NOT NULL,
  producto_canonico STRING NOT NULL,
  marca STRING,
  contenido_neto FLOAT64,
  unidad_medida STRING
);

CREATE TABLE IF NOT EXISTS `sepa_monitor.fact_precios` (
  fecha_paquete DATE NOT NULL,
  id_comercio STRING NOT NULL,
  id_bandera STRING NOT NULL,
  id_sucursal STRING NOT NULL,
  ean STRING NOT NULL,
  descripcion_cadena STRING,
  precio_lista FLOAT64,
  precio_referencia FLOAT64,
  unidad_referencia STRING,
  precio_promo1 FLOAT64,
  leyenda_promo1 STRING,
  precio_promo2 FLOAT64,
  leyenda_promo2 STRING,
  tiene_promo BOOL,
  descuento_promo1_pct FLOAT64,
  ultima_actualizacion_comercio TIMESTAMP,
  datos_vigentes BOOL
)
PARTITION BY fecha_paquete
CLUSTER BY ean, id_comercio, id_bandera;

CREATE TABLE IF NOT EXISTS `sepa_monitor.run_log` (
  fecha_ejecucion TIMESTAMP NOT NULL,
  fecha_paquete DATE NOT NULL,
  archivo STRING NOT NULL,
  id_comercio STRING,
  grupo_sepa STRING,
  tamano_bytes INT64,
  filas_leidas INT64,
  filas_guardadas INT64,
  duracion_seg FLOAT64,
  estado STRING NOT NULL,
  error STRING
);
