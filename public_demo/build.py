"""Build a demo from the aggregate tables embedded in the Power BI project."""
import base64
import json
from pathlib import Path
import re
import shutil
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_site"
MODEL = ROOT / "dashboard/ContractScope.SemanticModel/model.bim"
TABLES = {"Contratación", "Entidades"}

def main():
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    snapshot = {}
    for table in model["model"]["tables"]:
        name = table["name"]
        if name not in TABLES:
            continue
        expression = "\n".join(table["partitions"][0]["source"]["expression"])
        packed, = re.findall(r'Binary\.FromText\("([A-Za-z0-9+/=]+)", BinaryEncoding\.Base64\)', expression)
        columns = [item["name"] for item in table["columns"]]
        rows = json.loads(zlib.decompress(base64.b64decode(packed), wbits=-15))
        snapshot[name] = [dict(zip(columns, row, strict=True)) for row in rows]
    if snapshot.keys() != TABLES:
        raise ValueError("Unexpected dataset schema.")
    audit = json.loads((ROOT / "reports/snapshot.json").read_text(encoding="utf-8"))["snapshot"]
    snapshot["Verificación"] = {key: audit[key] for key in (
        "start_on", "last_signature", "source_revision", "source_rows", "loaded_rows",
        "snapshot_sha256", "invalid_amount_fields", "loaded_at",
    )}
    OUT.mkdir(exist_ok=True)
    for filename in ("index.html", "report.css", "report.js"):
        shutil.copyfile(ROOT / "public_demo" / filename, OUT / filename)
    mark, = (ROOT / "dashboard/ContractScope.Report/StaticResources/RegisteredResources").glob("*.png")
    shutil.copyfile(mark, OUT / "mark.png")
    (OUT / "snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

if __name__ == "__main__":
    main()
