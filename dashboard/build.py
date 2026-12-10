"""Build a Power BI project and portfolio metrics from the active warehouse."""
from base64 import b64encode
from contextlib import closing
import json
import os
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
import zlib

from contractscope.api import TOTALS
from contractscope.database import connect
from scripts.run_pipeline import settings

ROOT = Path(__file__).resolve().parent
NAME = "ContractScope"
REPORT_NAME = f"{NAME}.Report"
MODEL_NAME = f"{NAME}.SemanticModel"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
CURRENCY = '#,0;(#,0)'
WHOLE = "#,0"
FACT_COLUMNS = {
    "Mes": "string", "Departamento": "string", "Modalidad": "string", "Contratos": "int64",
    "Contratos con cuantía": "int64", "Contratos con pago informado": "int64",
    "Valor del contrato COP": "decimal", "Valor pagado informado COP": "decimal",
}
ENTITY_COLUMNS = {"Entidad": "string", "Contratos": "int64", "Valor del contrato COP": "decimal"}
MEASURES = {
    "Contratación": {
        "Contratos firmados": ("Contratos", WHOLE),
        "Valor contratado (COP)": ("Valor del contrato COP", CURRENCY),
        "Valor pagado informado (COP)": ("Valor pagado informado COP", CURRENCY),
        "Contratos con cuantía registrada": ("Contratos con cuantía", WHOLE),
    },
    "Entidades": {"Valor por entidad (COP)": ("Valor del contrato COP", CURRENCY)},
}


def write_output(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def save_json(path: Path, document: dict):
    write_output(path, json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def envelope(schema: str, data: dict) -> dict:
    return {"$schema": f"{SCHEMA}/{schema}/schema.json", **data}


def item_metadata(folder: Path, kind: str):
    save_json(folder / ".platform", envelope("gitIntegration/platformProperties/2.0.0", {
        "metadata": {"type": kind, "displayName": NAME},
        "config": {"version": "2.0", "logicalId": str(uuid5(NAMESPACE_URL, f"contractscope/{kind}"))},
    }))


def model_table(name: str, columns: dict, rows: list) -> dict:
    # Power Query expects the Deflate stream without a zlib wrapper.
    compressor = zlib.compressobj(level=9, wbits=-15)
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    packed = b64encode(compressor.compress(encoded) + compressor.flush()).decode("ascii")
    names = ", ".join(json.dumps(column, ensure_ascii=False) for column in columns)
    m_types = {"string": "type text", "int64": "Int64.Type", "decimal": "Currency.Type", "double": "type number"}
    transforms = ", ".join(
        f'{{"{column}", {m_types[kind]}}}' for column, kind in columns.items()
    )
    table = {
        "name": name,
        "columns": [
            {"name": column, "dataType": kind, "sourceColumn": column, "summarizeBy": "none"}
            for column, kind in columns.items()
        ],
        "partitions": [{
            "name": name, "mode": "import",
            "source": {"type": "m", "expression": [
                "let",
                f'    Snapshot = Json.Document(Binary.Decompress(Binary.FromText("{packed}", BinaryEncoding.Base64), Compression.Deflate)),',
                f"    Source = Table.FromRows(Snapshot, {{{names}}}),",
                f'    Typed = Table.TransformColumnTypes(Source, {{{transforms}}}, "en-GB")',
                "in",
                "    Typed",
            ]},
        }],
    }
    for column in table["columns"]:
        if column["name"].endswith(" GBP"):
            column["formatString"] = CURRENCY
    measures = MEASURES.get(name, {})
    if measures:
        table["measures"] = [
            {"name": label, "expression": f"SUM('{name}'[{column}])", "formatString": formatting}
            for label, (column, formatting) in measures.items()
        ]
    return table


def source_ref(entity, property_name, kind):
    return {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": property_name}}


def expression(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def add_visual(page_path, label, kind, bounds, roles=None, *, sort=None, heading=None):
    short_id = uuid5(NAMESPACE_URL, f"{page_path.name}/{label}").hex[:20]
    x, y, width, height = bounds
    visual = {"visualType": kind}
    document = {
        "name": short_id,
        "position": {"x": x, "y": y, "z": y * 10 + x, "width": width, "height": height, "tabOrder": y * 10 + x},
        "visual": visual,
    }
    if roles:
        visual["query"] = {"queryState": {
            role: {"projections": [
                {"field": source_ref(*field), "queryRef": f"{field[0]}.{field[1]}", "nativeQueryRef": field[1],
                 "active": True}
                for field in fields
            ]} for role, fields in roles.items()
        }}
    if sort:
        field, direction = sort
        visual["query"]["sortDefinition"] = {"sort": [{"field": source_ref(*field), "direction": direction}]}
    if heading:
        title, description = heading
        visual["objects"] = {"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": title, "textStyle": {"fontSize": "26pt", "fontWeight": "bold", "color": "#154B56"}}]},
            {"textRuns": [{"value": description, "textStyle": {"fontSize": "11pt", "color": "#365664"}}]},
        ]}}]}
    elif kind != "card":
        escaped_label = label.replace("'", "''")
        visual["visualContainerObjects"] = {"title": [{"properties": {
            "show": expression("true"), "text": expression(f"'{escaped_label}'"),
        }}]}
    save_json(page_path / "visuals" / short_id / "visual.json",
              envelope("item/report/definition/visualContainer/2.0.0", document))


def build_report(snapshot):
    folder = ROOT / REPORT_NAME
    definition = folder / "definition"
    item_metadata(folder, "Report")
    save_json(ROOT / f"{NAME}.pbip", envelope("pbip/pbipProperties/1.0.0", {
        "version": "1.0", "artifacts": [{"report": {"path": REPORT_NAME}}],
        "settings": {"enableAutoRecovery": True},
    }))
    save_json(folder / "definition.pbir", envelope("item/report/definitionProperties/2.0.0", {
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{MODEL_NAME}"}},
    }))
    save_json(definition / "version.json", envelope("item/report/definition/versionMetadata/1.0.0", {"version": "2.0.0"}))
    save_json(definition / "report.json", envelope("item/report/definition/report/3.1.0", {
        "themeCollection": {"baseTheme": {
            "name": "CY25SU12", "type": "SharedResources",
            "reportVersionAtImport": {"visual": "2.5.0", "report": "3.1.0", "page": "2.3.0"},
        }},
        "settings": {"defaultFilterActionIsDataFilter": True},
    }))


    labels = ["Resumen", "Departamentos y modalidades", "Entidades"]
    ids = [uuid5(NAMESPACE_URL, f"contractscope/{label}").hex[:20] for label in labels]
    root = definition / "pages"
    save_json(root / "pages.json", envelope("item/report/definition/pagesMetadata/1.0.0", {
        "pageOrder": ids, "activePageName": ids[0],
    }))
    for page_id, label in zip(ids, labels, strict=True):
        save_json(root / page_id / "page.json", envelope("item/report/definition/page/2.0.0", {
            "name": page_id, "displayName": label, "displayOption": "FitToPage", "height": 720, "width": 1280,
        }))

    summary, regions, entities = [root / page_id for page_id in ids]
    period = f"{snapshot['start_on']} a {snapshot['last_signature']}"
    add_visual(summary, "Encabezado", "textbox", (24, 16, 1224, 88), heading=(
        "ContractScope | Contratación pública",
        f"SECOP II · Firmas registradas del {period} · Montos informados en COP.",
    ))
    for index, label in enumerate(MEASURES["Contratación"]):
        add_visual(summary, label, "card", (24 + 313 * index, 112, 286, 122),
                   {"Values": [("Contratación", label, "Measure")]})
    count = ("Contratación", "Contratos firmados", "Measure")
    amount = ("Contratación", "Valor contratado (COP)", "Measure")
    month = ("Contratación", "Mes", "Column")
    department = ("Contratación", "Departamento", "Column")
    modality = ("Contratación", "Modalidad", "Column")
    add_visual(summary, "Valor contratado por mes", "columnChart", (24, 250, 612, 418),
               {"Category": [month], "Y": [amount]}, sort=(month, "Ascending"))
    add_visual(summary, "Contratos firmados por mes", "lineChart", (652, 250, 598, 418),
               {"Category": [month], "Y": [count]}, sort=(month, "Ascending"))

    add_visual(regions, "Encabezado", "textbox", (24, 16, 1224, 88), heading=(
        "Departamentos y modalidades",
        "El departamento corresponde al registro de la entidad. Selecciona una barra para explorar el corte.",
    ))
    add_visual(regions, "Valor contratado por departamento", "barChart", (24, 112, 612, 560),
               {"Category": [department], "Y": [amount]}, sort=(amount, "Descending"))
    add_visual(regions, "Contratos por modalidad", "barChart", (650, 112, 600, 560),
               {"Category": [modality], "Y": [count]}, sort=(count, "Descending"))

    add_visual(entities, "Encabezado", "textbox", (24, 16, 1224, 88), heading=(
        "Entidades contratantes",
        "Clasificación por valor de contrato reportado. Los importes describen el registro y su corte.",
    ))
    entity = ("Entidades", "Entidad", "Column")
    entity_amount = ("Entidades", "Valor por entidad (COP)", "Measure")
    add_visual(entities, "Entidades por valor contratado", "barChart", (24, 112, 650, 560),
               {"Category": [entity], "Y": [entity_amount]}, sort=(entity_amount, "Descending"))
    add_visual(entities, "Importes y volumen", "tableEx", (690, 112, 560, 560),
               {"Values": [("Entidades", name, "Column") for name in ("Contratos", "Valor del contrato COP", "Entidad")]},
               sort=(("Entidades", "Valor del contrato COP", "Column"), "Descending"))


def aggregates():
    with closing(connect(read_only=True)) as connection, connection.cursor() as cursor:
        connection.set_session(isolation_level="REPEATABLE READ")
        cursor.execute("SELECT *,(SELECT max(signed_on) FROM warehouse.contract) AS last_signature FROM warehouse.snapshot")
        snapshot = dict(cursor.fetchone())
        cursor.execute(f"SELECT {TOTALS} FROM warehouse.contract")
        totals = dict(cursor.fetchone())
        cursor.execute(f"""
            SELECT to_char(signed_on, 'YYYY-MM') AS month, department, modality, {TOTALS}
            FROM warehouse.contract GROUP BY 1,2,3 ORDER BY 1,2,3
        """)
        facts = [list(row.values()) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT entity, count(*) AS contracts, sum(contracted_cop) AS contracted_cop
            FROM warehouse.contract GROUP BY entity ORDER BY contracted_cop DESC NULLS LAST, entity LIMIT 25
        """)
        top_entities = [dict(row) for row in cursor.fetchall()]
        cursor.execute(f"""
            SELECT to_char(signed_on,'YYYY-MM') AS month, {TOTALS}
            FROM warehouse.contract GROUP BY 1 ORDER BY 1
        """)
        months = [dict(row) for row in cursor.fetchall()]
        cursor.execute(f"""
            SELECT department, {TOTALS}
            FROM warehouse.contract GROUP BY 1 ORDER BY contracted_cop DESC NULLS LAST, department LIMIT 10
        """)
        departments = [dict(row) for row in cursor.fetchall()]
        cursor.execute(f"""
            SELECT modality, {TOTALS}
            FROM warehouse.contract GROUP BY 1 ORDER BY contracts DESC, modality
        """)
        modalities = [dict(row) for row in cursor.fetchall()]
    return snapshot, totals, facts, top_entities, months, departments, modalities


def main():
    config = settings()
    for key in ("CS_DB_PORT", "POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD"):
        if key in config:
            os.environ.setdefault(key, config[key])
    snapshot, totals, facts, entities, months, departments, modalities = aggregates()
    assert sum(row[3] for row in facts) == snapshot["loaded_rows"] == totals["contracts"]
    model = ROOT / MODEL_NAME
    item_metadata(model, "SemanticModel")
    save_json(model / "definition.pbism", envelope("item/semanticModel/definitionProperties/1.0.0", {
        "version": "1.0", "settings": {},
    }))
    save_json(model / "model.bim", {
        "name": NAME, "compatibilityLevel": 1601,
        "model": {
            "culture": "es-CO", "sourceQueryCulture": "en-GB", "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "tables": [
                model_table("Contratación", FACT_COLUMNS, facts),
                model_table("Entidades", ENTITY_COLUMNS, [list(entry.values()) for entry in entities]),
            ],
        },
    })
    build_report(snapshot)
    report = {
        "source": "https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h",
        "source_attribution": "Agencia Nacional de Contratación Pública - Colombia Compra Eficiente",
        "data_license": "CC BY-SA 4.0",
        "snapshot": snapshot, "totals": totals, "monthly": months,
        "departments_by_value": departments, "modalities_by_count": modalities, "entities_by_value": entities,
    }
    write_output(ROOT.parent / "reports" / "snapshot.json",
                 json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n")
    print(f"Created {NAME}.pbip with {snapshot['loaded_rows']:,} contracts.")


if __name__ == "__main__":
    main()
