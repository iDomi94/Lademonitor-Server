"""Ladekurve je Ladevorgang (charge_curve.py, v0.60.0).

Zwei Wege: der HA-Push schickt die Kurve am Ladeende mit, die Poller sammeln
je Abruf einen Punkt. Dazu die mittlere Leistung je 5 % Akkustand.
"""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

from app import charge_curve, charge_detection, models
from app.myskoda_poller import SOURCE as MYSKODA_SOURCE
from conftest import create_vehicle, register

T0 = datetime(2026, 12, 1, 9, 0)


def _ha_curve(start_soc=20, minutes=30, step=1, peak=120.0):
    """DC-Ladung: Leistung faellt ab 50 % linear."""
    points = []
    for i in range(0, minutes + 1, step):
        soc = start_soc + i * 2
        kw = peak if soc < 50 else max(30.0, peak - (soc - 50) * 3)
        points.append({"t": f"2026-12-01T10:{i:02d}:00+01:00", "power_kw": kw, "soc": soc})
    return points


def _push(client, curve, ext="ha-1", **extra):
    body = {
        "vehicle_external_id": "enyaq", "external_session_id": ext,
        "start_time": "2026-12-01T10:00:00+01:00", "end_time": "2026-12-01T10:30:00+01:00",
        "charging_type": "dc", "soc_start": 20, "soc_end": 80, "curve": curve,
    }
    body.update(extra)
    r = client.post("/api/sessions/auto", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_push_with_curve_is_stored_and_served(client):
    register(client)
    create_vehicle(client)
    session = _push(client, _ha_curve())
    assert session["curve_point_count"] == 31

    r = client.get(f"/api/sessions/{session['id']}/curve")
    assert r.status_code == 200, r.text
    curve = r.json()
    assert curve["source"] == "home_assistant"
    assert curve["point_count"] == 31
    assert curve["max_power_kw"] == 120.0
    first, last = curve["points"][0], curve["points"][-1]
    assert first["minutes"] == 0 and last["minutes"] == 30
    assert first["soc"] == 20 and last["soc"] == 80


def test_broken_points_never_break_the_push(client):
    register(client)
    create_vehicle(client)
    session = _push(client, [
        {"t": "kaputt", "power_kw": 11},
        {"t": "2026-12-01T10:00:00+01:00", "power_kw": "unknown", "soc": "unavailable"},
        {"t": "2026-12-01T10:05:00+01:00", "power_kw": 11000, "soc": 30},  # Watt
        "nichts",
        {"t": "2026-12-01T10:10:00+01:00", "power_kw": "11.2", "soc": 33},
    ])
    # Zwei brauchbare Punkte: 10:05 (nur SoC, die Watt fallen weg) und 10:10.
    assert session["curve_point_count"] == 2


def test_without_curve_nothing_is_stored(client):
    register(client)
    create_vehicle(client)
    session = _push(client, None)
    assert session["curve_point_count"] is None
    assert client.get(f"/api/sessions/{session['id']}/curve").status_code == 404


def test_repeated_push_adds_a_curve_that_was_missing(client):
    register(client)
    create_vehicle(client)
    first = _push(client, None)
    again = _push(client, _ha_curve())
    assert again["id"] == first["id"]
    assert again["curve_point_count"] == 31


def test_curve_of_other_user_is_hidden(client):
    register(client)
    create_vehicle(client)
    session = _push(client, _ha_curve())
    client.cookies.clear()
    register(client, username="fremd", password="geheim1234")
    assert client.get(f"/api/sessions/{session['id']}/curve").status_code == 404


def test_downsampling_keeps_ends_and_limit():
    points = [[1_700_000_000 + i * 5, 11.0, 20 + i / 100] for i in range(5000)]
    out = charge_curve.normalize(points)
    assert len(out) <= charge_curve.MAX_POINTS
    assert out[0][0] == points[0][0] and out[-1][0] == points[-1][0]


def test_denser_curve_wins_on_the_same_session(client, db_session):
    register(client)
    create_vehicle(client)
    session_id = _push(client, _ha_curve(step=10))["id"]  # 4 Punkte
    session = db_session.get(models.ChargingSession, session_id)
    sparse = [[1_764_579_600, 50.0, 20.0], [1_764_579_700, 60.0, 22.0]]
    assert charge_curve.attach(db_session, session, sparse, "myskoda") is False
    dense = [[1_764_579_600 + i * 60, 50.0, 20.0 + i] for i in range(10)]
    assert charge_curve.attach(db_session, session, dense, "myskoda") is True
    db_session.commit()
    assert charge_curve.curve_for(db_session, session_id).source == "myskoda"


def test_curve_goes_with_its_session(client, db_session):
    register(client)
    create_vehicle(client)
    session_id = _push(client, _ha_curve())["id"]
    assert client.delete(f"/api/sessions/{session_id}").status_code in (200, 204)
    db_session.expire_all()
    assert db_session.query(models.ChargingCurve).count() == 0


# --------------------------------------------------------------------------
# Poller
# --------------------------------------------------------------------------

def _report(minutes, *, plugged, soc, power=0.0):
    when = T0 + timedelta(minutes=minutes)
    return SimpleNamespace(
        charging_state="CHARGING" if plugged else "CONNECT_CABLE",
        is_plugged_in=plugged,
        soc_percent=soc,
        charge_power_kw=power,
        charge_type="AC" if plugged else None,
        odometer_km=20000,
        outside_temp_c=None,
        coordinates=None,
        is_in_saved_location=None,
        captured_at=when,
        fetched_at=when,
        charged_energy_kwh=None,
    )


def test_poller_collects_one_point_per_poll(client, db_session):
    register(client)
    vehicle = create_vehicle(client)
    owner_id = db_session.get(models.Vehicle, vehicle["id"]).user_id
    cfg = models.MySkodaConfig(user_id=owner_id, vehicle_id=vehicle["id"], log_raw_payload=False)
    db_session.add(cfg)
    db_session.commit()

    reports = [_report(0, plugged=False, soc=40)]
    reports += [_report(5 + i * 5, plugged=True, soc=42 + i * 2, power=11.0) for i in range(6)]
    # Derselbe Cloud-Stand zweimal: kein doppelter Punkt.
    reports.append(_report(30, plugged=True, soc=52, power=11.0))
    reports.append(_report(40, plugged=False, soc=53))
    for r in reports:
        assert charge_detection.apply_snapshot(db_session, cfg, r, MYSKODA_SOURCE)
        points = json.loads(cfg.open_curve) if cfg.open_curve else []
    db_session.commit()

    [session] = db_session.query(models.ChargingSession).all()
    curve = charge_curve.curve_for(db_session, session.id)
    assert curve is not None and curve.source == "myskoda"
    # 6 Abrufe mit Kabel + der beim Ausstecken.
    assert curve.point_count == 7
    assert cfg.open_curve is None
    assert points == []


def test_soc_profile_averages_per_step_and_type(client):
    register(client)
    create_vehicle(client)
    _push(client, _ha_curve(), ext="a")
    _push(
        client, _ha_curve(peak=100.0), ext="b",
        start_time="2026-12-03T10:00:00+01:00", end_time="2026-12-03T10:30:00+01:00",
    )
    r = client.get("/api/stats/charging-curve")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["dc"]["sessions"] == 2
    assert data["ac"]["sessions"] == 0 and data["ac"]["steps"] == []
    by_step = {row["soc_from"]: row for row in data["dc"]["steps"]}
    # 20-25 %: 120 und 100 kW -> 110.
    assert by_step[20]["avg_power_kw"] == 110.0
    assert by_step[20]["sessions"] == 2
    assert by_step[70]["avg_power_kw"] < by_step[20]["avg_power_kw"]


def test_soc_profile_returns_cloud_points_per_charge_and_percent(client):
    register(client)
    create_vehicle(client)
    _push(client, _ha_curve(), ext="a")
    data = client.get("/api/stats/charging-curve").json()
    points = data["dc"]["points"]
    assert points, data
    # Je Ladung hoechstens ein Punkt je ganzem Prozent, Leistung > 0.
    socs = [p[0] for p in points]
    assert len(socs) == len(set(socs))
    assert all(0 <= p[0] <= 100 and p[1] > 0 for p in points)
    assert data["ac"]["points"] == []
