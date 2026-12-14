# Estructura del modelo y catálogo de medidas DAX

**Reporte:** `powerbi/sepa_price_monitor.pbix`

**Medidas (script reproducible):** `powerbi/medidas.tmdl`, exportado desde *TMDL View* en Power BI Desktop. Recrea únicamente la tabla `_medidas` (67 medidas); las vistas, las relaciones y las demás tablas deben existir en el modelo, con los renombres y la tabla de fechas descritos en la sección 1 (*Renombres de columnas y tabla de fechas*).

**Tema visual:** `powerbi/theme.json` (*SEPA Monitor Ejecutivo*).

**Modo de conexión:** importación desde Google BigQuery (`sepa_monitor`), para conservar una instantánea local frente al vencimiento de 60 días de BigQuery Sandbox.

**Fecha de corte de los datos:** 13/12/2026.

---

## 1. Estructura del modelo y del reporte

### Tablas y relaciones
- **Esquema estrella comercial (`1:*`, dirección única):**
  - **`vw_fact_precios` (hechos):** granularidad `(fecha_paquete, sucursal_key, ean)`, filtrada a `datos_vigentes = TRUE` y `precio_lista > 0` en CABA, GBA, La Plata y Mar del Plata. Incluye 23 EAN monitoreados en 4 categorías (*Almacén básico*, *Bebidas sin alcohol*, *Lácteos* y *Limpieza*) y 500.114 registros en 15 paquetes diarios (29/11 al 13/12/2026).
  - **`vw_dim_sucursales` (dimensión geográfica y comercial):** clave `sucursal_key`, vinculada a `vw_fact_precios`; atributos `bandera_key`, `Bandera`, `subzona`, `localidad` y `provincia`.
  - **`vw_dim_productos` (dimensión de catálogo):** clave `ean`, vinculada a `vw_fact_precios`; atributos `producto_canonico`, `categoria` y `es_canasta_comparable` (`TRUE` en 22 de los 23 EAN, los que están presentes en 12 o más banderas y en el 100 % de las jornadas).
  - **`dim_fecha` (calendario DAX):** columna `Date` marcada como tabla de fechas y vinculada `1:*` con `vw_fact_precios[fecha_paquete]`.
- **Tablas independientes (sin relaciones):**
  - **`run_log`:** bitácora acumulativa de las ingestas diarias que ejecuta n8n (327 registros de archivos entre el 29/11/2026 y el 13/12/2026, con cortes `sepa_1` y `sepa_2`). Se mantiene aislada para evitar filtros cruzados inválidos desde las dimensiones comerciales.
  - **`_medidas`:** tabla que aloja exclusivamente las medidas DAX del proyecto.

### Renombres de columnas y tabla de fechas
Las medidas de `medidas.tmdl` usan nombres que se definen en Power Query, no en BigQuery. Para recrear el modelo hay que aplicar estos renombres antes de importar el TMDL.

- **`vw_dim_sucursales`:** `bandera_nombre` pasa a `Bandera`. El resto de las columnas conserva el nombre de la vista.
- **`run_log`:** se renombran nueve columnas con `Table.RenameColumns`; `archivo` y `tamano_bytes` conservan su nombre.

| Columna en BigQuery | Nombre en el modelo |
| :--- | :--- |
| `fecha_paquete` | `Paquete` |
| `fecha_ejecucion` | `Ejecucion` |
| `id_comercio` | `Comercio` |
| `grupo_sepa` | `Corte` |
| `estado` | `Estado` |
| `duracion_seg` | `Duracion (s)` |
| `filas_leidas` | `Filas leidas` |
| `filas_guardadas` | `Filas guardadas` |
| `error` | `Detalle error` |

- **`dim_fecha`:** tabla calculada (no está en BigQuery). Después de crearla, marcar la columna `Date` como tabla de fechas y relacionarla `1:*` con `vw_fact_precios[fecha_paquete]`.

```dax
dim_fecha = 
VAR MinFecha = MIN(vw_fact_precios[fecha_paquete])
VAR MaxFecha = MAX(vw_fact_precios[fecha_paquete])
RETURN
ADDCOLUMNS(
    CALENDAR(MinFecha, MaxFecha),
    "fecha_texto", FORMAT([Date], "yyyy-mm-dd"),
    "dia_semana_num", WEEKDAY([Date], 2),
    "dia_semana", FORMAT([Date], "ddd"),
    "es_fin_de_semana", WEEKDAY([Date], 2) >= 6
)
```

### Páginas (`1920 × 1080` px)
- **Visibles (4):**
  1. **`a. Índice Base 100`:** segmentadores sincronizados (`subzona`, `categoria`, `Bandera` y botón para restablecer), 4 tarjetas KPI, ranking horizontal de banderas por `[Indice Canasta Comparable]` con barras de error por categoría y una línea constante en 100, y una matriz de calor `Bandera × Categoría`.
  2. **`b. Competitividad y Dispersión`:** segmentadores sincronizados, 4 tarjetas KPI, un gráfico de dispersión de `[Precio Relativo Mediana %]` (eje X, línea en 100 %) contra `[CV Espacial Precio %]` (eje Y, línea del promedio en 1,47 %) con tamaño por `[Sucursales con Dato]`, y un ranking horizontal de dispersión espacial por producto con formato condicional por tramos.
  3. **`c. Promociones`:** segmentadores sincronizados, 4 tarjetas KPI, un gráfico de dispersión de `[Frecuencia promocional]` contra `[Profundidad media]` con tamaño por `[Participación de canasta]` (solo evalúa `promo1` y excluye `promo2`), un gráfico combinado de columnas y línea por categoría y una matriz de calor `Bandera × Categoría`.
  4. **`d. Frescura ETL`:** segmentadores propios de auditoría (`Paquete` y `Estado`, con botón para restablecer), 4 tarjetas KPI operativos sobre `run_log`, un gráfico combinado diario de filas guardadas contra filas leídas, columnas apiladas por corte (`sepa_1` frente a `sepa_2`) y una tabla de bitácora con formato condicional para archivos `VACIO` (0 KB) y errores.
- **Ocultas (2):**
  1. **`Tooltip - Detalle Bandera` (`340 x 230` px):** asignada al ranking principal y a la matriz Bandera × Categoría de la página a.
  2. **`Tooltip - Detalle Producto` (`360 × 230` px):** asignada al ranking de dispersión por producto de la página b; muestra el precio mínimo, mediano y máximo, y el ratio máximo/mínimo entre sucursales.

---

## 2. Catálogo de medidas DAX (`_medidas`)

67 medidas, agrupadas según el uso que tienen en el reporte. Las medidas de **texto** y de **color** alimentan títulos dinámicos, tarjetas y formato condicional.

### A. Cobertura y estadística de precios

| Medida | Devuelve | Qué calcula |
| :--- | :--- | :--- |
| `Observaciones` | Entero | Cantidad de filas de `vw_fact_precios` en el contexto activo. |
| `Sucursales con Dato` | Entero | Sucursales distintas con al menos un precio en el contexto activo. |
| `Sucursales Activas Zona` | Entero | Sucursales de `vw_dim_sucursales` dentro de la zona filtrada. |
| `Cobertura Sucursales %` | Porcentaje | `Sucursales con Dato / Sucursales Activas Zona`. |
| `Precio Lista Promedio` | Decimal | Media aritmética de `precio_lista`. |
| `Precio Lista Mediana` | Decimal | Mediana de `precio_lista`. |
| `Desvio Estandar Lista` | Decimal | Desvío estándar muestral de `precio_lista`; vacío si hay una sola observación. |
| `CV Precio Lista %` | Porcentaje | Desvío estándar sobre promedio de `precio_lista`: variabilidad relativa del precio en la selección. |
| `IQR Precio Lista` | Decimal | Rango intercuartil de `precio_lista` (percentil 75 menos percentil 25). |
| `EANs Comparables con Dato` | Entero | EAN distintos con `es_canasta_comparable = TRUE` que tienen precio en la selección. |
| `Cobertura de canasta` | Texto | `N / 23 EAN`: EAN comparables con dato sobre el total de la canasta (el 23 está escrito fijo en la medida). |
| `KPI Ref Cobertura` | Texto | `X de Y suc. (Z %)`: sucursales con dato sobre las activas de la zona. |

### B. Índice de canasta Base 100: página a

| Medida | Devuelve | Qué calcula |
| :--- | :--- | :--- |
| `Indice Canasta Comparable` | Decimal | Para cada EAN comparable divide el precio promedio de la selección por la referencia de mercado (el promedio de los precios promedio de todas las banderas, que ignora el filtro de bandera y sucursal pero respeta los de zona y categoría), multiplica por 100 y promedia los EAN con el mismo peso. Los faltantes no se imputan. 100 equivale al promedio del mercado. |
| `Titulo Dinamico Indice Canasta` | Texto | Título del ranking: brecha en puntos entre la bandera más barata y la más cara, con sus valores. Con menos de 2 banderas muestra un título genérico. |
| `Color Semántico Índice` | Color (HEX) | Verde (`#0D9488`) si el índice es menor que 98, gris (`#64748B`) entre 98 y 102 o sin dato, y rojo (`#E11D48`) si supera 102. |
| `Indice Min Categoria` | Decimal | Menor valor del índice entre las categorías de la selección; límite inferior de las barras de error. |
| `Indice Max Categoria` | Decimal | Mayor valor del índice entre las categorías de la selección; límite superior de las barras de error. |
| `Titulo Dinamico Matriz Categorias` | Texto | Identifica la categoría con mayor brecha entre banderas (máximo menos mínimo del índice) y la informa en puntos. |
| `Bandera mas economica` | Texto | Nombre de la bandera con menor `Indice Canasta Comparable`. |
| `KPI Ref Bandera Economica` | Texto | `valor • ±puntos vs. mercado` de la bandera más barata. |
| `Bandera mas cara` | Texto | Nombre de la bandera con mayor `Indice Canasta Comparable`. |
| `KPI Ref Bandera Cara` | Texto | `valor • ±puntos vs. mercado` de la bandera más cara. |
| `Brecha entre extremos` | Texto | `X pts`: diferencia entre el índice más alto y el más bajo entre banderas con dato. |
| `KPI Ref Brecha` | Texto | Etiqueta fija: "Amplitud entre banderas activas". |

### C. Competitividad y dispersión espacial: página b

| Medida | Devuelve | Qué calcula |
| :--- | :--- | :--- |
| `Precio Relativo Mediana %` | Porcentaje | Promedia entre EAN comparables el cociente entre el precio promedio de la bandera y la mediana de los precios promedio de las banderas con dato. 100 % equivale a estar en la mediana. |
| `% EAN Lider o Empate Minimo` | Porcentaje | Proporción de EAN comparables evaluados en los que el precio promedio de la bandera iguala o es el menor del mercado (tolerancia de $0,01). |
| `CV Espacial Precio %` | Porcentaje | Por EAN, coeficiente de variación (desvío poblacional sobre media) de los precios promedio entre sucursales; luego promedia entre EAN. Queda vacío con menos de 2 sucursales con dato. |
| `Dispersion intra-cadena` | Porcentaje | Promedio por bandera del `CV Espacial Precio %`. |
| `Ratio Max Min Precio` | Decimal | Por EAN, cociente entre el precio promedio de la sucursal más cara y el de la más barata; luego promedia entre EAN. Vacío con menos de 2 sucursales. |
| `Lider vs mediana` | Texto | Bandera con menor `Precio Relativo Mediana %`. |
| `KPI Lider Mediana Ref` | Texto | `X % • ±puntos vs. mediana` de la bandera líder. |
| `Mayor liderazgo en minimos` | Texto | Bandera con mayor `% EAN Lider o Empate Minimo`. |
| `KPI Lider Minimos Ref` | Texto | `X % de EAN evaluados en mínimo` de esa bandera. |
| `KPI Dispersion Intra Ref` | Texto | Etiqueta fija: "Variación media entre sucursales propias". |
| `Producto mas disperso` | Texto | Producto canónico con mayor `CV Espacial Precio %`. |
| `KPI Producto Disperso Ref` | Texto | `CV X % • Ratio Y x Máx/Mín` del producto más disperso. |
| `Precio Min Sucursal` | Decimal | Menor precio promedio entre las sucursales con dato (tooltip de producto). |
| `Precio Mediana Sucursal` | Decimal | Mediana del precio promedio entre las sucursales con dato (tooltip de producto). |
| `Precio Max Sucursal` | Decimal | Mayor precio promedio entre las sucursales con dato (tooltip de producto). |
| `Titulo Dinamico Scatter Competitividad` | Texto | Título del gráfico: bandera líder frente a la mediana y dispersión intra-cadena media. |
| `Titulo Dinamico Dispersion EAN` | Texto | Título del ranking: producto con mayor dispersión espacial y su coeficiente de variación. |

### D. Promociones generales (`promo1`): página c

| Medida | Devuelve | Qué calcula |
| :--- | :--- | :--- |
| `Frecuencia promocional` | Porcentaje | Proporción de observaciones con promoción general activa (`tiene_promo1 = TRUE`) sobre el total. |
| `Profundidad media` | Porcentaje | Promedio del descuento `(precio_lista − precio_promo1) / precio_lista` sobre observaciones con `promo1` válida (mayor que 0 y menor que el precio de lista). |
| `Frecuencia Promo2 %` | Porcentaje | Proporción de observaciones con segunda promoción (`tiene_promo2 = TRUE`). Se mantiene solo como control y no se usa en los visuales: puede depender de un medio de pago o de fidelidad. |
| `Participación de canasta` | Porcentaje | EAN distintos con al menos una observación con `promo1` sobre los EAN distintos de la selección. |
| `KPI Promos Ref Frecuencia` | Texto | `N registros con oferta activa`. |
| `KPI Promos Ref Profundidad` | Texto | Etiqueta fija: "Descuento promedio sobre precio de lista". |
| `KPI Promos Ref Participacion` | Texto | `N de M EAN con al menos 1 oferta`. |
| `Bandera más promocional` | Texto | Bandera con mayor `Frecuencia promocional` (considera solo banderas con frecuencia mayor que 0). |
| `KPI Bandera Top Promo Ref` | Texto | `Frecuencia X % • Profundidad Y %` de esa bandera. |
| `Titulo Dinamico Scatter Promos` | Texto | Título del gráfico: bandera líder en frecuencia y profundidad media. |
| `Titulo Dinamico Promos Categoria` | Texto | Título del gráfico por categoría: categoría con mayor frecuencia de ofertas. |

### E. Frescura y auditoría ETL (`run_log`): página d

| Medida | Devuelve | Qué calcula |
| :--- | :--- | :--- |
| `Último paquete cargado` | Texto | Fecha (`dd/MM/yyyy`) del paquete más reciente en `run_log`. |
| `ETL Ref Desfase Dias` | Texto | `Últ. corrida: dd/MM • N días vs. hoy`: días entre el último paquete y la fecha actual (usa `TODAY()`). |
| `Última corrida n8n` | Texto | Fecha y hora (`dd/MM HH:mm`) de la última ejecución registrada. |
| `ETL Ref Duracion Ultima` | Texto | `Tiempo total: Xm Ys (Z s)`: suma de `Duracion (s)` de la última ejecución. |
| `Archivos válidos por jornada` | Texto | `N / día`: registros con `tamano_bytes > 0` y sin detalle de error, divididos por las jornadas (paquetes) auditadas. |
| `ETL Ref Esperado SEPA` | Texto | Referencia fija ("Esperado: 15 a 17 por jornada"), más la cantidad de vacíos y de jornadas auditadas y la cantidad de errores (estados distintos de `OK`, `VACIO` y `SIN_SUCURSALES_ZONA`). |
| `Tasa de filtrado canasta` | Porcentaje | `Filas guardadas / Filas leidas`: proporción de filas crudas que quedan en la canasta. |
| `ETL Ref Volumen Filas` | Texto | `Xk guardadas de Y M leídas`. |
| `ETL Filas Guardadas` | Entero | Suma de filas de la canasta guardadas en BigQuery. |
| `ETL Filas Leidas` | Entero | Suma de filas crudas leídas desde los CSV de SEPA. |
| `ETL Archivos Procesados` | Entero | Cantidad de registros de `run_log`. |
| `Tamano KB` | Decimal | Volumen procesado (`tamano_bytes`) expresado en kilobytes. |
| `Color Fondo Bitacora ETL` | Color (HEX) | Ámbar (`#FEF3C7`) para archivos `VACIO` o de 0 bytes, rosado (`#FFE4E6`) para estados de error (distintos de `OK` y `SIN_SUCURSALES_ZONA`); sin color en el resto. |
| `Titulo Dinamico ETL Volumen` | Texto | Título del gráfico de volumen: paquetes auditados y promedio diario de filas guardadas sobre filas leídas. |
| `Titulo Dinamico ETL Bitacora` | Texto | Título de la tabla de auditoría: archivos totales, vacíos tolerados y archivos con error. |

---

## 3. Notas de uso

- **Fecha de corte:** el reporte es una instantánea al 13/12/2026. Las medidas que usan `TODAY()` (`ETL Ref Desfase Dias`) muestran un desfase que crece si el archivo se abre más adelante.
- **Medidas de `run_log`:** como la tabla no tiene relaciones, las medidas ETL no responden a los segmentadores de zona, categoría o bandera.
- **Valores escritos fijos:** el total de 23 EAN en `Cobertura de canasta`, la referencia de 15 a 17 archivos con dato por jornada en `ETL Ref Esperado SEPA` y los umbrales de 98 y 102 en `Color Semántico Índice`.
- **Precios de góndola:** los datos son precios de lista informados por los comercios, no ventas. La historia disponible es de pocas semanas, por lo que el reporte no sostiene conclusiones de tendencia.
