"""Datenqualitaets-Karte (data_quality.py, routers/data_quality.py)."""

from datetime import datetime, timedelta

from app import models
from conftest import create_vehicle, register


def _session(client, vehicle_id, start, **values):
    payload = {"vehicle_id": vehicle_id, "start_time": start, **values}
    response = client.post("/api/sessions", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _report(client):
    response = client.get("/api/data-quality")
    assert response.status_code == 200, response.text
    return {c["check"]: c for c in response.json()["checks"]}, response.json()


def _get(client, session_id):
    return {s["id"]: s for s in client.get("/api/sessions").json()}.get(session_id)


def _reasons(check):
    return sorted(f["reason"] for f in check["findings"])


def test_clean_data_has_no_findings(client):
    register(client)
    v = create_vehicle(client)
    p = client.post("/api/providers", json={"name": "Zuhause"}).json()
    _session(client, v["id"], "2026-11-01T08:00:00", end_time="2026-11-01T10:00:00", soc_start=20,
             soc_end=80, energy_kwh=48, odometer_km=1000, provider_id=p["id"])
    _session(client, v["id"], "2026-11-05T08:00:00", end_time="2026-11-05T10:00:00", soc_start=30,
             soc_end=80, energy_kwh=40, odometer_km=1200, provider_id=p["id"])
    checks, body = _report(client)
    assert all(c["count"] == 0 for c in checks.values()), checks
    assert body["important_count"] == 0 and body["info_count"] == 0


def test_missing_consumption_and_implausible(client):
    register(client)
    v = create_vehicle(client)
    _session(client, v["id"], "2026-11-01T08:00:00", soc_start=20, soc_end=80, energy_kwh=48,
             odometer_km=1500)
    # km-Stand kleiner als davor (Zahlendreher), SoC gesunken
    _session(client, v["id"], "2026-11-05T08:00:00", soc_start=80, soc_end=30, energy_kwh=40,
             odometer_km=1050)
    # kein km-Stand, keine kWh-Angabe, keine SoC -> keine Schaetzung moeglich
    _session(client, v["id"], "2026-11-08T08:00:00")
    # gleicher km-Stand wie davor ist in Ordnung (zweimal laden ohne fahren)
    _session(client, v["id"], "2026-11-10T08:00:00", soc_start=40, soc_end=60, energy_kwh=16,
             odometer_km=1500)
    _session(client, v["id"], "2026-11-12T08:00:00", soc_start=60, soc_end=70, energy_kwh=8,
             odometer_km=1500, price_total=20)

    checks, _ = _report(client)
    assert _reasons(checks["consumption_missing"]) == [
        "no_energy", "no_odometer", "odometer_not_ascending"]
    reasons = _reasons(checks["implausible"])
    assert "soc_reversed" in reasons and "price_high" in reasons
    assert checks["master_data"]["count"] == 5  # alle ohne Anbieter


def test_review_hides_current_findings_until_a_new_one(client):
    register(client)
    v = create_vehicle(client)
    _session(client, v["id"], "2026-11-01T08:00:00", energy_kwh=10, odometer_km=100)
    _session(client, v["id"], "2026-11-02T08:00:00", energy_kwh=10)
    checks, _ = _report(client)
    assert checks["consumption_missing"]["count"] == 1

    assert client.post("/api/data-quality/consumption_missing/review").status_code == 200
    checks, _ = _report(client)
    assert checks["consumption_missing"]["count"] == 0
    assert checks["consumption_missing"]["reviewed_count"] == 1

    _session(client, v["id"], "2026-11-03T08:00:00", energy_kwh=10)
    checks, _ = _report(client)
    assert checks["consumption_missing"]["count"] == 1

    assert client.delete("/api/data-quality/consumption_missing/review").status_code == 200
    checks, _ = _report(client)
    assert checks["consumption_missing"]["count"] == 2
    assert client.post("/api/data-quality/unknown/review").status_code == 404


def test_merge_duplicates_and_undo(client, db_session):
    register(client)
    v = create_vehicle(client)
    manual = _session(client, v["id"], "2026-11-01T18:00:00", end_time="2026-11-01T22:00:00",
                      energy_kwh=30.5, price_total=9.15, notes="Wallbox")
    auto = _session(client, v["id"], "2026-11-01T18:20:00", end_time="2026-11-01T21:50:00",
                    soc_start=21, soc_end=80, odometer_km=4321, energy_kwh=28, notes="HA")
    row = db_session.get(models.ChargingSession, auto["id"])
    row.source = models.SessionSource.AUTOMATIC
    row.needs_review = True
    db_session.commit()

    checks, _ = _report(client)
    [finding] = checks["duplicates"]["findings"]
    assert finding["suggested_keep_id"] == manual["id"]

    r = client.post("/api/data-quality/merge", json={"keep_id": manual["id"], "drop_id": auto["id"]})
    assert r.status_code == 200, r.text
    merge_id = r.json()["merge_id"]

    kept = _get(client, manual["id"])
    assert kept["soc_start"] == 21 and kept["soc_end"] == 80 and kept["odometer_km"] == 4321
    assert kept["energy_kwh"] == 30.5  # bestaetigte Messung bleibt
    assert "HA" in kept["notes"] and "Wallbox" in kept["notes"]
    assert _get(client, auto["id"]) is None
    deletions = client.get("/api/sync/deletions").json()["deletions"]
    assert any(d["entity_id"] == auto["id"] for d in deletions)

    checks, body = _report(client)
    assert checks["duplicates"]["count"] == 0
    assert [m["id"] for m in body["merges"]] == [merge_id]

    r = client.post(f"/api/data-quality/merge/{merge_id}/undo")
    assert r.status_code == 200, r.text
    restored_id = r.json()["restored_id"]
    assert restored_id != auto["id"]
    kept = _get(client, manual["id"])
    assert kept["soc_start"] is None and kept["notes"] == "Wallbox"
    restored = _get(client, restored_id)
    assert restored["odometer_km"] == 4321 and restored["notes"] == "HA"
    assert client.post(f"/api/data-quality/merge/{merge_id}/undo").status_code == 409


def test_separate_charges_are_no_duplicates(client):
    register(client)
    v = create_vehicle(client)
    _session(client, v["id"], "2026-11-01T08:00:00", end_time="2026-11-01T09:00:00")
    _session(client, v["id"], "2026-11-01T14:00:00", end_time="2026-11-01T15:00:00")
    checks, _ = _report(client)
    assert checks["duplicates"]["count"] == 0


def test_stuck_open_session_can_be_discarded(client, db_session):
    register(client)
    v = create_vehicle(client)
    owner = db_session.get(models.Vehicle, v["id"]).user_id
    db_session.add(models.MySkodaConfig(
        user_id=owner, vehicle_id=v["id"], enabled=True, api_key="key", vin="TMBJB0NY0PF000000",
        open_start_time=datetime.utcnow() - timedelta(days=3), open_soc_start=40))
    db_session.add(models.ActiveChargeReport(
        user_id=owner, vehicle_id=v["id"], start_time=datetime(2026, 11, 1, 8),
        updated_at=datetime.utcnow() - timedelta(days=4)))
    db_session.commit()

    checks, _ = _report(client)
    assert _reasons(checks["stuck_open"]) == ["ha_report_stale", "open_too_long"]

    for source in ("myskoda", "ha"):
        r = client.post("/api/data-quality/discard-open", json={"source": source, "vehicle_id": v["id"]})
        assert r.status_code == 200, r.text
    checks, _ = _report(client)
    assert checks["stuck_open"]["count"] == 0
    db_session.expire_all()
    config = db_session.query(models.MySkodaConfig).one()
    assert config.open_start_time is None and config.open_soc_start is None
    r = client.post("/api/data-quality/discard-open", json={"source": "myskoda", "vehicle_id": v["id"]})
    assert r.status_code == 404


def test_recent_open_session_of_enabled_source_is_fine(client, db_session):
    register(client)
    v = create_vehicle(client)
    owner = db_session.get(models.Vehicle, v["id"]).user_id
    db_session.add(models.MySkodaConfig(
        user_id=owner, vehicle_id=v["id"], enabled=True, api_key="key", vin="TMBJB0NY0PF000000",
        open_start_time=datetime.utcnow() - timedelta(hours=5)))
    db_session.commit()
    checks, _ = _report(client)
    assert checks["stuck_open"]["count"] == 0


def test_missing_capacity_and_separation_per_user(client):
    register(client)
    v = create_vehicle(client, capacity=None)
    s = _session(client, v["id"], "2026-11-01T08:00:00", energy_kwh=10)
    checks, _ = _report(client)
    assert "no_capacity" in _reasons(checks["master_data"])

    register(client, username="other")
    checks, _ = _report(client)
    assert all(c["count"] == 0 for c in checks.values())
    r = client.post("/api/data-quality/merge", json={"keep_id": s["id"], "drop_id": s["id"]})
    assert r.status_code in (404, 422)


def test_page_renders(client):
    register(client)
    r = client.get("/data-quality")
    assert r.status_code == 200
    assert "api/data-quality" in r.text
