"""MyŠkoda-Abrufintervall ab 1 Minute und "Maximale Abrufe" (v0.60.0).

Die API meldet inzwischen `RateLimit-Limit: 50` statt der dokumentierten 20.
"""

from app import models
from app.myskoda_poller import max_rate_interval
from conftest import create_vehicle, register


def _config(db, vehicle_id, **kw):
    owner = db.get(models.Vehicle, vehicle_id).user_id
    cfg = models.MySkodaConfig(user_id=owner, vehicle_id=vehicle_id, **kw)
    db.add(cfg)
    db.commit()
    return cfg


def test_fractional_interval_from_one_minute(client):
    register(client)
    vehicle = create_vehicle(client)
    url = f"/api/myskoda/configs/{vehicle['id']}"
    r = client.put(url, json={"poll_interval_idle_minutes": 1.25, "poll_interval_active_minutes": 1})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["poll_interval_idle_minutes"] == 1.25
    assert body["poll_interval_active_minutes"] == 1
    # Kein Kontingent bekannt: 50 angenommen, 48 je Stunde -> 1,25 min.
    assert body["max_rate_interval_minutes"] == 1.25
    assert body["quota_limit_assumed"] == 50
    too_fast = client.put(url, json={"poll_interval_active_minutes": 0.5})
    assert too_fast.status_code == 422


def test_max_rate_follows_reported_limit_and_shared_key(client, db_session):
    register(client)
    a = create_vehicle(client)
    b = create_vehicle(client, external_id="elroq", name="Elroq")
    cfg_a = _config(db_session, a["id"], api_key="k", vin="A" * 17, enabled=True, rate_limit_limit=20)
    assert max_rate_interval(db_session, cfg_a) == (20, 1, 3.5)  # 18/h -> 3,33 -> 3,5

    cfg_a.rate_limit_limit = 50
    _config(db_session, b["id"], api_key="k", vin="B" * 17, enabled=True)
    # Zwei Fahrzeuge am selben Key teilen sich 48 je Stunde.
    assert max_rate_interval(db_session, cfg_a) == (50, 2, 2.5)
