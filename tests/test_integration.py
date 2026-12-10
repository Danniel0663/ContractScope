from datetime import date
from decimal import Decimal
import json
import os
from urllib.parse import urlencode
from urllib.request import urlopen

import pytest

pytestmark = pytest.mark.skipif(os.getenv("CS_INTEGRATION") != "1", reason="Requires the running Compose stack")


def get(path, **query):
    base = f"http://127.0.0.1:{os.getenv('CS_API_PORT', '8001')}"
    with urlopen(base + path + ("?" + urlencode(query) if query else ""), timeout=15) as response:
        return json.load(response)


def test_published_snapshot_and_warehouse_counts_reconcile():
    assert get("/ready")["status"] == "ready"
    snapshot = get("/v1/snapshot")
    summary = get("/v1/summary")
    assert snapshot["source_rows"] == snapshot["loaded_rows"] == summary["contracts"] > 0
    assert len(snapshot["snapshot_sha256"]) == 64
    assert summary["contracts_with_amount"] <= summary["contracts"]
    assert summary["contracts_with_reported_payment"] <= summary["contracts"]


def test_monthly_amount_and_volume_sum_to_summary():
    monthly = get("/v1/monthly")
    summary = get("/v1/summary")
    assert sum(row["contracts"] for row in monthly) == summary["contracts"]
    for field in ("contracted_cop", "reported_paid_cop"):
        assert sum(Decimal(row[field] or "0") for row in monthly) == Decimal(summary[field])


def test_department_filter_matches_breakdown():
    first = get("/v1/breakdown/department", limit=1)[0]
    filtered = get("/v1/summary", department=first["label"])
    assert filtered["contracts"] == first["contracts"]
    assert filtered["contracted_cop"] == first["contracted_cop"]


def test_window_excludes_end_date_and_uses_null_for_no_observations():
    snapshot = get("/v1/snapshot")
    end = snapshot["start_on"]
    previous_day = date.fromordinal(date.fromisoformat(end).toordinal() - 1)
    result = get("/v1/summary", start=previous_day.isoformat(), end=end)
    assert result["contracts"] == 0
    assert result["contracted_cop"] is None
