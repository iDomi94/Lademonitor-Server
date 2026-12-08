"""Datenqualitaet: warum Zahlen fehlen oder schief sein koennten.

Idee aus skoda-mate (Karte "Data quality", AGPL-3.0, nur die Idee, kein Code),
zugeschnitten auf Lademonitor (Wunsch des Nutzers 02.12.2026). Die Karte liest
nur, was ohnehin in der DB steht, und fragt keine Quelle ab.

Fuenf Pruefungen (`CHECKS`), jede liefert Funde mit einem STABILEN Schluessel:

* ``consumption_missing`` - warum ein Vorgang keinen Verbrauch hat: kein
  km-Stand, km-Stand KLEINER als beim Vorgang davor (Zahlendreher; gleich ist
  in Ordnung - zweimal laden ohne zu fahren), keine kWh. Genau die
  Faelle, die in der Liste als "–" enden (`consumption.py`, Methode
  `unavailable`). Der erste Vorgang eines Fahrzeugs hat nie einen Verbrauch und
  zaehlt deshalb nicht.
* ``implausible`` - SoC-Ende unter SoC-Start, Verbrauch unter
  `MIN_CONSUMPTION` oder ueber `MAX_CONSUMPTION` kWh/100 km, Preis je kWh ueber
  `MAX_PRICE_PER_KWH`. Meist ein Tippfehler.
* ``duplicates`` - zwei Vorgaenge desselben Fahrzeugs, deren Zeiten nach
  derselben Regel zusammenpassen wie beim automatischen Zusammenfuehren
  (`session_merge._matches`). Reparatur: zusammenfuehren, mit Rueckgaengig.
* ``stuck_open`` - eine Quelle haelt seit mehr als `STUCK_AFTER` einen
  offenen Vorgang (Kabel steckt) oder bei abgeschalteter Quelle ueberhaupt
  einen; dazu eine liegen gebliebene Startmeldung aus Home Assistant.
  Reparatur: verwerfen. Steckt das Kabel wirklich noch, beginnt die Quelle
  beim naechsten Abruf einfach einen neuen Vorgang - es geht nur der bis dahin
  gemerkte Start-SoC verloren.
* ``master_data`` - Fahrzeug mit Vorgaengen, aber ohne Akkukapazitaet
  (dann fehlen Schaetzung, Ladeverluste, Reichweite), und Vorgaenge ohne
  Anbieter (dann fehlen Preisvorschlag, Zuhause/Unterwegs, Grundgebuehren).

"Als geprueft markieren" merkt sich die Schluessel der aktuellen Funde
(`models.DataQualityReview`); gezaehlt werden danach nur neue. Die Antwort
traegt keine fertigen Saetze, sondern `reason` plus Werte - die Web-UI baut
den Text in der Sprache des Nutzers (API-Anfragen setzen keine Sprache).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import DateTime
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Session

from . import charge_curve, charge_detection, models
from .consumption import compute_vehicle_consumptions
from .session_merge import START_WINDOW, OVERLAP_TOLERANCE, _matches, merge_into
from .sync import record_deletion

CHECKS = ("consumption_missing", "implausible", "duplicates", "stuck_open", "master_data")
SEVERITY = {
    "consumption_missing": "important",
    "implausible": "important",
    "duplicates": "important",
    "stuck_open": "info",
    "master_data": "info",
}

MIN_CONSUMPTION = 8.0
MAX_CONSUMPTION = 40.0
MAX_PRICE_PER_KWH = 1.5
#: Ab wann ein offener Vorgang einer Quelle als haengend gilt. Ein Auto, das
#: zwei Tage am Kabel steht, ohne dass je ein Ausstecken ankam, ist selten -
#: kuerzer waere jedes Wochenende an der eigenen Wallbox ein Fund.
STUCK_AFTER = timedelta(hours=48)

#: Quellen mit Zustandsmaschine: (Kurzname, Modell, Poller-Modul-Name).
_POLLER_SOURCES = (
    ("myskoda", models.MySkodaConfig, "myskoda_poller"),
    ("vwda", models.VwDataActConfig, "vw_data_act_poller"),
    ("renault", models.RenaultConfig, "renault_poller"),
)


# --------------------------------------------------------------------------
# Pruefungen
# --------------------------------------------------------------------------

def _iso(when: datetime | None) -> str | None:
    return when.isoformat(timespec="minutes") if when else None


def _session_ref(s: models.ChargingSession, vehicle_name: str) -> dict:
    return {
        "session_id": s.id,
        "vehicle_id": s.vehicle_id,
        "vehicle": vehicle_name,
        "start_time": _iso(s.start_time),
        "href": f"sessions#edit={s.id}",
    }


def _finding(key: str, reason: str, **fields) -> dict:
    return {"key": key, "reason": reason, **fields}


def _sessions_by_vehicle(db: Session, user_id: str):
    vehicles = {
        v.id: v for v in db.query(models.Vehicle).filter(models.Vehicle.user_id == user_id).all()
    }
    grouped: dict[str, list[models.ChargingSession]] = {}
    for s in db.query(models.ChargingSession).filter(models.ChargingSession.user_id == user_id):
        grouped.setdefault(s.vehicle_id, []).append(s)
    for sessions in grouped.values():
        sessions.sort(key=lambda s: (s.start_time, s.id))
    return vehicles, grouped


def _check_sessions(vehicles, grouped) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"consumption_missing": [], "implausible": [], "duplicates": []}
    for vehicle_id, sessions in grouped.items():
        vehicle = vehicles.get(vehicle_id)
        name = vehicle.name if vehicle else "?"
        capacity = vehicle.battery_capacity_kwh if vehicle else None
        consumption = compute_vehicle_consumptions(sessions, capacity)

        for i, s in enumerate(sessions):
            ref = _session_ref(s, name)
            prev = sessions[i - 1] if i > 0 else None

            # --- Verbrauch fehlt -------------------------------------------
            if len(sessions) > 1:
                if s.odometer_km is None:
                    out["consumption_missing"].append(
                        _finding(f"{s.id}:no_odometer", "no_odometer", **ref))
                elif prev is not None and prev.odometer_km is not None and s.odometer_km < prev.odometer_km:
                    out["consumption_missing"].append(_finding(
                        f"{s.id}:odometer_not_ascending:{prev.odometer_km}:{s.odometer_km}",
                        "odometer_not_ascending",
                        odometer_km=s.odometer_km, previous_odometer_km=prev.odometer_km,
                        previous_session_id=prev.id, **ref))
                if s.energy_kwh is None:
                    out["consumption_missing"].append(
                        _finding(f"{s.id}:no_energy", "no_energy", **ref))

            # --- Unplausibel -------------------------------------------------
            if s.soc_start is not None and s.soc_end is not None and s.soc_end < s.soc_start:
                out["implausible"].append(_finding(
                    f"{s.id}:soc_reversed:{s.soc_start}:{s.soc_end}", "soc_reversed",
                    soc_start=s.soc_start, soc_end=s.soc_end, **ref))
            result = consumption.get(s.id)
            if result is not None and result.value is not None:
                if result.value < MIN_CONSUMPTION or result.value > MAX_CONSUMPTION:
                    reason = "consumption_low" if result.value < MIN_CONSUMPTION else "consumption_high"
                    out["implausible"].append(_finding(
                        f"{s.id}:{reason}:{result.value}", reason,
                        consumption=result.value, **ref))
            if s.price_per_kwh is not None and s.price_per_kwh > MAX_PRICE_PER_KWH:
                out["implausible"].append(_finding(
                    f"{s.id}:price_high:{s.price_per_kwh}", "price_high",
                    price_per_kwh=s.price_per_kwh, **ref))

        # --- Dubletten -------------------------------------------------------
        for i, a in enumerate(sessions):
            reach = max(a.end_time or a.start_time, a.start_time) + START_WINDOW + OVERLAP_TOLERANCE
            for b in sessions[i + 1:]:
                if b.start_time > reach:
                    break
                if not _matches(a, b.start_time, b.end_time):
                    continue
                keep, drop = suggested_keep(a, b)
                first, second = sorted((a.id, b.id))
                out["duplicates"].append(_finding(
                    f"{first}:{second}", "overlap",
                    vehicle_id=vehicle_id, vehicle=name,
                    sessions=[_session_summary(a), _session_summary(b)],
                    suggested_keep_id=keep.id))
    return out


def _session_summary(s: models.ChargingSession) -> dict:
    return {
        "id": s.id,
        "start_time": _iso(s.start_time),
        "end_time": _iso(s.end_time),
        "soc_start": s.soc_start,
        "soc_end": s.soc_end,
        "energy_kwh": s.energy_kwh,
        "energy_is_estimated": s.energy_is_estimated,
        "odometer_km": s.odometer_km,
        "price_total": s.price_total,
        "source": s.source.value if s.source else None,
        "needs_review": s.needs_review,
        "href": f"sessions#edit={s.id}",
    }


def _filled(s: models.ChargingSession) -> int:
    fields = ("end_time", "soc_start", "soc_end", "energy_kwh", "odometer_km", "price_total",
              "provider_id", "location_id", "charging_type", "latitude")
    return sum(getattr(s, f) is not None for f in fields) + (0 if s.energy_is_estimated else 1)


def suggested_keep(a: models.ChargingSession, b: models.ChargingSession):
    """Welcher Vorgang bleibt: bestaetigt vor "zu pruefen", von Hand
    angelegt/importiert vor automatisch, dann der vollstaendigere, dann der
    aeltere Datensatz. Gibt (behalten, loeschen) zurueck."""
    def score(s):
        return (
            not s.needs_review,
            s.source != models.SessionSource.AUTOMATIC,
            _filled(s),
            -(s.created_at.timestamp() if s.created_at else 0),
        )
    return (a, b) if score(a) >= score(b) else (b, a)


def _check_stuck(db: Session, user_id: str, vehicles, now: datetime) -> list[dict]:
    out: list[dict] = []
    for source, model, _module in _POLLER_SOURCES:
        for config in db.query(model).filter(model.user_id == user_id, model.open_start_time.isnot(None)):
            too_old = now - config.open_start_time > STUCK_AFTER
            if not too_old and config.enabled:
                continue
            vehicle = vehicles.get(config.vehicle_id)
            out.append(_finding(
                f"{source}:{config.vehicle_id}:{_iso(config.open_start_time)}",
                "open_too_long" if config.enabled else "open_source_disabled",
                source=source, vehicle_id=config.vehicle_id,
                vehicle=vehicle.name if vehicle else "?",
                # naive UTC wie die Zustandsmaschine, fuer die Anzeige in Ortszeit
                start_time=_iso(charge_detection.utc_to_local(config.open_start_time)),
                last_captured_at=_iso(charge_detection.utc_to_local(config.last_captured_at))
                if config.last_captured_at else None,
                soc_start=config.open_soc_start))
    for report in db.query(models.ActiveChargeReport).filter(models.ActiveChargeReport.user_id == user_id):
        if now - report.updated_at <= STUCK_AFTER:
            continue
        vehicle = vehicles.get(report.vehicle_id)
        out.append(_finding(
            f"ha:{report.vehicle_id}:{_iso(report.start_time)}", "ha_report_stale",
            source="ha", vehicle_id=report.vehicle_id, vehicle=vehicle.name if vehicle else "?",
            start_time=_iso(report.start_time), last_captured_at=_iso(report.updated_at),
            soc_start=report.soc_start))
    return out


def _check_master_data(vehicles, grouped) -> list[dict]:
    out: list[dict] = []
    for vehicle_id, sessions in grouped.items():
        vehicle = vehicles.get(vehicle_id)
        if vehicle is None:
            continue
        if not vehicle.battery_capacity_kwh:
            out.append(_finding(f"no_capacity:{vehicle_id}", "no_capacity",
                                vehicle_id=vehicle_id, vehicle=vehicle.name, href="settings"))
        for s in sessions:
            if s.provider_id is None:
                out.append(_finding(f"{s.id}:no_provider", "no_provider",
                                    **_session_ref(s, vehicle.name)))
    return out


def collect_findings(db: Session, user_id: str, now: datetime | None = None) -> dict[str, list[dict]]:
    """Alle Funde je Pruefung, ohne Beruecksichtigung von "geprueft"."""
    now = now or datetime.utcnow()
    vehicles, grouped = _sessions_by_vehicle(db, user_id)
    found = _check_sessions(vehicles, grouped)
    found["stuck_open"] = _check_stuck(db, user_id, vehicles, now)
    found["master_data"] = _check_master_data(vehicles, grouped)
    for findings in found.values():
        findings.sort(key=lambda f: f.get("start_time") or "", reverse=True)
    return found


def _reviewed_keys(db: Session, user_id: str) -> dict[str, set[str]]:
    keys: dict[str, set[str]] = {}
    for row in db.query(models.DataQualityReview).filter(models.DataQualityReview.user_id == user_id):
        keys.setdefault(row.check_name, set()).add(row.key)
    return keys


def report(db: Session, user_id: str, now: datetime | None = None) -> dict:
    """Antwort fuer GET /api/data-quality."""
    found = collect_findings(db, user_id, now)
    reviewed = _reviewed_keys(db, user_id)
    checks = []
    for check in CHECKS:
        done = reviewed.get(check, set())
        findings = found.get(check, [])
        open_findings = [f for f in findings if f["key"] not in done]
        checks.append({
            "check": check,
            "severity": SEVERITY[check],
            "count": len(open_findings),
            "reviewed_count": len(findings) - len(open_findings),
            "findings": open_findings,
        })
    merges = (
        db.query(models.DataQualityMerge)
        .filter(models.DataQualityMerge.user_id == user_id, models.DataQualityMerge.undone_at.is_(None))
        .order_by(models.DataQualityMerge.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "checks": checks,
        "important_count": sum(c["count"] for c in checks if c["severity"] == "important"),
        "info_count": sum(c["count"] for c in checks if c["severity"] == "info"),
        "merges": [_merge_out(m) for m in merges],
    }


def mark_reviewed(db: Session, user_id: str, check: str) -> int:
    """Merkt alle aktuellen Funde einer Pruefung als geprueft."""
    current = {f["key"] for f in collect_findings(db, user_id).get(check, [])}
    done = _reviewed_keys(db, user_id).get(check, set())
    new = current - done
    for key in new:
        db.add(models.DataQualityReview(user_id=user_id, check_name=check, key=key))
    return len(new)


def unmark_reviewed(db: Session, user_id: str, check: str) -> int:
    return (
        db.query(models.DataQualityReview)
        .filter(models.DataQualityReview.user_id == user_id, models.DataQualityReview.check_name == check)
        .delete(synchronize_session=False)
    )


# --------------------------------------------------------------------------
# Reparaturen
# --------------------------------------------------------------------------

class RepairError(Exception):
    pass


def _dump(session: models.ChargingSession) -> str:
    data = {}
    for column in models.ChargingSession.__table__.columns:
        value = getattr(session, column.key)
        if isinstance(value, datetime):
            value = value.isoformat()
        elif isinstance(value, Enum):
            value = value.value
        data[column.key] = value
    return json.dumps(data)


def _load_into(session: models.ChargingSession, raw: str, *, skip=("id",)) -> None:
    data = json.loads(raw)
    for column in models.ChargingSession.__table__.columns:
        if column.key in skip or column.key not in data:
            continue
        value = data[column.key]
        if value is not None:
            if isinstance(column.type, DateTime):
                value = datetime.fromisoformat(value)
            elif isinstance(column.type, SAEnum) and column.type.enum_class is not None:
                value = column.type.enum_class(value)
        setattr(session, column.key, value)


def _owned_session(db: Session, user_id: str, session_id: str) -> models.ChargingSession:
    s = db.get(models.ChargingSession, session_id)
    if s is None or s.user_id != user_id:
        raise RepairError("not_found")
    return s


def merge_duplicates(db: Session, user_id: str, keep_id: str, drop_id: str) -> models.DataQualityMerge:
    """Fuehrt `drop` in `keep` zusammen und loescht `drop` (mit Grabstein).

    Gefuellt werden nach den Regeln von `session_merge.merge_into`: leere
    Felder immer, vorhandene nur an noch automatisch zu pruefenden Vorgaengen.
    Die Notiz des geloeschten Vorgangs wird angehaengt.
    """
    if keep_id == drop_id:
        raise RepairError("same_session")
    keep = _owned_session(db, user_id, keep_id)
    drop = _owned_session(db, user_id, drop_id)
    if keep.vehicle_id != drop.vehicle_id:
        raise RepairError("different_vehicle")

    undo = models.DataQualityMerge(
        user_id=user_id, kept_id=keep.id, kept_before=_dump(keep), dropped=_dump(drop)
    )
    merge_into(db, keep, drop, "Zusammenführen (Datenqualität)")
    if drop.notes and drop.notes not in (keep.notes or ""):
        keep.notes = f"{keep.notes}\n{drop.notes}" if keep.notes else drop.notes
    keep.updated_at = datetime.utcnow()
    db.add(undo)
    # Die Ladekurve des geloeschten Vorgangs geht nicht verloren (die dichtere
    # bleibt). Rueckgaengig holt sie nicht zurueck - sie bleibt am behaltenen.
    charge_curve.move_curve(db, drop.id, keep.id)
    db.flush()
    record_deletion(db, user_id, models.SyncEntityType.SESSION, drop.id)
    db.delete(drop)
    return undo


def undo_merge(db: Session, user_id: str, merge_id: str) -> models.ChargingSession:
    """Stellt den behaltenen Vorgang wieder her und legt den geloeschten neu an."""
    merge = db.get(models.DataQualityMerge, merge_id)
    if merge is None or merge.user_id != user_id:
        raise RepairError("not_found")
    if merge.undone_at is not None:
        raise RepairError("already_undone")
    kept = db.get(models.ChargingSession, merge.kept_id)
    if kept is None or kept.user_id != user_id:
        raise RepairError("kept_missing")
    dropped_data = json.loads(merge.dropped)
    if db.get(models.Vehicle, dropped_data.get("vehicle_id")) is None:
        raise RepairError("vehicle_missing")

    _load_into(kept, merge.kept_before, skip=("id", "created_at"))
    kept.updated_at = datetime.utcnow()
    restored = models.ChargingSession()
    _load_into(restored, merge.dropped, skip=("id",))
    restored.id = models.gen_uuid()
    restored.updated_at = datetime.utcnow()
    # Fremdschluessel, die inzwischen geloescht sind, nicht wiederbeleben.
    if restored.provider_id and db.get(models.Provider, restored.provider_id) is None:
        restored.provider_id = None
    if restored.location_id and db.get(models.ChargingLocation, restored.location_id) is None:
        restored.location_id = None
    db.add(restored)
    merge.undone_at = datetime.utcnow()
    return restored


def _merge_out(m: models.DataQualityMerge) -> dict:
    dropped = json.loads(m.dropped)
    return {
        "id": m.id,
        "created_at": _iso(m.created_at),
        "kept_id": m.kept_id,
        "dropped_start_time": (dropped.get("start_time") or "")[:16] or None,
        "dropped_energy_kwh": dropped.get("energy_kwh"),
    }


def discard_open(db: Session, user_id: str, source: str, vehicle_id: str) -> None:
    """Verwirft einen offenen Vorgang einer Quelle bzw. die HA-Startmeldung."""
    if source == "ha":
        exists = db.query(models.ActiveChargeReport).filter(
            models.ActiveChargeReport.user_id == user_id,
            models.ActiveChargeReport.vehicle_id == vehicle_id,
        ).first()
        if exists is None:
            raise RepairError("not_found")
        from .active_sessions import clear_report
        clear_report(db, user_id, vehicle_id)
        return
    for key, model, module_name in _POLLER_SOURCES:
        if key != source:
            continue
        config = db.query(model).filter(model.user_id == user_id, model.vehicle_id == vehicle_id).first()
        if config is None or config.open_start_time is None:
            raise RepairError("not_found")
        import importlib
        poller = importlib.import_module(f".{module_name}", __package__)
        started = config.open_start_time
        charge_detection.reset_open_session(config)
        poller.SOURCE.log(
            db, config, "session_discarded",
            f"Offener Ladevorgang seit {started:%d.%m.%Y %H:%M} (UTC) ueber die "
            "Datenqualitaets-Karte verworfen.",
            force=True,
        )
        return
    raise RepairError("unknown_source")
