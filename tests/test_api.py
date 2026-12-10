from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from contractscope import api

client = TestClient(api.app)
TOTAL = {"contracts": 2, "contracts_with_amount": 1, "contracts_with_reported_payment": 1,
         "contracted_cop": Decimal("70.25"), "reported_paid_cop": Decimal("30.15")}


def test_liveness():
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("path", [
    "/v1/summary?start=2026-07-03&end=2026-07-01",
    "/v1/summary?department=%20",
    "/v1/breakdown/missing",
    "/v1/breakdown/entity?limit=100",
    "/v1/contracts/contract%20id",
])
def test_reject_invalid_requests(path):
    assert client.get(path).status_code == 422


def test_exact_decimal_response(monkeypatch):
    monkeypatch.setattr(api, "query", lambda *args, **kwargs: TOTAL)
    response = client.get("/v1/summary")
    assert response.status_code == 200
    assert response.json()["contracted_cop"] == "70.25"


def test_missing_contract(monkeypatch):
    monkeypatch.setattr(api, "query", lambda *args, **kwargs: None)
    assert client.get("/v1/contracts/CO1.PCCNTR.1").status_code == 404
