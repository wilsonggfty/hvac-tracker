"""Automated tests. Run with:  pytest"""

from datetime import date, timedelta

import pytest

from app import app, init_db
from calc import add_days, delta_t, due_status, extra_gas


# ---------------------------------------------------------------- business rules

def test_extra_gas_above_precharge():
    assert extra_gas(12, 5, 15) == 105.0          # 7 m extra × 15 g/m


def test_extra_gas_within_precharge_is_zero():
    assert extra_gas(4, 5, 15) == 0.0


def test_extra_gas_missing_values():
    assert extra_gas(None, 5, 15) is None
    assert extra_gas(12, None, 15) is None


def test_delta_t():
    assert delta_t(26, 12.5) == 13.5
    assert delta_t(None, 12) is None


def test_add_days():
    assert add_days("2026-01-01", 180) == "2026-06-30"


def test_due_status():
    today = date(2026, 12, 8)
    assert due_status("2026-12-01", today) == ("overdue", -7)
    assert due_status("2026-12-10", today) == ("this_week", 2)
    assert due_status("2027-01-08", today) == ("later", 31)


# ---------------------------------------------------------------- web app

@pytest.fixture
def client(tmp_path):
    app.config.update(TESTING=True, DATABASE=str(tmp_path / "test.db"))
    init_db()
    with app.test_client() as client:
        yield client


def create_site_and_unit(client):
    client.post("/sites/new", data={"name": "Edifício Teste", "customer": "Sr. Silva"})
    client.post("/sites/1/units/new", data={
        "brand": "Daitsu", "model": "Artic DS-12KZ", "unit_type": "Split mural",
        "btu": "12000", "refrigerant": "R32", "precharge_m": "5", "extra_gas_g_per_m": "15",
    })


def test_pages_load(client):
    create_site_and_unit(client)
    for url in ["/", "/sites/new", "/sites/1", "/units/1", "/due",
                "/units/1/commissioning/new"]:
        assert client.get(url).status_code == 200, url


def test_missing_items_return_404(client):
    assert client.get("/sites/99").status_code == 404
    assert client.get("/units/99").status_code == 404
    assert client.get("/commissioning/99/report").status_code == 404


def test_site_requires_name(client):
    response = client.post("/sites/new", data={"name": ""})
    assert response.status_code == 400


def test_full_job_flow(client):
    create_site_and_unit(client)

    # installation with 12 m of pipe; "2,5" with a comma must work too
    client.post("/units/1/installation", data={
        "pipe_length_m": "12", "height_diff_m": "2,5", "power_cable": "3G2,5 mm²",
    })
    page = client.get("/units/1").get_data(as_text=True)
    assert "3G2,5 mm²" in page and "2.5 m" in page

    # saving again updates the same installation instead of failing
    client.post("/units/1/installation", data={"pipe_length_m": "14"})
    assert "14 m" in client.get("/units/1").get_data(as_text=True)

    # ducts and outlets
    client.post("/units/1/ducts", data={"duct_type": "Flexível", "size": "Ø200", "length_m": "6"})
    client.post("/units/1/outlets", data={"name": "Quarto 1", "kind": "Insuflação", "airflow_m3h": "250"})
    client.post("/units/1/outlets", data={"name": "Quarto 2", "kind": "Insuflação", "airflow_m3h": "200"})

    # commissioning: extra gas left empty, so it is calculated (14 - 5) × 15 = 135 g
    response = client.post("/units/1/commissioning/new", data={
        "date": "2026-12-08", "pipe_length_m": "14", "vacuum_microns": "400",
        "air_in_c": "26", "air_out_c": "12", "nitrogen_ok": "1",
    })
    assert response.status_code == 302
    report = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "135 g" in report           # calculated extra gas
    assert "14 °C" in report           # ΔT
    assert "450 m³/h" in report        # total supply airflow
    assert "Sem fugas" in report


def test_maintenance_sets_next_due(client):
    create_site_and_unit(client)
    client.post("/units/1/services", data={
        "service_type": "Manutenção", "service_date": "2026-01-01", "work_done": "Limpeza",
    })
    assert "2026-06-30" in client.get("/units/1").get_data(as_text=True)


def test_repair_has_no_automatic_next_due(client):
    create_site_and_unit(client)
    client.post("/units/1/services", data={
        "service_type": "Reparação", "service_date": "2026-01-01", "error_code": "E1",
    })
    page = client.get("/due").get_data(as_text=True)
    assert "Em atraso (0)" in page


def test_due_page_groups(client):
    create_site_and_unit(client)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    client.post("/units/1/services", data={
        "service_type": "Manutenção", "service_date": "2026-01-01", "next_due": yesterday,
    })
    page = client.get("/due").get_data(as_text=True)
    assert "Em atraso (1)" in page
    assert "Sem arranque (1)" in page


def test_first_maintenance_due_after_commissioning(client):
    create_site_and_unit(client)
    long_ago = (date.today() - timedelta(days=200)).isoformat()
    client.post("/units/1/commissioning/new", data={"date": long_ago})
    assert "Em atraso (1)" in client.get("/due").get_data(as_text=True)


def test_delete_only_allowed_tables(client):
    create_site_and_unit(client)
    client.post("/units/1/ducts", data={"size": "999x111"})
    assert client.post("/ducts/1/delete").status_code == 302
    assert "999x111" not in client.get("/units/1").get_data(as_text=True)
    assert client.post("/units/1/delete").status_code == 404


# ---------------------------------------------------------------- branding

def test_default_name_and_no_logo(client, monkeypatch):
    monkeypatch.setitem(app.config, "APP_NAME", "AVAC Tracker")
    monkeypatch.setitem(app.config, "COMPANY_LOGO", None)
    assert "AVAC Tracker" in client.get("/").get_data(as_text=True)
    assert client.get("/logo").status_code == 404


def test_custom_name(client, monkeypatch):
    monkeypatch.setitem(app.config, "APP_NAME", "Empresa Teste AVAC")
    assert "Empresa Teste AVAC" in client.get("/").get_data(as_text=True)
