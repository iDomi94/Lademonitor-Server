from collections import defaultdict
from datetime import date, datetime, time

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user
from .. import battery
from ..consumption import compute_vehicle_consumptions
from ..database import get_db
from ..fees import load_allocation
from ..range_estimate import build_range
from ..review import build_review
from ..vehicle_costs import cost_entries, has_cost_data, ownership_entries
from .. import drive_breakdown
from ..temperature import (
    BUCKET_WIDTH_C,
    build_buckets,
    build_seasons,
    build_trend,
    collect_points,
)

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/summary", response_model=schemas.StatsSummary)
def stats_summary(
    vehicle_id: str | None = None,
    # Inklusiver Datumsfilter, wie bei GET /api/sessions - schraenkt hier zusaetzlich
    # ein, worueber Verbrauch/km-Differenzen berechnet werden (dieselbe Logik wie beim
    # bestehenden vehicle_id-Filter: der Filter wirkt VOR der Aggregation).
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    q = db.query(models.ChargingSession).filter(models.ChargingSession.user_id == user.id)
    if vehicle_id:
        q = q.filter(models.ChargingSession.vehicle_id == vehicle_id)
    if start_date:
        q = q.filter(models.ChargingSession.start_time >= datetime.combine(start_date, time.min))
    if end_date:
        q = q.filter(models.ChargingSession.start_time <= datetime.combine(end_date, time.max))
    sessions = q.order_by(models.ChargingSession.start_time).all()

    # Grundgebuehren (fees.py): umgelegt wird ueber ALLE Vorgaenge des
    # Nutzers, erst danach greifen die Filter oben - sonst bekaeme der letzte
    # Vorgang vor der Filtergrenze die ganze Gebuehr seiner Periode.
    allocation = load_allocation(db, user.id)
    shares = allocation.shares

    def cost(s: models.ChargingSession) -> float:
        """Kosten eines Vorgangs inkl. seines Grundgebuehr-Anteils."""
        return (s.price_total or 0) + shares.get(s.id, 0)

    # Perioden ohne einen einzigen Ladevorgang: bezahlt, aber an keinem
    # Vorgang sichtbar. Sie gehoeren zu keinem Fahrzeug (ein Abo gilt fuers
    # Konto), fallen bei einem Fahrzeugfilter also weg; beim Datumsfilter
    # zaehlt der Beginn der Periode.
    unallocated = []
    if not vehicle_id:
        unallocated = [
            p
            for p in allocation.unallocated
            if (not start_date or p.start >= start_date) and (not end_date or p.start <= end_date)
        ]

    total_sessions = len(sessions)
    total_kwh = sum(s.energy_kwh or 0 for s in sessions)
    session_fees = sum(shares.get(s.id, 0) for s in sessions)
    unallocated_fees = sum(p.amount for p in unallocated)
    total_fees = session_fees + unallocated_fees
    total_cost = sum(s.price_total or 0 for s in sessions) + total_fees

    # Gewichteter Durchschnittspreis: Gesamtkosten / Gesamt-kWh (nicht der simple
    # Mittelwert der Einzelpreise, da sonst kleine Ladevorgänge das Bild verzerren)
    avg_price = round(total_cost / total_kwh, 4) if total_kwh else None

    # AC/DC-Anteil nach geladener Energie, NICHT nach Anzahl Ladevorgänge -
    # ein langer AC-Ladevorgang zuhause zaehlt sonst genauso viel wie eine
    # kurze DC-Schnellladung und verzerrt das Bild
    ac_kwh = sum(s.energy_kwh or 0 for s in sessions if s.charging_type == models.ChargingType.AC)
    dc_kwh = sum(s.energy_kwh or 0 for s in sessions if s.charging_type == models.ChargingType.DC)
    typed_kwh = ac_kwh + dc_kwh
    ac_share = round(ac_kwh / typed_kwh * 100, 1) if typed_kwh else None
    dc_share = round(dc_kwh / typed_kwh * 100, 1) if typed_kwh else None

    # Sonnenstrom/Hausakku: nur wo Home Assistant den Netzbezug gemessen hat.
    # Ein fehlender grid_energy_kwh heisst "unbekannt", nicht "alles Netz" -
    # und auch nicht "alles Sonne".
    solar_kwh = sum(
        max(s.energy_kwh - s.grid_energy_kwh, 0)
        for s in sessions
        if s.energy_kwh is not None and s.grid_energy_kwh is not None
    )

    # Verbrauch, Preis je 100 km und km - Fix 2026-11-04 (0.49.1). Vorher:
    # Summe der kWh ab dem zweiten Vorgang im Zeitraum / km zwischen erstem
    # und letztem Kilometerstand. Ueber lange Zeitraeume passte das, bei
    # kurzen aber haengt es allein daran, WANN geladen wurde: "Monat bis
    # jetzt" mit zwei Ladungen (01.11. 40,6 kWh, 03.11. 30,7 kWh, 104 km
    # dazwischen) ergab 29,5 kWh/100 km, obwohl beide Vorgaenge einzeln bei
    # 19-21 lagen - die 30,7 kWh fuellten den Akku weit ueber den Stand vom
    # 01.11. hinaus. Ausserdem wurden bei mehreren Fahrzeugen ohne Filter die
    # Kilometerstaende verschiedener Autos voneinander abgezogen.
    #
    # Jetzt wie im Rueckblick (review.py) und im Monatsdiagramm: Verbrauch je
    # Vorgang aus der VOLLSTAENDIGEN Fahrzeughistorie (consumption.py, also
    # SoC-korrigiert), km-gewichtet ueber die Vorgaenge im Zeitraum. Bei
    # lueckenloser SoC-Kette ist das eine Teleskopsumme - (geladene kWh minus
    # Zuwachs im Akku) / km -, glaettet also genauso wie vorher, nur ohne den
    # Fehler durch den Akkustand am Rand des Zeitraums.
    history = sessions
    if start_date or end_date:
        hq = db.query(models.ChargingSession).filter(models.ChargingSession.user_id == user.id)
        if vehicle_id:
            hq = hq.filter(models.ChargingSession.vehicle_id == vehicle_id)
        history = hq.order_by(models.ChargingSession.start_time).all()

    consumption_by_session_id = {}
    for vid in {s.vehicle_id for s in history}:
        vehicle = db.get(models.Vehicle, vid)
        vehicle_sessions = [s for s in history if s.vehicle_id == vid]
        capacity = vehicle.battery_capacity_kwh if vehicle else None
        consumption_by_session_id.update(compute_vehicle_consumptions(vehicle_sessions, capacity))

    consumption_num = consumption_km = 0.0
    for s in sessions:
        result = consumption_by_session_id.get(s.id)
        if result and result.value is not None and result.km:
            consumption_num += result.value * result.km
            consumption_km += result.km
    raw_consumption = consumption_num / consumption_km if consumption_km else None
    consumption = round(raw_consumption, 1) if raw_consumption is not None else None

    # Preis je 100 km = dieser Verbrauch x Ø Preis je kWh (inkl. Grundgebuehren).
    # Gesamtkosten / km haette denselben Randfehler wie oben: wer am letzten
    # Tag des Zeitraums 60 kWh laedt, faehrt sie erst danach.
    price_per_100km = (
        round(raw_consumption * total_cost / total_kwh, 2)
        if raw_consumption is not None and total_kwh
        else None
    )

    # Gefahrene km je Fahrzeug: letzter Stand im Zeitraum minus Anker (letzter
    # Stand VOR dem Zeitraum, ohne den der erste im Zeitraum) - dieselbe Regel
    # wie review.py::_km, und genau die Strecke, ueber die der Verbrauch oben
    # gemittelt ist. Negativ (Zahlendreher) wird 0.
    total_km_driven = None
    first_day = datetime.combine(start_date, time.min) if start_date else None
    in_range_ids = {s.id for s in sessions}
    for vid in {s.vehicle_id for s in sessions}:
        readings = [s for s in history if s.vehicle_id == vid and s.odometer_km is not None]
        inside = [s for s in readings if s.id in in_range_ids]
        if not inside:
            continue
        before = [s for s in readings if first_day and s.start_time < first_day]
        if not before and len(inside) < 2:
            continue
        anchor = before[-1].odometer_km if before else inside[0].odometer_km
        total_km_driven = (total_km_driven or 0) + max(inside[-1].odometer_km - anchor, 0)

    # Anbieter-Aufteilung (kWh + bezahlt) - Sessions ohne Anbieter landen in
    # einem eigenen "Ohne Anbieter"-Eintrag, damit die Summen vollstaendig bleiben
    provider_ids = {s.provider_id for s in sessions if s.provider_id}
    providers_by_id = (
        {p.id: p for p in db.query(models.Provider).filter(models.Provider.id.in_(provider_ids)).all()}
        if provider_ids
        else {}
    )
    provider_kwh: dict[str, float] = defaultdict(float)
    provider_cost: dict[str, float] = defaultdict(float)
    provider_fees: dict[str, float] = defaultdict(float)
    for s in sessions:
        name = providers_by_id[s.provider_id].name if s.provider_id in providers_by_id else "Ohne Anbieter"
        provider_kwh[name] += s.energy_kwh or 0
        provider_cost[name] += cost(s)
        provider_fees[name] += shares.get(s.id, 0)
    if unallocated:
        fee_provider_ids = {p.provider_id for p in unallocated} - set(providers_by_id)
        if fee_provider_ids:
            providers_by_id.update(
                {
                    p.id: p
                    for p in db.query(models.Provider)
                    .filter(models.Provider.id.in_(fee_provider_ids))
                    .all()
                }
            )
        for p in unallocated:
            name = providers_by_id[p.provider_id].name if p.provider_id in providers_by_id else "Ohne Anbieter"
            provider_kwh[name] += 0  # Anbieter auch ohne kWh in der Liste fuehren
            provider_cost[name] += p.amount
            provider_fees[name] += p.amount
    by_provider = [
        schemas.ProviderStat(
            provider_name=name,
            total_kwh=round(provider_kwh[name], 2),
            total_cost=round(provider_cost[name], 2),
            total_fees=round(provider_fees[name], 2),
        )
        # Groesster Anteil zuerst, passend zur Legenden-Reihenfolge im Web-UI
        for name in sorted(provider_kwh.keys(), key=lambda n: provider_kwh[n], reverse=True)
    ]

    # Zuhause/Arbeit/Unterwegs nach models.Provider.charging_place. Vorgaenge
    # ohne Anbieter zaehlen als unterwegs (der Normalfall ohne Anbieter ist
    # die spontane Ladung an einer fremden Saeule), nicht umgelegte
    # Gebuehren beim Ort ihres Anbieters.
    by_place = build_by_place(sessions, providers_by_id, unallocated, cost)

    # Monatlicher Verbrauch: dieselbe Fallback-Kette wie pro Ladevorgang
    # (consumption.py), km-gewichtet gemittelt statt naiv pro Session.
    # consumption_by_session_id kommt von oben, aus der ganzen Historie -
    # sonst fehlte dem ersten Vorgang im Zeitraum sein Vorgaenger.

    monthly_cost: dict[str, float] = defaultdict(float)
    monthly_fees: dict[str, float] = defaultdict(float)
    monthly_kwh: dict[str, float] = defaultdict(float)
    monthly_count: dict[str, int] = defaultdict(int)
    monthly_consumption_num: dict[str, float] = defaultdict(float)
    monthly_consumption_km: dict[str, float] = defaultdict(float)
    # Nicht umgelegte Gebuehren im Monat, in dem ihre Periode beginnt.
    for p in unallocated:
        key = p.start.strftime("%Y-%m")
        monthly_cost[key] += p.amount
        monthly_fees[key] += p.amount
    for s in sessions:
        key = s.start_time.strftime("%Y-%m")
        monthly_cost[key] += cost(s)
        monthly_fees[key] += shares.get(s.id, 0)
        monthly_kwh[key] += s.energy_kwh or 0
        monthly_count[key] += 1
        result = consumption_by_session_id.get(s.id)
        if result and result.value is not None and result.km:
            monthly_consumption_num[key] += result.value * result.km
            monthly_consumption_km[key] += result.km

    monthly = [
        schemas.MonthlyStat(
            month=month,
            total_cost=round(monthly_cost[month], 2),
            total_kwh=round(monthly_kwh[month], 2),
            session_count=monthly_count[month],
            total_fees=round(monthly_fees[month], 2),
            avg_consumption_kwh_per_100km=(
                round(monthly_consumption_num[month] / monthly_consumption_km[month], 1)
                if monthly_consumption_km.get(month)
                else None
            ),
        )
        # Neuester Monat zuerst
        for month in sorted(monthly_cost.keys(), reverse=True)
    ]

    return schemas.StatsSummary(
        total_sessions=total_sessions,
        total_kwh=round(total_kwh, 2),
        total_cost=round(total_cost, 2),
        total_fees=round(total_fees, 2),
        unallocated_fees=round(unallocated_fees, 2),
        avg_price_per_kwh=avg_price,
        avg_consumption_kwh_per_100km=consumption,
        price_per_100km=price_per_100km,
        ac_share_pct=ac_share,
        dc_share_pct=dc_share,
        ac_kwh=round(ac_kwh, 2),
        dc_kwh=round(dc_kwh, 2),
        solar_kwh=round(solar_kwh, 2),
        total_km_driven=total_km_driven,
        by_provider=by_provider,
        by_place=by_place,
        monthly=monthly,
        vehicle_costs=build_vehicle_costs(
            db, user, vehicle_id, start_date, end_date, round(total_cost, 2), total_km_driven
        ),
    )


def build_vehicle_costs(
    db: Session,
    user: models.User,
    vehicle_id: str | None,
    start_date: date | None,
    end_date: date | None,
    charging_cost: float,
    km_driven: int | None,
) -> schemas.VehicleCostSummary | None:
    """Gesamtkosten: Laden + sonstige Kosten + Wertverlust/Leasing.

    Folgt denselben Filtern wie der Rest der Zusammenfassung. `None`, solange
    es zu keinem der betrachteten Fahrzeuge Kosten oder eine Kauf-/
    Leasingangabe gibt - dann blendet das Dashboard den Abschnitt aus.
    """
    vq = db.query(models.Vehicle).filter(models.Vehicle.user_id == user.id)
    if vehicle_id:
        vq = vq.filter(models.Vehicle.id == vehicle_id)
    vehicles = vq.all()
    if not vehicles:
        return None
    ids = [v.id for v in vehicles]
    costs = db.query(models.VehicleCost).filter(models.VehicleCost.vehicle_id.in_(ids)).all()
    if not any(has_cost_data(v, costs) for v in vehicles):
        return None

    today = date.today()
    until = min(end_date, today) if end_date else today
    entries = cost_entries(costs, until)
    for v in vehicles:
        if v.ownership not in ("purchase", "leasing"):
            continue
        # Die km-Staende fuer die Restwertkurve kommen aus der GANZEN
        # Historie des Fahrzeugs, nicht nur aus dem gefilterten Zeitraum.
        history = (
            db.query(models.ChargingSession)
            .filter(
                models.ChargingSession.vehicle_id == v.id,
                models.ChargingSession.odometer_km.isnot(None),
            )
            .all()
        )
        entries.extend(ownership_entries(v, history, until))
    entries = [e for e in entries if not start_date or e.day >= start_date]

    by_cat: dict[str, float] = defaultdict(float)
    if charging_cost:
        by_cat["charging"] = charging_cost
    for e in entries:
        by_cat[e.category] += e.amount
    ownership_cost = sum(a for c, a in by_cat.items() if c in ("depreciation", "leasing"))
    other_cost = sum(a for c, a in by_cat.items() if c not in ("charging", "depreciation", "leasing"))
    total = charging_cost + other_cost + ownership_cost
    return schemas.VehicleCostSummary(
        charging_cost=round(charging_cost, 2),
        other_cost=round(other_cost, 2),
        ownership_cost=round(ownership_cost, 2),
        total_cost=round(total, 2),
        cost_per_km=round(total / km_driven, 3) if km_driven and km_driven > 0 else None,
        by_category=[
            schemas.CostCategoryStat(category=c, amount=round(a, 2))
            for c, a in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
            if a
        ],
    )


PLACE_ORDER = ("home", "work", "public")


def build_by_place(sessions, providers_by_id, unallocated, cost) -> list[schemas.PlaceStat]:
    """Kennzahlen je Ladeort-Art. Leer, solange kein Vorgang "Zuhause" oder
    "Arbeit" ist - eine Aufteilung mit nur "Unterwegs" sagt nichts."""

    def place_of(provider_id: str | None) -> str:
        provider = providers_by_id.get(provider_id) if provider_id else None
        place = getattr(provider, "charging_place", None)
        return place if place in PLACE_ORDER else "public"

    count: dict[str, int] = defaultdict(int)
    kwh: dict[str, float] = defaultdict(float)
    total: dict[str, float] = defaultdict(float)
    for s in sessions:
        place = place_of(s.provider_id)
        count[place] += 1
        kwh[place] += s.energy_kwh or 0
        total[place] += cost(s)
    if not (count["home"] or count["work"]):
        return []
    for p in unallocated:
        total[place_of(p.provider_id)] += p.amount
    return [
        schemas.PlaceStat(
            place=place,
            session_count=count[place],
            total_kwh=round(kwh[place], 2),
            total_cost=round(total[place], 2),
            avg_price_per_kwh=round(total[place] / kwh[place], 4) if kwh[place] else None,
        )
        for place in PLACE_ORDER
        if count[place] or total[place]
    ]


@router.get("/drive-breakdown", response_model=schemas.DriveBreakdownStats)
def stats_drive_breakdown(
    vehicle_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Mehrverbrauch je Fahrt, aufgeteilt in Tempo, Temperatur und Rest.

    Das Modell (drive_breakdown.py) gilt fuer EIN Fahrzeug und wird aus allen
    seinen Fahrten mit Tempo angepasst; der Datumsfilter wirkt wie bei
    `/temperature` erst auf die fertigen Punkte.
    """
    vehicles = db.query(models.Vehicle).filter(models.Vehicle.user_id == user.id).all()
    if vehicle_id is None:
        with_sessions = {
            row[0]
            for row in db.query(models.ChargingSession.vehicle_id)
            .filter(models.ChargingSession.user_id == user.id)
            .distinct()
        }
        if len(with_sessions) > 1:
            return schemas.DriveBreakdownStats(
                needs_vehicle=True, min_drives=drive_breakdown.MIN_DRIVES
            )
        vehicle_id = next(iter(with_sessions), None)
    if vehicle_id is None or not any(v.id == vehicle_id for v in vehicles):
        return schemas.DriveBreakdownStats(min_drives=drive_breakdown.MIN_DRIVES)

    sessions = (
        db.query(models.ChargingSession)
        .filter(
            models.ChargingSession.user_id == user.id,
            models.ChargingSession.vehicle_id == vehicle_id,
        )
        .all()
    )
    capacity = {v.id: v.battery_capacity_kwh for v in vehicles}
    model, drives, without_speed, without_temp = drive_breakdown.analyse_user(
        sessions, capacity
    ).get(vehicle_id, (None, [], 0, 0))

    if start_date:
        limit = datetime.combine(start_date, time.min)
        drives = [d for d in drives if d.start_time >= limit]
    if end_date:
        limit = datetime.combine(end_date, time.max)
        drives = [d for d in drives if d.start_time <= limit]

    points = []
    if model is not None:
        for d in drives:
            part = drive_breakdown.split(model, d.speed_kmh, d.temp_c, d.consumption)
            points.append(
                schemas.DriveBreakdownPointOut(
                    session_id=d.session_id,
                    start_time=d.start_time,
                    speed_kmh=d.speed_kmh,
                    temp_c=round(d.temp_c, 1),
                    km=round(d.km, 1),
                    consumption_kwh_per_100km=d.consumption,
                    base=part.base,
                    speed=part.speed,
                    temperature=part.temperature,
                    rest=part.rest,
                )
            )
    return schemas.DriveBreakdownStats(
        vehicle_id=vehicle_id,
        model=(
            schemas.DriveBreakdownModelOut(
                base_consumption=model.base_consumption,
                aero=model.aero,
                base_load_kw=model.base_load_kw,
                heat_kw_per_k=model.heat_kw_per_k,
                cool_kw_per_k=model.cool_kw_per_k,
                heat_below_c=drive_breakdown.HEAT_BELOW_C,
                cool_above_c=drive_breakdown.COOL_ABOVE_C,
                reference_speed_kmh=model.reference_speed_kmh,
                drive_count=model.drive_count,
                normal_consumption=model.predict(
                    model.reference_speed_kmh, drive_breakdown.HEAT_BELOW_C
                ),
            )
            if model is not None
            else None
        ),
        drives=sorted(points, key=lambda p: p.start_time, reverse=True),
        drives_without_speed=without_speed,
        drives_without_temp=without_temp,
        min_drives=drive_breakdown.MIN_DRIVES,
    )


@router.get("/temperature", response_model=schemas.TemperatureStats)
def stats_temperature(
    vehicle_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Verbrauch gegen Aussentemperatur und Jahreszeit.

    Eigener Endpunkt statt eines weiteren Feldes in `/summary`: die Antwort
    enthaelt einen Punkt JE FAHRT (fuer das Streudiagramm) und waere damit um
    ein Vielfaches groesser als die Kennzahlen, die das Dashboard sonst
    braucht - die soll nicht jeder Seitenaufruf mitschleppen.

    Wichtig beim Datumsfilter: anders als bei `/summary` wird hier NICHT die
    gefilterte Menge gerechnet und dann ausgewertet. Die Verbrauchskette
    braucht immer die vollstaendige Fahrzeughistorie (siehe consumption.py),
    sonst bekaeme der erste Vorgang im Zeitraum den falschen Vorgaenger - und
    fuer die Temperatur-Paarung gilt dasselbe. Gefiltert wird deshalb erst
    danach, auf den fertigen Punkten.
    """
    sessions = (
        db.query(models.ChargingSession)
        .filter(models.ChargingSession.user_id == user.id)
        .order_by(models.ChargingSession.start_time)
        .all()
    )
    if vehicle_id:
        sessions = [s for s in sessions if s.vehicle_id == vehicle_id]

    capacity_by_vehicle_id = {
        v.id: v.battery_capacity_kwh
        for v in db.query(models.Vehicle).filter(models.Vehicle.user_id == user.id).all()
    }

    points, without_temp = collect_points(sessions, capacity_by_vehicle_id)

    if start_date:
        limit = datetime.combine(start_date, time.min)
        points = [p for p in points if p.start_time >= limit]
    if end_date:
        limit = datetime.combine(end_date, time.max)
        points = [p for p in points if p.start_time <= limit]

    return schemas.TemperatureStats(
        points=[
            schemas.TempPointOut(
                session_id=p.session_id,
                start_time=p.start_time,
                temp_c=p.temp_c,
                consumption_kwh_per_100km=p.consumption,
                km=round(p.km, 1),
                consumption_method=p.method,
                season=p.season,
            )
            for p in points
        ],
        buckets=[
            schemas.TempBucketOut(
                from_c=b.from_c,
                to_c=b.to_c,
                avg_consumption_kwh_per_100km=b.avg_consumption,
                session_count=b.session_count,
                km=b.km,
            )
            for b in build_buckets(points)
        ],
        seasons=[
            schemas.SeasonStatOut(
                season=s.season,
                avg_consumption_kwh_per_100km=s.avg_consumption,
                session_count=s.session_count,
                km=s.km,
            )
            for s in build_seasons(points)
        ],
        trend=(
            schemas.TempTrendOut(
                slope=trend.slope,
                intercept=trend.intercept,
                r2=trend.r2,
                consumption_at_0c=trend.consumption_at_0c,
                consumption_at_20c=trend.consumption_at_20c,
                extra_pct_at_0c=trend.extra_pct_at_0c,
                # Bis v0.34.0 fehlten die folgenden Felder in der Antwort -
                # alle Clients fielen deshalb auf die einfache Gerade zurueck.
                model=trend.model,
                curve=[
                    schemas.TempCurveVertexOut(temp_c=v.temp_c, consumption=v.consumption)
                    for v in trend.curve
                ],
                breakpoint_c=trend.breakpoint_c,
                slope_cold=trend.slope_cold,
                slope_warm=trend.slope_warm,
                at_0c_is_extrapolated=trend.at_0c_is_extrapolated,
            )
            if (trend := build_trend(points))
            else None
        ),
        sessions_without_temp=without_temp,
        bucket_width_c=BUCKET_WIDTH_C,
        range=_range_out(db, user, sessions, points, vehicle_id),
    )


def _range_out(db, user, sessions, points, vehicle_id) -> schemas.TempRangeOut | None:
    """Reale Reichweite (range_estimate.py) - nur fuer genau EIN Fahrzeug:
    die Kurve mehrerer Autos passt zu keiner Akkukapazitaet."""
    sessions_by_id = {s.id: s for s in sessions}
    vehicle_ids = {sessions_by_id[p.session_id].vehicle_id for p in points if p.session_id in sessions_by_id}
    if vehicle_id:
        vehicle_ids = {vehicle_id}
    if len(vehicle_ids) != 1:
        return None
    vehicle = (
        db.query(models.Vehicle)
        .filter(models.Vehicle.id == next(iter(vehicle_ids)), models.Vehicle.user_id == user.id)
        .first()
    )
    if vehicle is None:
        return None
    provider_meters = {
        p.id: p.energy_meter
        for p in db.query(models.Provider).filter(models.Provider.user_id == user.id).all()
    }
    estimate = build_range(points, sessions_by_id, vehicle, provider_meters)
    if estimate is None:
        return None
    return schemas.TempRangeOut(
        vehicle_id=estimate.vehicle_id,
        capacity_kwh=estimate.capacity_kwh,
        loss_pct=estimate.loss_pct,
        measured_from_c=estimate.measured_from_c,
        measured_to_c=estimate.measured_to_c,
        rows=[
            schemas.TempRangeRowOut(
                temp_c=r.temp_c,
                consumption_kwh_per_100km=r.consumption,
                range_km=r.range_km,
                extrapolated=r.extrapolated,
            )
            for r in estimate.rows
        ],
        curve=[schemas.TempCurveVertexOut(temp_c=t, consumption=c) for t, c in estimate.curve],
    )


@router.get("/battery", response_model=schemas.BatteryStats)
def stats_battery(
    vehicle_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Akku-Gesundheit und Ladeverluste je Fahrzeug (siehe battery.py).

    Eine Liste je Fahrzeug statt einer Gesamtzahl: scheinbare Kapazitaeten
    zweier Autos zu mischen ergaebe nichts Sinnvolles. Der Datumsfilter wirkt
    auf die Vorgaenge selbst - anders als beim Verbrauch gibt es hier keine
    Kette, jeder Vorgang steht fuer sich. Der Anfangswert des Verlaufs ist dann
    allerdings der Anfang des ZEITRAUMS, nicht der Aufzeichnung.
    """
    vehicles = db.query(models.Vehicle).filter(models.Vehicle.user_id == user.id).all()
    if vehicle_id:
        vehicles = [v for v in vehicles if v.id == vehicle_id]
    providers = db.query(models.Provider).filter(models.Provider.user_id == user.id).all()
    provider_names = {p.id: p.name for p in providers}
    provider_meters = {p.id: p.energy_meter for p in providers}

    result = []
    for vehicle in sorted(vehicles, key=lambda v: v.name or ""):
        q = db.query(models.ChargingSession).filter(
            models.ChargingSession.user_id == user.id,
            models.ChargingSession.vehicle_id == vehicle.id,
        )
        if start_date:
            q = q.filter(models.ChargingSession.start_time >= datetime.combine(start_date, time.min))
        if end_date:
            q = q.filter(models.ChargingSession.start_time <= datetime.combine(end_date, time.max))
        sessions = q.all()
        if not sessions:
            continue

        nominal = vehicle.battery_capacity_kwh or None
        points, excluded = battery.collect_points(sessions, nominal, provider_meters)
        by_type, by_provider = battery.build_losses(points, nominal)
        health = battery.build_health(points)

        def out(group, name=None):
            return schemas.BatteryLossGroupOut(
                key=name if name is not None else group.key,
                session_count=group.session_count,
                energy_kwh=group.energy_kwh,
                apparent_capacity_kwh=group.apparent_capacity_kwh,
                loss_pct=group.loss_pct,
            )

        result.append(
            schemas.BatteryVehicleOut(
                vehicle_id=vehicle.id,
                vehicle_name=vehicle.name,
                nominal_capacity_kwh=nominal,
                points=[
                    schemas.BatteryPointOut(
                        session_id=p.session_id,
                        start_time=p.start_time,
                        charging_type=p.charging_type,
                        soc_delta=p.soc_delta,
                        energy_kwh=p.energy_kwh,
                        apparent_capacity_kwh=p.apparent_capacity_kwh,
                        loss_pct=p.loss_pct,
                        energy_meter=p.energy_meter,
                    )
                    for p in points
                ],
                losses_by_type=[out(g) for g in by_type],
                losses_by_provider=[
                    out(g, provider_names.get(g.key, "")) for g in by_provider
                ],
                health_periods=[
                    schemas.BatteryHealthPeriodOut(
                        period=p.period, index_pct=p.index_pct, session_count=p.session_count
                    )
                    for p in health.periods
                ],
                health_latest_index_pct=health.latest_index_pct,
                health_trend_pct_per_year=health.trend_pct_per_year,
                health_baselines=health.baselines,
                excluded=schemas.BatteryExclusionsOut(**excluded.__dict__),
                min_soc_delta=battery.MIN_SOC_DELTA,
            )
        )
    return schemas.BatteryStats(vehicles=result)


@router.get("/review", response_model=schemas.ReviewOut)
def stats_review(
    period: Literal["year", "month"] = "year",
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    vehicle_id: str | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Jahres- bzw. Monatsrueckblick (review.py). Ohne Angabe: das laufende
    Jahr bzw. der laufende Monat."""
    today = date.today()
    year = year or today.year
    if period == "month":
        month = month or (today.month if year == today.year else 12)
    else:
        # Beim Jahr ohne Bedeutung - still ignorieren statt 422, falls ein
        # Client den Monat beim Umschalten einfach mitschickt.
        month = None
    return build_review(db, user, period, year, month, vehicle_id)


@router.get("/charging-curve")
def stats_charging_curve(
    vehicle_id: str | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Mittlere Ladeleistung je 5 % Akkustand ueber alle Ladekurven, AC und DC
    getrennt (charge_curve.soc_profile). Ohne Zeitraumfilter: die Kurve eines
    Fahrzeugs aendert sich nicht mit dem Monat, und jede Ladung mehr macht sie
    belastbarer."""
    from ..charge_curve import soc_profile

    return soc_profile(db, user.id, vehicle_id)
