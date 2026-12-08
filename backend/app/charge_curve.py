"""Ladekurve je Ladevorgang (v0.60.0).

Leistung und Akkustand ueber die Zeit, als eine Zeile `models.ChargingCurve`
je Ladevorgang. Zwei Wege fuellen sie:

* **Home Assistant** schickt die Kurve EINMAL mit dem Push am Ladeende
  (`AutoSessionPush.curve`, Lademonitor-HA 0.13.0). Die Integration liest sie
  aus dem HA-Verlauf (Recorder) - waehrend des Ladens geht nichts zusaetzlich
  ueber die Leitung, und die Warteschlange fuer fehlgeschlagene Pushes nimmt
  sie mit.
* **Die Poller** (MyŠkoda, VW-Datenportal, Renault) sammeln je Abruf einen
  Punkt in `open_curve` (ChargeDetectionStateMixin) und schreiben ihn beim
  Anlegen des Vorgangs hier hinein. So dicht wie das Abfrageintervall:
  bei AC reicht das, eine DC-Ladung hat damit oft nur eine Handvoll Punkte.

BMW CarData liefert keine Kurve, nur fertige Vorgaenge.

**Format.** `points` ist JSON `[[t, kw, soc], ...]`, `t` in UTC-Epochsekunden
(eindeutig, anders als die naive Ortszeit von `start_time`), `kw`/`soc`
duerfen einzeln `null` sein. Gespeichert wird hoechstens `MAX_POINTS` Punkte;
dichtere Kurven werden auf gleich lange Zeitfenster gemittelt.

**Welche Kurve gewinnt,** wenn zwei Quellen denselben Vorgang melden
(`session_merge`): die mit mehr Punkten. HA mit Wallbox-Sensor schlaegt also
einen Poller im 5-Minuten-Takt, ein Poller aber eine HA-Kurve, deren Sensor nur
selten gemeldet hat.

**Kurve nach Akkustand** (`soc_profile`): mittlere Leistung je 5 % Akkustand
ueber viele Ladungen, AC und DC getrennt - erst so sieht man bei DC zuverlaessig,
ab wann das Fahrzeug drosselt, auch wenn eine einzelne Ladung nur wenige Punkte
hat. Idee aus skoda-mate (nur die Idee). Je Ladung zaehlt jede Stufe hoechstens
einmal (Mittel ihrer Punkte), sonst bestimmte eine dicht gemessene Heimladung
das Bild allein; eine Stufe erscheint erst ab `MIN_SESSIONS_PER_STEP` Ladungen.
Seit 0.60.0 (Wunsch des Nutzers 08.12.2026) zeigt das Dashboard das als
Punktwolke mit Trendlinie: `points` je Art haelt je Ladung und ganzem Prozent
Akkustand einen Punkt (Mittel der Leistung), die Stufenmittel sind die Linie.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy.orm import Session

from . import models

MAX_POINTS = 720
# Leistung ueber diesem Wert ist ein Einheitenfehler (W statt kW), kein Laden.
MAX_POWER_KW = 500.0
SOC_STEP = 5
MIN_SESSIONS_PER_STEP = 2
# Punkte mit so wenig Leistung sind Standby/Pause, keine Ladeleistung - sie
# gehoeren in die Kurve des Vorgangs, nicht in das Mittel je Akkustand.
MIN_PROFILE_POWER_KW = 0.5
# Hoechstens so viele Punkte je Art in der Wolke (je Ladung bis zu 100).
MAX_PROFILE_POINTS = 4000


# --------------------------------------------------------------------------
# Punkte lesen und normalisieren
# --------------------------------------------------------------------------

def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            value = float(value)
        except ValueError:
            return None
    if not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def to_epoch(when: datetime) -> int:
    """Naive Zeitpunkte gelten als UTC (so rechnet die Ladeerkennung)."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return int(when.timestamp())


def _parse_time(value: Any) -> int | None:
    if isinstance(value, datetime):
        return to_epoch(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value) if value > 0 else None
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            return to_epoch(datetime.fromisoformat(text))
        except ValueError:
            return None
    return None


def _clean_power(value: Any) -> float | None:
    power = _num(value)
    if power is None or power < 0 or power > MAX_POWER_KW:
        return None
    return round(power, 2)


def _clean_soc(value: Any) -> float | None:
    soc = _num(value)
    if soc is None or soc < 0 or soc > 100:
        return None
    return round(soc, 1)


def normalize(raw: Iterable[Any] | None) -> list[list]:
    """Rohpunkte (HA-Push, Poller) -> sortierte, bereinigte Punkte.

    Nimmt `{"t"|"time", "power_kw"|"kw", "soc"}` oder `[t, kw, soc]`.
    Unbrauchbares faellt still weg - eine kaputte Kurve darf den Push nie
    verwerfen. Gleicher Zeitpunkt: der spaetere Eintrag gewinnt.
    """
    if not raw:
        return []
    by_time: dict[int, list] = {}
    for item in raw:
        if isinstance(item, dict):
            t = _parse_time(item.get("t", item.get("time")))
            kw = _clean_power(item.get("power_kw", item.get("kw")))
            soc = _clean_soc(item.get("soc"))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            t = _parse_time(item[0])
            kw = _clean_power(item[1])
            soc = _clean_soc(item[2]) if len(item) > 2 else None
        else:
            continue
        if t is None or (kw is None and soc is None):
            continue
        previous = by_time.get(t)
        if previous:
            kw = kw if kw is not None else previous[1]
            soc = soc if soc is not None else previous[2]
        by_time[t] = [t, kw, soc]
    points = [by_time[t] for t in sorted(by_time)]
    return downsample(points)


def downsample(points: list[list], limit: int = MAX_POINTS) -> list[list]:
    """Mittelt auf hoechstens `limit` gleich lange Zeitfenster (je Fenster der
    Mittelwert von Leistung und Akkustand, Zeit = Mitte der Punkte darin).
    Erster und letzter Punkt bleiben erhalten."""
    if len(points) <= limit:
        return points
    start, end = points[0][0], points[-1][0]
    span = max(1, end - start)
    width = span / (limit - 2)
    buckets: dict[int, list[list]] = {}
    for point in points[1:-1]:
        buckets.setdefault(int((point[0] - start) / width), []).append(point)
    result = [points[0]]
    for key in sorted(buckets):
        group = buckets[key]
        kws = [p[1] for p in group if p[1] is not None]
        socs = [p[2] for p in group if p[2] is not None]
        result.append(
            [
                int(sum(p[0] for p in group) / len(group)),
                round(sum(kws) / len(kws), 2) if kws else None,
                round(sum(socs) / len(socs), 1) if socs else None,
            ]
        )
    result.append(points[-1])
    return result


# --------------------------------------------------------------------------
# Poller: Punkte waehrend des offenen Vorgangs sammeln
# --------------------------------------------------------------------------

def append_open_point(config: Any, snapshot: Any) -> None:
    """Haengt den Stand eines Abrufs an `config.open_curve` an.

    Gleicher Zeitpunkt wie der letzte Punkt (VW-Datenportal: ein ZIP ohne
    neuen Bericht) ersetzt ihn statt zu verdoppeln.
    """
    captured = getattr(snapshot, "captured_at", None)
    if captured is None:
        return
    kw = _clean_power(getattr(snapshot, "charge_power_kw", None))
    soc = _clean_soc(getattr(snapshot, "soc_percent", None))
    if kw is None and soc is None:
        return
    try:
        points = json.loads(config.open_curve) if config.open_curve else []
    except (TypeError, ValueError):
        points = []
    point = [to_epoch(captured), kw, soc]
    if points and points[-1][0] == point[0]:
        points[-1] = point
    elif points and points[-1][0] > point[0]:
        # Aelterer Cloud-Stand als der letzte Punkt: nicht zurueck in der Zeit.
        return
    else:
        points.append(point)
    # Sicherung gegen einen Vorgang, der nie endet (Kabel steckt wochenlang).
    if len(points) > MAX_POINTS * 2:
        points = downsample(points)
    config.open_curve = json.dumps(points, separators=(",", ":"))


def open_points(config: Any) -> list[list]:
    try:
        return normalize(json.loads(config.open_curve)) if config.open_curve else []
    except (TypeError, ValueError):
        return []


# --------------------------------------------------------------------------
# Speichern
# --------------------------------------------------------------------------

def _load(curve: models.ChargingCurve) -> list[list]:
    try:
        return json.loads(curve.points) if curve.points else []
    except (TypeError, ValueError):
        return []


def attach(
    db: Session, session: models.ChargingSession, points: list[list], source: str
) -> bool:
    """Speichert die Kurve am Vorgang. Hat er schon eine, gewinnt die mit mehr
    Punkten (siehe Modul-Docstring). Gibt zurueck, ob gespeichert wurde.

    Ein einzelner Punkt ist keine Kurve und wird nicht gespeichert.
    """
    if len(points) < 2:
        return False
    if session.id is None:
        db.flush()
    existing = (
        db.query(models.ChargingCurve)
        .filter(models.ChargingCurve.session_id == session.id)
        .first()
    )
    payload = json.dumps(points, separators=(",", ":"))
    if existing is None:
        db.add(
            models.ChargingCurve(
                session_id=session.id,
                source=source,
                points=payload,
                point_count=len(points),
            )
        )
        return True
    if len(points) <= (existing.point_count or 0):
        return False
    existing.source = source
    existing.points = payload
    existing.point_count = len(points)
    existing.created_at = datetime.utcnow()
    return True


def curve_for(db: Session, session_id: str) -> models.ChargingCurve | None:
    return (
        db.query(models.ChargingCurve)
        .filter(models.ChargingCurve.session_id == session_id)
        .first()
    )


def sessions_with_curve(db: Session, session_ids: list[str]) -> dict[str, int]:
    """session_id -> Anzahl Punkte, fuer die Listenansicht (ohne die Punkte)."""
    if not session_ids:
        return {}
    rows = (
        db.query(models.ChargingCurve.session_id, models.ChargingCurve.point_count)
        .filter(models.ChargingCurve.session_id.in_(session_ids))
        .all()
    )
    return {sid: count for sid, count in rows}


def move_curve(db: Session, from_id: str, to_id: str) -> None:
    """Datenqualitaet: beim Zusammenfuehren zweier Dubletten wandert die Kurve
    des geloeschten Vorgangs mit, wenn der behaltene keine (oder eine duennere)
    hat."""
    dropped = curve_for(db, from_id)
    if dropped is None:
        return
    kept = curve_for(db, to_id)
    if kept is None:
        dropped.session_id = to_id
        return
    if (dropped.point_count or 0) > (kept.point_count or 0):
        kept.points, kept.point_count, kept.source = (
            dropped.points,
            dropped.point_count,
            dropped.source,
        )
    db.delete(dropped)


# --------------------------------------------------------------------------
# Ausgabe
# --------------------------------------------------------------------------

def _local(epoch: int) -> datetime:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).astimezone().replace(tzinfo=None)


def curve_out(session: models.ChargingSession, curve: models.ChargingCurve) -> dict:
    points = _load(curve)
    first = points[0][0] if points else 0
    out_points = [
        {
            # Naive LOKALZEIT wie start_time, plus Minuten seit dem ersten Punkt.
            "time": _local(t),
            "minutes": round((t - first) / 60, 2),
            "power_kw": kw,
            "soc": soc,
        }
        for t, kw, soc in points
    ]
    powers = [p[1] for p in points if p[1] is not None]
    return {
        "session_id": session.id,
        "source": curve.source,
        "charging_type": session.charging_type.value if session.charging_type else None,
        "point_count": len(points),
        "max_power_kw": max(powers) if powers else None,
        "avg_power_kw": _time_weighted_power(points),
        "points": out_points,
    }


def _time_weighted_power(points: list[list]) -> float | None:
    """Mittlere Leistung ueber die Zeit (Trapez), nur ueber Abschnitte mit
    Leistung an beiden Enden."""
    total = 0.0
    seconds = 0.0
    for a, b in zip(points, points[1:]):
        if a[1] is None or b[1] is None:
            continue
        dt = b[0] - a[0]
        if dt <= 0:
            continue
        total += (a[1] + b[1]) / 2 * dt
        seconds += dt
    return round(total / seconds, 1) if seconds else None


def soc_profile(
    db: Session,
    user_id: str,
    vehicle_id: str | None = None,
) -> dict:
    """Mittlere Leistung je 5 % Akkustand, AC und DC getrennt (siehe oben)."""
    query = (
        db.query(models.ChargingCurve, models.ChargingSession)
        .join(models.ChargingSession, models.ChargingSession.id == models.ChargingCurve.session_id)
        .filter(models.ChargingSession.user_id == user_id)
    )
    if vehicle_id:
        query = query.filter(models.ChargingSession.vehicle_id == vehicle_id)

    # Art -> Stufe -> Liste der Mittelwerte je Ladung
    cloud: dict[str, list[list[float]]] = {"AC": [], "DC": []}
    steps: dict[str, dict[int, list[float]]] = {"AC": {}, "DC": {}}
    sessions: dict[str, int] = {"AC": 0, "DC": 0}
    peaks: dict[str, list[float]] = {"AC": [], "DC": []}
    for curve, session in query.all():
        kind = session.charging_type.value if session.charging_type else None
        if kind not in steps:
            continue
        per_step: dict[int, list[float]] = {}
        per_percent: dict[int, list[float]] = {}
        for _t, kw, soc in _load(curve):
            if kw is None or soc is None or kw < MIN_PROFILE_POWER_KW:
                continue
            step = min(int(soc // SOC_STEP) * SOC_STEP, 100 - SOC_STEP)
            per_step.setdefault(step, []).append(kw)
            per_percent.setdefault(int(round(soc)), []).append(kw)
        if not per_step:
            continue
        sessions[kind] += 1
        peaks[kind].append(max(max(v) for v in per_step.values()))
        for step, values in per_step.items():
            steps[kind].setdefault(step, []).append(sum(values) / len(values))
        for percent, values in sorted(per_percent.items()):
            cloud[kind].append([percent, round(sum(values) / len(values), 1)])

    def series(kind: str) -> dict:
        rows = [
            {
                "soc_from": step,
                "soc_to": step + SOC_STEP,
                "avg_power_kw": round(sum(values) / len(values), 1),
                "sessions": len(values),
            }
            for step, values in sorted(steps[kind].items())
            if len(values) >= MIN_SESSIONS_PER_STEP
        ]
        points = cloud[kind]
        if len(points) > MAX_PROFILE_POINTS:
            # Gleichmaessig ausduennen, die Wolke bleibt in ihrer Form.
            stride = len(points) / MAX_PROFILE_POINTS
            points = [points[int(i * stride)] for i in range(MAX_PROFILE_POINTS)]
        return {
            "sessions": sessions[kind],
            "points": points,
            "max_power_kw": round(max(peaks[kind]), 1) if peaks[kind] else None,
            "steps": rows,
        }

    return {
        "step_percent": SOC_STEP,
        "min_sessions_per_step": MIN_SESSIONS_PER_STEP,
        "ac": series("AC"),
        "dc": series("DC"),
    }
