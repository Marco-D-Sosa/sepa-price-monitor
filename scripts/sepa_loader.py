import argparse
import csv
import io
import math
import os
import re
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from itertools import islice
from pathlib import Path

from google.cloud import bigquery

PROJECT_ID = "sepa-price-monitor"
DATASET_ID = "sepa_monitor"
CHUNK_SIZE = 50_000

DIAS_SEMANA = {
    0: ["lunes"],
    1: ["martes"],
    2: ["miercoles", "miércoles"],
    3: ["jueves"],
    4: ["viernes"],
    5: ["sabado", "sábado"],
    6: ["domingo"],
}

SCHEMA_DIM_COMERCIOS = [
    bigquery.SchemaField("fecha_paquete", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("id_comercio", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_bandera", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("cuit", "STRING"),
    bigquery.SchemaField("razon_social", "STRING"),
    bigquery.SchemaField("bandera_nombre", "STRING"),
    bigquery.SchemaField("bandera_url", "STRING"),
    bigquery.SchemaField("ultima_actualizacion", "TIMESTAMP"),
    bigquery.SchemaField("datos_vigentes", "BOOL"),
]

SCHEMA_DIM_SUCURSALES = [
    bigquery.SchemaField("fecha_paquete", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("id_comercio", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_bandera", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_sucursal", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("nombre", "STRING"),
    bigquery.SchemaField("tipo", "STRING"),
    bigquery.SchemaField("calle", "STRING"),
    bigquery.SchemaField("numero", "STRING"),
    bigquery.SchemaField("latitud", "FLOAT64"),
    bigquery.SchemaField("longitud", "FLOAT64"),
    bigquery.SchemaField("codigo_postal", "STRING"),
    bigquery.SchemaField("localidad", "STRING"),
    bigquery.SchemaField("provincia", "STRING"),
    bigquery.SchemaField("subzona", "STRING"),
]

SCHEMA_DIM_PRODUCTOS = [
    bigquery.SchemaField("ean", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("categoria", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("producto_canonico", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("marca", "STRING"),
    bigquery.SchemaField("contenido_neto", "FLOAT64"),
    bigquery.SchemaField("unidad_medida", "STRING"),
]

SCHEMA_FACT_PRECIOS = [
    bigquery.SchemaField("fecha_paquete", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("id_comercio", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_bandera", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_sucursal", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("ean", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("descripcion_cadena", "STRING"),
    bigquery.SchemaField("precio_lista", "FLOAT64"),
    bigquery.SchemaField("precio_referencia", "FLOAT64"),
    bigquery.SchemaField("unidad_referencia", "STRING"),
    bigquery.SchemaField("precio_promo1", "FLOAT64"),
    bigquery.SchemaField("leyenda_promo1", "STRING"),
    bigquery.SchemaField("precio_promo2", "FLOAT64"),
    bigquery.SchemaField("leyenda_promo2", "STRING"),
    bigquery.SchemaField("tiene_promo", "BOOL"),
    bigquery.SchemaField("descuento_promo1_pct", "FLOAT64"),
    bigquery.SchemaField("ultima_actualizacion_comercio", "TIMESTAMP"),
    bigquery.SchemaField("datos_vigentes", "BOOL"),
]

SCHEMA_RUN_LOG = [
    bigquery.SchemaField("fecha_ejecucion", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("fecha_paquete", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("archivo", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("id_comercio", "STRING"),
    bigquery.SchemaField("grupo_sepa", "STRING"),
    bigquery.SchemaField("tamano_bytes", "INT64"),
    bigquery.SchemaField("filas_leidas", "INT64"),
    bigquery.SchemaField("filas_guardadas", "INT64"),
    bigquery.SchemaField("duracion_seg", "FLOAT64"),
    bigquery.SchemaField("estado", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("error", "STRING"),
]


def clean_str(val: str) -> str | None:
    s = val.strip()
    return s if s else None


def parse_float(val: str) -> float | None:
    s = val.strip().replace(",", ".")
    if not s:
        return None
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def parse_iso_ts(val: str | None) -> datetime | None:
    if not val:
        return None
    s = val.strip()
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def classify_subzona(prov: str, lat_s: str, lon_s: str) -> str | None:
    prov_clean = prov.strip()
    if prov_clean not in ("AR-B", "AR-C"):
        return None
    lat = parse_float(lat_s)
    lon = parse_float(lon_s)
    if lat is None or lon is None:
        return None

    if (-38.20 <= lat <= -37.85) and (-57.80 <= lon <= -57.45):
        return "Mar del Plata"

    if (-35.10 <= lat <= -34.25) and (-59.00 <= lon <= -57.80):
        if prov_clean == "AR-C" and (-34.71 <= lat <= -34.52) and (-58.54 <= lon <= -58.33):
            return "CABA"
        if (-35.05 <= lat <= -34.80) and (-58.15 <= lon <= -57.80):
            return "La Plata"
        return "GBA"

    return None


def open_csv_stream(izf: zipfile.ZipFile, member: str):
    with izf.open(member) as f:
        sample = f.read(4096)
    if sample.startswith(b"\xef\xbb\xbf"):
        enc = "utf-8-sig"
    else:
        try:
            sample.decode("utf-8")
            enc = "utf-8"
        except UnicodeDecodeError:
            enc = "cp1252"
    stream = io.TextIOWrapper(izf.open(member), encoding=enc, errors="replace", newline="")
    return csv.reader(stream, delimiter="|")


def find_member(izf: zipfile.ZipFile, target_name: str) -> str | None:
    for m in izf.namelist():
        if os.path.basename(m).lower() == target_name:
            return m
    return None


def zip_matches_date(zip_path: Path, fecha_str: str) -> bool:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            return any(fecha_str in name for name in zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def find_package_zip(data_dir: Path, target_date: date) -> Path:
    fecha_str = target_date.isoformat()
    by_date = sorted(data_dir.glob(f"*{fecha_str}*.zip"))
    if by_date:
        return by_date[0]

    for dia in DIAS_SEMANA[target_date.weekday()]:
        candidate = data_dir / f"sepa_{dia}.zip"
        if candidate.exists():
            if zip_matches_date(candidate, fecha_str):
                return candidate
            raise ValueError(
                f"El archivo {candidate.name} existe pero no corresponde a la fecha {fecha_str}."
            )

    raise FileNotFoundError(
        f"No se encontró paquete zip para {fecha_str} en {data_dir} "
        f"(buscado: *{fecha_str}*.zip o sepa_{DIAS_SEMANA[target_date.weekday()][0]}.zip)."
    )


def load_canasta(canasta_path: Path) -> list[dict]:
    if not canasta_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de canasta: {canasta_path}")
    productos = []
    with open(canasta_path, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            ean = row["ean"].strip()
            if not ean:
                continue
            productos.append(
                {
                    "ean": ean,
                    "categoria": row["categoria"].strip(),
                    "producto_canonico": row["producto_canonico"].strip(),
                    "marca": clean_str(row.get("marca", "")),
                    "contenido_neto": parse_float(row.get("contenido_neto", "")),
                    "unidad_medida": clean_str(row.get("unidad_medida", "")),
                }
            )
    return productos


def upload_to_bq(
    client: bigquery.Client,
    table_ref: str,
    rows: list[dict],
    schema: list[bigquery.SchemaField],
    write_disposition: str = "WRITE_TRUNCATE",
):
    job_config = bigquery.LoadJobConfig(
        schema=schema,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=write_disposition,
    )
    job = client.load_table_from_json(rows, table_ref, job_config=job_config)
    job.result()


def process_package(
    zip_path: Path,
    target_date: date,
    canasta_rows: list[dict],
    client: bigquery.Client,
) -> bool:
    fecha_str = target_date.isoformat()
    part_suffix = target_date.strftime("%Y%m%d")
    run_ts = datetime.now(timezone.utc).isoformat()
    canasta_eans = {p["ean"] for p in canasta_rows}

    dim_comercios_rows = []
    dim_sucursales_rows = []
    fact_precios_rows = []
    run_log_rows = []
    seen_fact_keys = set()
    had_errors = False

    with zipfile.ZipFile(zip_path, "r") as zf:
        inner_infos = [
            info
            for info in sorted(zf.infolist(), key=lambda x: x.filename)
            if not info.is_dir() and info.filename.lower().endswith(".zip")
        ]

        parsed_entries = []
        for info in inner_infos:
            bname = os.path.basename(info.filename)
            match = re.match(r"(sepa_[12])_comercio-sepa-(\d+)_", bname)
            grupo = match.group(1) if match else None
            id_com = match.group(2) if match else None
            parsed_entries.append((info, bname, grupo, id_com))

        sepa2_comercios = {
            id_com
            for info, _, grupo, id_com in parsed_entries
            if grupo == "sepa_2" and id_com and info.file_size > 0
        }

        for info, bname, grupo, id_com in parsed_entries:
            t0 = time.perf_counter()
            size_bytes = info.file_size

            if size_bytes == 0:
                run_log_rows.append(
                    {
                        "fecha_ejecucion": run_ts,
                        "fecha_paquete": fecha_str,
                        "archivo": bname,
                        "id_comercio": id_com,
                        "grupo_sepa": grupo,
                        "tamano_bytes": 0,
                        "filas_leidas": 0,
                        "filas_guardadas": 0,
                        "duracion_seg": round(time.perf_counter() - t0, 3),
                        "estado": "VACIO",
                        "error": "Zip interno de 0 bytes",
                    }
                )
                continue

            if grupo == "sepa_1" and id_com in sepa2_comercios:
                run_log_rows.append(
                    {
                        "fecha_ejecucion": run_ts,
                        "fecha_paquete": fecha_str,
                        "archivo": bname,
                        "id_comercio": id_com,
                        "grupo_sepa": grupo,
                        "tamano_bytes": size_bytes,
                        "filas_leidas": 0,
                        "filas_guardadas": 0,
                        "duracion_seg": round(time.perf_counter() - t0, 3),
                        "estado": "OMITIDO_SEPA2",
                        "error": f"Comercio {id_com} actualizado en sepa_2",
                    }
                )
                continue

            filas_leidas = 0
            filas_guardadas = 0
            try:
                with zf.open(info.filename) as raw_stream, zipfile.ZipFile(raw_stream, "r") as izf:
                    m_com = find_member(izf, "comercio.csv")
                    m_suc = find_member(izf, "sucursales.csv")
                    m_prod = find_member(izf, "productos.csv")
                    if not (m_com and m_suc and m_prod):
                        raise ValueError("Falta comercio.csv, sucursales.csv o productos.csv")

                    # 1. comercio.csv
                    r_com = open_csv_stream(izf, m_com)
                    h_com = next(r_com, [])
                    ts_por_bandera = {}
                    vigente_por_bandera = {}
                    for row in r_com:
                        if len(row) != len(h_com):
                            continue
                        filas_leidas += 1
                        c_id = row[0].strip()
                        b_id = row[1].strip()
                        ts_raw = clean_str(row[6])
                        ts_dt = parse_iso_ts(ts_raw)
                        vigente = bool(ts_dt and ts_dt.date() >= (target_date - timedelta(days=7)))
                        ts_iso = ts_dt.isoformat() if ts_dt else None
                        ts_por_bandera[(c_id, b_id)] = ts_iso
                        vigente_por_bandera[(c_id, b_id)] = vigente
                        dim_comercios_rows.append(
                            {
                                "fecha_paquete": fecha_str,
                                "id_comercio": c_id,
                                "id_bandera": b_id,
                                "cuit": clean_str(row[2]),
                                "razon_social": clean_str(row[3]),
                                "bandera_nombre": clean_str(row[4]),
                                "bandera_url": clean_str(row[5]),
                                "ultima_actualizacion": ts_iso,
                                "datos_vigentes": vigente,
                            }
                        )

                    # 2. sucursales.csv -> filtro de zona primero
                    r_suc = open_csv_stream(izf, m_suc)
                    h_suc = next(r_suc, [])
                    valid_sucursales = set()
                    for row in r_suc:
                        if len(row) != len(h_suc):
                            continue
                        filas_leidas += 1
                        subzona = classify_subzona(row[13], row[7], row[8])
                        if subzona is None:
                            continue
                        c_id = row[0].strip()
                        b_id = row[1].strip()
                        s_id = row[2].strip()
                        valid_sucursales.add((c_id, b_id, s_id))
                        dim_sucursales_rows.append(
                            {
                                "fecha_paquete": fecha_str,
                                "id_comercio": c_id,
                                "id_bandera": b_id,
                                "id_sucursal": s_id,
                                "nombre": clean_str(row[3]),
                                "tipo": clean_str(row[4]),
                                "calle": clean_str(row[5]),
                                "numero": clean_str(row[6]),
                                "latitud": parse_float(row[7]),
                                "longitud": parse_float(row[8]),
                                "codigo_postal": clean_str(row[11]),
                                "localidad": clean_str(row[12]),
                                "provincia": clean_str(row[13]),
                                "subzona": subzona,
                            }
                        )

                    # 3. productos.csv -> en chunks, solo si hay sucursales en zona
                    if valid_sucursales:
                        r_prod = open_csv_stream(izf, m_prod)
                        h_prod = next(r_prod, [])
                        ncols = len(h_prod)
                        while True:
                            chunk = list(islice(r_prod, CHUNK_SIZE))
                            if not chunk:
                                break
                            for row in chunk:
                                if len(row) != ncols:
                                    continue
                                filas_leidas += 1
                                c_id = row[0].strip()
                                b_id = row[1].strip()
                                s_id = row[2].strip()
                                if (c_id, b_id, s_id) not in valid_sucursales:
                                    continue
                                if row[4].strip() != "1":
                                    continue
                                ean = row[3].strip()
                                if ean not in canasta_eans:
                                    continue

                                fact_key = (c_id, b_id, s_id, ean)
                                if fact_key in seen_fact_keys:
                                    continue
                                seen_fact_keys.add(fact_key)

                                p_lista = parse_float(row[9])
                                p_ref = parse_float(row[10])
                                u_ref = clean_str(row[12])
                                p_promo1 = parse_float(row[13])
                                l_promo1 = clean_str(row[14])
                                p_promo2 = parse_float(row[15])
                                l_promo2 = clean_str(row[16])

                                tiene_promo = bool(
                                    (p_promo1 is not None and p_promo1 > 0)
                                    or (p_promo2 is not None and p_promo2 > 0)
                                    or l_promo1
                                    or l_promo2
                                )
                                desc_pct = None
                                if (
                                    p_lista is not None
                                    and p_lista > 0
                                    and p_promo1 is not None
                                    and 0 < p_promo1 < p_lista
                                ):
                                    desc_pct = round((1.0 - p_promo1 / p_lista) * 100.0, 2)

                                fact_precios_rows.append(
                                    {
                                        "fecha_paquete": fecha_str,
                                        "id_comercio": c_id,
                                        "id_bandera": b_id,
                                        "id_sucursal": s_id,
                                        "ean": ean,
                                        "descripcion_cadena": clean_str(row[5]),
                                        "precio_lista": p_lista,
                                        "precio_referencia": p_ref,
                                        "unidad_referencia": u_ref,
                                        "precio_promo1": p_promo1,
                                        "leyenda_promo1": l_promo1,
                                        "precio_promo2": p_promo2,
                                        "leyenda_promo2": l_promo2,
                                        "tiene_promo": tiene_promo,
                                        "descuento_promo1_pct": desc_pct,
                                        "ultima_actualizacion_comercio": ts_por_bandera.get((c_id, b_id)),
                                        "datos_vigentes": vigente_por_bandera.get((c_id, b_id), False),
                                    }
                                )
                                filas_guardadas += 1

                dur = round(time.perf_counter() - t0, 3)
                estado = "OK" if valid_sucursales else "SIN_SUCURSALES_ZONA"
                run_log_rows.append(
                    {
                        "fecha_ejecucion": run_ts,
                        "fecha_paquete": fecha_str,
                        "archivo": bname,
                        "id_comercio": id_com,
                        "grupo_sepa": grupo,
                        "tamano_bytes": size_bytes,
                        "filas_leidas": filas_leidas,
                        "filas_guardadas": filas_guardadas,
                        "duracion_seg": dur,
                        "estado": estado,
                        "error": None,
                    }
                )
                print(
                    f"[{estado}] {bname} | leidas={filas_leidas:,} | guardadas={filas_guardadas:,} | {dur:.2f}s"
                )

            except Exception as exc:
                had_errors = True
                dur = round(time.perf_counter() - t0, 3)
                run_log_rows.append(
                    {
                        "fecha_ejecucion": run_ts,
                        "fecha_paquete": fecha_str,
                        "archivo": bname,
                        "id_comercio": id_com,
                        "grupo_sepa": grupo,
                        "tamano_bytes": size_bytes,
                        "filas_leidas": filas_leidas,
                        "filas_guardadas": filas_guardadas,
                        "duracion_seg": dur,
                        "estado": "ERROR_ZIP",
                        "error": str(exc)[:500],
                    }
                )
                print(f"[ERROR_ZIP] {bname}: {exc}", file=sys.stderr)

    # Carga idempotente a BigQuery por partición diaria
    base_table = f"{PROJECT_ID}.{DATASET_ID}"
    upload_to_bq(client, f"{base_table}.dim_productos", canasta_rows, SCHEMA_DIM_PRODUCTOS, "WRITE_TRUNCATE")
    if dim_comercios_rows:
        upload_to_bq(
            client,
            f"{base_table}.dim_comercios${part_suffix}",
            dim_comercios_rows,
            SCHEMA_DIM_COMERCIOS,
            "WRITE_TRUNCATE",
        )
    if dim_sucursales_rows:
        upload_to_bq(
            client,
            f"{base_table}.dim_sucursales${part_suffix}",
            dim_sucursales_rows,
            SCHEMA_DIM_SUCURSALES,
            "WRITE_TRUNCATE",
        )
    if fact_precios_rows:
        upload_to_bq(
            client,
            f"{base_table}.fact_precios${part_suffix}",
            fact_precios_rows,
            SCHEMA_FACT_PRECIOS,
            "WRITE_TRUNCATE",
        )
    if run_log_rows:
        upload_to_bq(client, f"{base_table}.run_log", run_log_rows, SCHEMA_RUN_LOG, "WRITE_APPEND")

    print(
        f"\nRESUMEN {fecha_str}: comercios={len(dim_comercios_rows)} | "
        f"sucursales={len(dim_sucursales_rows)} | precios={len(fact_precios_rows):,} | "
        f"logs={len(run_log_rows)}"
    )
    return not had_errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Cargador incremental SEPA -> BigQuery")
    parser.add_argument("--fecha", required=True, help="Fecha del paquete en formato AAAA-MM-DD")
    parser.add_argument("--zip", dest="zip_path", default=None, help="Ruta opcional al zip diario")
    args = parser.parse_args()

    try:
        target_date = date.fromisoformat(args.fecha)
    except ValueError:
        print(f"ERROR: fecha inválida '{args.fecha}'. Use AAAA-MM-DD.", file=sys.stderr)
        return 1

    repo_root = Path(__file__).resolve().parent.parent
    data_dir = repo_root / "data"
    canasta_path = repo_root / "config" / "canasta_ean.csv"
    key_path = repo_root / "config" / "gcp_key.json"

    try:
        zip_path = Path(args.zip_path) if args.zip_path else find_package_zip(data_dir, target_date)
        canasta_rows = load_canasta(canasta_path)
        client = bigquery.Client.from_service_account_json(str(key_path))
        ok = process_package(zip_path, target_date, canasta_rows, client)
        return 0 if ok else 1
    except Exception as exc:
        print(f"ERROR FATAL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())