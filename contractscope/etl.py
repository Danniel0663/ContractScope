"""Transform and atomically replace the active SECOP II snapshot."""
from contextlib import closing
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import file_digest
import os
from pathlib import Path
from tempfile import TemporaryFile

from .database import connect
from .source import expected_rows, pages, revision

SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "01_warehouse.sql"
COLUMNS = (
    "contract_id,signed_on,entity,department,modality,contract_type,status,"
    "contracted_cop,reported_paid_cop"
)
UNKNOWN = "Sin dato"


def text_value(value, fallback=UNKNOWN):
    cleaned = " ".join(str(value or "").replace("\x00", "").split())
    return cleaned or fallback


def amount(value):
    if value is None or value == "":
        return None, 0
    try:
        number = Decimal(value)
        if not number.is_finite() or not 0 <= number < Decimal("1e24"):
            return None, 1
        return number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), 0
    except (InvalidOperation, TypeError, ValueError):
        return None, 1


def normalize(row):
    contracted, invalid_contracted = amount(row.get("valor_del_contrato"))
    paid, invalid_paid = amount(row.get("valor_pagado"))
    return (
        row["id_contrato"], datetime.fromisoformat(row["fecha_de_firma"]).date().isoformat(),
        text_value(row.get("nombre_entidad")), text_value(row.get("departamento")),
        text_value(row.get("modalidad_de_contratacion")), text_value(row.get("tipo_de_contrato")),
        text_value(row.get("estado_contrato")), contracted, paid,
    ), invalid_contracted + invalid_paid


def ingest(start: date, end: date):
    source_revision = revision()
    total = expected_rows(start, end)
    invalid = loaded = 0
    with TemporaryFile(mode="w+", encoding="utf-8", newline="") as spool:
        writer = csv.writer(spool, lineterminator="\n")
        for page in pages(start, end, total):
            for row in page:
                record, invalid_count = normalize(row)
                writer.writerow(record)
                invalid += invalid_count
            loaded += len(page)
            print(f"Extracted {loaded:,}/{total:,} contracts.", flush=True)
        if revision() != source_revision:
            raise ValueError("SECOP source revision changed during extraction; retry the snapshot.")
        spool.flush()
        spool.seek(0)
        checksum = file_digest(spool.buffer, "sha256").hexdigest()
        spool.seek(0)
        records = (start, end, source_revision, total, loaded, checksum, invalid)
        with closing(connect()) as conn, conn, conn.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(132748023)")
            cursor.execute(SQL_PATH.read_text(encoding="utf-8"))
            cursor.execute("SELECT source_revision FROM warehouse.snapshot")
            previous = cursor.fetchone()
            if previous and previous["source_revision"] > source_revision:
                raise ValueError("An older source revision cannot replace the active snapshot.")
            cursor.execute("CREATE TEMP TABLE incoming (LIKE warehouse.contract INCLUDING ALL) ON COMMIT DROP")
            cursor.copy_expert(f"COPY incoming ({COLUMNS}) FROM STDIN WITH (FORMAT CSV)", spool)
            cursor.execute("SELECT count(*) AS count FROM incoming")
            if cursor.fetchone()["count"] != total:
                raise ValueError("Extracted and staged row counts differ.")
            cursor.execute("DELETE FROM warehouse.contract")
            cursor.execute(f"INSERT INTO warehouse.contract ({COLUMNS}) SELECT {COLUMNS} FROM incoming")
            cursor.execute("DELETE FROM warehouse.snapshot")
            cursor.execute("""
                INSERT INTO warehouse.snapshot
                (singleton,start_on,end_before,source_revision,source_rows,loaded_rows,snapshot_sha256,invalid_amount_fields)
                VALUES (true,%s,%s,%s,%s,%s,%s,%s)
            """, records)
    return {"loaded_rows": loaded, "snapshot_sha256": checksum}


def verify_snapshot(checksum=None):
    with closing(connect(read_only=True)) as conn, conn.cursor() as cursor:
        cursor.execute("""
            SELECT snapshot.*,
                (SELECT count(*) FROM warehouse.contract) AS verified_rows,
                (SELECT min(signed_on) FROM warehouse.contract) AS first_signature,
                (SELECT max(signed_on) FROM warehouse.contract) AS last_signature
            FROM warehouse.snapshot AS snapshot
        """)
        result = cursor.fetchone()
    if (not result or result["loaded_rows"] != result["verified_rows"]
        or not result["start_on"] <= result["first_signature"] <= result["last_signature"] < result["end_before"]
        or (checksum and checksum != result["snapshot_sha256"])):
        raise ValueError("Warehouse reconciliation failed.")
    return dict(result)


if __name__ == "__main__":
    print(ingest(date.fromisoformat(os.environ["CS_START"]), date.fromisoformat(os.environ["CS_END"])))
