"""Read a bounded, revision-checked SECOP II snapshot from the Socrata API."""
from datetime import date, datetime
import json
import os
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATASET = "jbjy-vk9h"
BASE = "https://www.datos.gov.co"
FIELDS = (
    "id_contrato", "fecha_de_firma", "nombre_entidad", "departamento",
    "modalidad_de_contratacion", "tipo_de_contrato", "estado_contrato",
    "valor_del_contrato", "valor_pagado",
)
ID_PATTERN = re.compile(r"[a-zA-Z0-9_.-]{1,100}")


def request_json(path: str, params=None):
    url = f"{BASE}{path}" + ("?" + urlencode(params) if params else "")
    headers = {"Accept": "application/json", "User-Agent": "ContractScope SECOP analytics"}
    if token := os.getenv("SOCRATA_APP_TOKEN"):
        headers["X-App-Token"] = token
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=75) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (TimeoutError, URLError):
            if attempt == 3:
                raise
        sleep(2 ** attempt)


def revision() -> int:
    return int(request_json(f"/api/views/{DATASET}")["rowsUpdatedAt"])


def window_filter(start: date, end: date) -> str:
    if not 1 <= (end - start).days <= 366:
        raise ValueError("Choose an exclusive-end window of 1 to 366 days.")
    return (
        f"fecha_de_firma >= '{start.isoformat()}T00:00:00' AND "
        f"fecha_de_firma < '{end.isoformat()}T00:00:00'"
    )


def expected_rows(start: date, end: date) -> int:
    [counts] = request_json(f"/resource/{DATASET}.json", {
        "$select": "count(*) as rows,count(distinct id_contrato) as unique_ids",
        "$where": window_filter(start, end),
    })
    total = int(counts["rows"])
    if total <= 0 or total != int(counts["unique_ids"]):
        raise ValueError("The window is empty or contract IDs are missing or duplicated upstream.")
    return total


def pages(start: date, end: date, total: int, page_size=10000):
    scope = window_filter(start, end)
    cursor, seen = "", 0
    while seen < total:
        where = f"{scope} AND id_contrato > '{cursor}'" if cursor else scope
        page = request_json(f"/resource/{DATASET}.json", {
            "$select": ",".join(FIELDS), "$where": where, "$limit": page_size, "$order": "id_contrato ASC",
        })
        if not page:
            raise ValueError(f"Source ended after {seen} of {total} rows.")
        for row in page:
            contract_id = row.get("id_contrato", "")
            if not ID_PATTERN.fullmatch(contract_id) or contract_id <= cursor:
                raise ValueError("Contract ID is invalid or the pagination cursor did not increase.")
            if not start <= datetime.fromisoformat(row["fecha_de_firma"]).date() < end:
                raise ValueError("SECOP returned a signature date outside the requested scope.")
            cursor = contract_id
        seen += len(page)
        if seen > total:
            raise ValueError("Source returned more rows than the initial count.")
        yield page
