from datetime import date
from decimal import Decimal

import pytest

from contractscope import source
from contractscope.etl import amount, normalize

START = date(2026, 7, 1)
END = date(2026, 7, 4)


def row(contract_id, timestamp="2026-07-02T08:00:00"):
    return {"id_contrato": contract_id, "fecha_de_firma": timestamp}


@pytest.mark.parametrize("value,expected", [
    ("14.005", (Decimal("14.01"), 0)), ("0", (Decimal("0.00"), 0)),
    ("-1", (None, 1)), ("nan", (None, 1)), (None, (None, 0)), ("", (None, 0)),
])
def test_amount_policy(value, expected):
    assert amount(value) == expected


def test_normalize_only_portfolio_fields():
    record, invalid = normalize({
        **row("CO1.PCCNTR.1"), "nombre_entidad": "  ENTIDAD  PÚBLICA  ",
        "nombre_representante_legal": "Test sensitive field",
        "valor_del_contrato": "123.45", "valor_pagado": "-4",
    })
    assert record == ("CO1.PCCNTR.1", "2026-07-02", "ENTIDAD PÚBLICA",
                      "Sin dato", "Sin dato", "Sin dato", "Sin dato", Decimal("123.45"), None)
    assert invalid == 1


def test_keyset_pages_follow_cursor(monkeypatch):
    calls = []
    payloads = iter([[row("a"), row("b")], [row("c")]])

    def fake_request(path, params):
        calls.append(params)
        return next(payloads)

    monkeypatch.setattr(source, "request_json", fake_request)
    assert list(source.pages(START, END, total=3, page_size=2)) == [[row("a"), row("b")], [row("c")]]
    assert calls[1]["$where"].endswith("AND id_contrato > 'b'")
    assert "$offset" not in calls[1]


@pytest.mark.parametrize("payload,message", [
    ([row("a"), row("a")], "cursor"),
    ([row("a", "2026-07-04T12:00:00")], "outside"),
    ([], "ended"),
])
def test_reject_invalid_pages(monkeypatch, payload, message):
    monkeypatch.setattr(source, "request_json", lambda *_: payload)
    with pytest.raises(ValueError, match=message):
        list(source.pages(START, END, 2))


def test_reject_duplicate_ids_upstream(monkeypatch):
    monkeypatch.setattr(source, "request_json", lambda *_: [{"rows": "20", "unique_ids": "19"}])
    with pytest.raises(ValueError, match="duplicated"):
        source.expected_rows(START, END)


def test_reject_unbounded_window():
    with pytest.raises(ValueError, match="366"):
        source.window_filter(START, date(2028, 7, 1))
