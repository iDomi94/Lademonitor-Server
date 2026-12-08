import re
from datetime import date, datetime

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import (
    ChargingType,
    FeeInterval,
    ReviewDigestFrequency,
    SessionSource,
    SmtpSecurity,
    SyncEntityType,
    TemperatureSource,
    TireKind,
    WebdavBackupFrequency,
)

# Absichtlich nachsichtig: die Adresse soll wie eine Adresse aussehen, mehr
# nicht. Eine strenge RFC-5322-Pruefung braeuchte `email-validator` als
# zusaetzliche Abhaengigkeit und wuerde trotzdem nicht beantworten, ob das
# Postfach existiert - das klaert erst die Bestaetigungsmail.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean_email(value: str | None) -> str | None:
    """Leer -> None (Adresse entfernen), sonst getrimmt und validiert.
    Gross-/Kleinschreibung bleibt erhalten, verglichen wird ueber lower()
    (siehe den Unique-Index in database.py)."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if not _EMAIL_RE.match(value):
        raise ValueError("Keine gültige E-Mail-Adresse")
    return value


# ---------- Auth ----------

class RegisterRequest(BaseModel):
    username: str
    password: str
    # Optional - ein Konto laesst sich weiterhin ganz ohne Adresse anlegen,
    # dann eben ohne "Passwort vergessen" und ohne Benachrichtigungen.
    email: str | None = None

    _v_email = field_validator("email")(lambda cls, v: _clean_email(v))


class LoginRequest(BaseModel):
    # Heisst weiterhin `username`, nimmt aber auch die E-Mail-Adresse an - der
    # Feldname bleibt, damit die iOS-App und der Home-Assistant-Login
    # unveraendert weiterfunktionieren.
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    is_admin: bool
    language: str
    created_at: datetime
    email: str | None = None
    email_verified_at: datetime | None = None
    notify_backup_failed: bool = True
    notify_myskoda_error: bool = True
    notify_monthly_report: bool = False
    notify_new_registration: bool = True
    notify_reminders: bool = True
    notify_yearly_review: bool = True
    review_digest: ReviewDigestFrequency = ReviewDigestFrequency.OFF
    weather_autofill_enabled: bool = False
    weather_api_url: str | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class AccountDeleteRequest(BaseModel):
    current_password: str


class EmailUpdate(BaseModel):
    email: str | None = None
    # Wer die Adresse aendern kann, kann anschliessend das Passwort
    # zuruecksetzen lassen - bei einer kurz unbeaufsichtigten Sitzung ist diese
    # Abfrage die einzige Huerde.
    current_password: str

    _v_email = field_validator("email")(lambda cls, v: _clean_email(v))


class NotificationSettingsUpdate(BaseModel):
    notify_backup_failed: bool
    notify_myskoda_error: bool
    notify_monthly_report: bool
    notify_new_registration: bool
    review_digest: ReviewDigestFrequency
    # Seit v0.33.0. Optional, damit aeltere Clients den Schalter nicht
    # versehentlich zuruecksetzen: fehlt er, bleibt der gespeicherte Wert.
    notify_reminders: bool | None = None
    # Seit v0.36.0, aus demselben Grund optional.
    notify_yearly_review: bool | None = None


class AdminUserUpdate(BaseModel):
    """Admins pflegen fremde Adressen (z.B. nachtragen, Tippfehler
    korrigieren). Bewusst NICHT das Passwort - dafuer gibt es die Einladung
    bzw. den Reset-Link, damit kein Admin ein fremdes Passwort kennt."""
    email: str | None = None

    _v_email = field_validator("email")(lambda cls, v: _clean_email(v))


class AdminUserCreate(BaseModel):
    username: str
    email: str
    is_admin: bool = False

    _v_email = field_validator("email")(lambda cls, v: _clean_email(v))


class PasswordResetRequest(BaseModel):
    # Nutzername ODER E-Mail-Adresse.
    identifier: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str


class TokenOnly(BaseModel):
    token: str


class TokenCheckResult(BaseModel):
    """Zustand eines Links, bevor der Nutzer etwas eintippt - damit die Seite
    "Link abgelaufen" sagen kann, statt das Formular erst nach dem Absenden
    abzulehnen."""
    valid: bool
    # ok | unknown | expired | used
    reason: str
    username: str | None = None
    # password_reset | invite
    purpose: str | None = None


class LoginResponse(BaseModel):
    token: str
    user: UserOut


API_DEBUG_SOURCES = ("myskoda", "bmw", "vw", "renault")


class ApiDebugSourceUpdate(BaseModel):
    source: str

    @field_validator("source")
    @classmethod
    def _validate_source(cls, value: str) -> str:
        if value not in API_DEBUG_SOURCES:
            raise ValueError(f"source must be one of {', '.join(API_DEBUG_SOURCES)}")
        return value


class LanguageUpdate(BaseModel):
    language: str

    @field_validator("language")
    @classmethod
    def _validate_language(cls, value: str) -> str:
        # Bewusst nur hier statt gegen i18n.SUPPORTED_LANGUAGES validiert, um
        # schemas.py nicht von app.i18n abhaengig zu machen - die Liste ist
        # kurz und aendert sich selten.
        if value not in ("de", "en"):
            raise ValueError("Nicht unterstützte Sprache")
        return value


# ---------- Vehicle ----------

# Kauf oder Leasing (siehe models.Vehicle.ownership, vehicle_costs.py).
Ownership = Literal["none", "purchase", "leasing"]


class VehicleOwnershipFields(BaseModel):
    """Kauf-/Leasingangaben. Alle optional; welche gelten, entscheidet
    `ownership`. Datumsangaben wie ueberall als naive datetime, nur das Datum
    zaehlt."""

    purchase_price: float | None = Field(default=None, ge=0)
    purchase_date: datetime | None = None
    first_registration: datetime | None = None
    purchase_odometer_km: int | None = Field(default=None, ge=0)
    depreciation_monthly_override: float | None = Field(default=None, ge=0)
    leasing_rate_monthly: float | None = Field(default=None, ge=0)
    leasing_start: datetime | None = None
    leasing_end: datetime | None = None
    leasing_down_payment: float | None = Field(default=None, ge=0)


# Erstattungsart eines Dienstwagens (siehe models.Vehicle, reimbursement.py).
ReimbursementMode = Literal["flat", "actual"]


class VehicleReimbursementFields(BaseModel):
    """Kopf des Erstattungsberichts - optional, per null leerbar."""

    employee_name: str | None = None
    employee_number: str | None = None
    license_plate: str | None = None


class VehicleBase(VehicleOwnershipFields, VehicleReimbursementFields):
    external_id: str
    name: str
    brand: str | None = None
    model: str | None = None
    battery_capacity_kwh: float | None = None
    is_active: bool = True
    ownership: Ownership = "none"
    is_company_car: bool = False
    reimbursement_mode: ReimbursementMode = "flat"
    reimbursement_include_fees: bool = False
    reimbursement_monthly_mail: bool = False


class VehicleCreate(VehicleBase):
    pass


class VehicleUpdate(VehicleOwnershipFields, VehicleReimbursementFields):
    name: str | None = None
    brand: str | None = None
    model: str | None = None
    battery_capacity_kwh: float | None = None
    is_active: bool | None = None
    ownership: Ownership | None = None
    # null = unveraendert (siehe routers/vehicles.py::_KEEP_ON_NULL).
    is_company_car: bool | None = None
    reimbursement_mode: ReimbursementMode | None = None
    reimbursement_include_fees: bool | None = None
    reimbursement_monthly_mail: bool | None = None


class VehicleOut(VehicleBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    # Nur lesend, berechnet in vehicle_costs.ownership_info(): geschaetzter
    # heutiger Wert und Wertverlust je Monat laut Restwertkurve (nur bei
    # Kauf), sowie der Monatsbetrag, der tatsaechlich zaehlt (Vorschlag oder
    # ueberschriebener Wert bzw. Leasingrate inkl. Anteil Sonderzahlung).
    estimated_value: float | None = None
    depreciation_suggested_monthly: float | None = None
    ownership_monthly: float | None = None


# ---------- Fahrzeugkosten (siehe models.VehicleCost, vehicle_costs.py) ----------

CostCategory = Literal[
    "insurance", "tax", "maintenance", "repair", "tires",
    "wallbox", "parking", "toll", "cleaning", "thg", "other",
]
CostInterval = Literal["once", "monthly", "yearly"]


class VehicleCostBase(BaseModel):
    vehicle_id: str
    amount: float = Field(ge=0)
    category: CostCategory = "other"
    interval: CostInterval = "once"
    start_date: datetime
    # Nur bei wiederkehrenden: letzter Tag, an dem noch gezahlt wird.
    end_date: datetime | None = None
    odometer_km: int | None = Field(default=None, ge=0)
    # Seit v0.49.0: jede Zahlung auf so viele Monate verteilen (null/1 = nein).
    spread_months: int | None = Field(default=None, ge=1, le=600)
    label: str | None = None
    notes: str | None = None


class VehicleCostCreate(VehicleCostBase):
    pass


class VehicleCostUpdate(BaseModel):
    vehicle_id: str | None = None
    amount: float | None = Field(default=None, ge=0)
    category: CostCategory | None = None
    interval: CostInterval | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    odometer_km: int | None = Field(default=None, ge=0)
    spread_months: int | None = Field(default=None, ge=1, le=600)
    label: str | None = None
    notes: str | None = None


# "thg" (seit v0.50.0) ist eine Gutschrift: `amount` bleibt positiv, gezaehlt
# wird er negativ und ueber das Kalenderjahr verteilt (vehicle_costs.thg_shares).


class VehicleCostOut(VehicleCostBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    # Nur lesend: Summe aller Zahlungen bis heute.
    paid_to_date: float = 0
    # Nur lesend, seit v0.49.0: davon bis heute in die Kosten eingeflossen
    # (bei Verteilung weniger als paid_to_date) und der Monatsanteil.
    spread_to_date: float = 0
    spread_monthly: float | None = None


# ---------- Erstattung Dienstwagen (siehe models.ReimbursementRate, reimbursement.py) ----------


class ReimbursementRateBase(BaseModel):
    vehicle_id: str
    valid_from: datetime
    rate_per_kwh: float = Field(ge=0, le=10)


class ReimbursementRateCreate(ReimbursementRateBase):
    pass


class ReimbursementRateUpdate(BaseModel):
    vehicle_id: str | None = None
    valid_from: datetime | None = None
    rate_per_kwh: float | None = Field(default=None, ge=0, le=10)


class ReimbursementRateOut(ReimbursementRateBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime


# charger = Wallbox/Ladesaeule gemessen, vehicle = im Fahrzeug abgelesen,
# estimated = aus SoC-Hub x Akkukapazitaet geschaetzt.
KwhSource = Literal["charger", "vehicle", "estimated"]


class ReimbursementRowOut(BaseModel):
    session_id: str
    start_time: datetime
    energy_kwh: float | None
    kwh_source: KwhSource
    odometer_km: int | None
    # Satz bzw. tatsaechlicher Preis je kWh, mit dem gerechnet wurde.
    rate_per_kwh: float | None
    # Anteil Grundgebuehr (nur "actual" mit include_fees), im Betrag enthalten.
    fee_share: float = 0
    # None = nicht berechenbar (kein Satz zum Datum bzw. kein Preis).
    amount: float | None


class ReimbursementMonthOut(BaseModel):
    month: str  # "YYYY-MM"
    sessions: int
    energy_kwh: float
    estimated_kwh: float
    amount: float


class ReimbursementReportOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    license_plate: str | None
    employee_name: str | None
    employee_number: str | None
    mode: ReimbursementMode
    include_fees: bool
    date_from: date
    date_to: date
    rows: list[ReimbursementRowOut]
    months: list[ReimbursementMonthOut]
    total_kwh: float
    estimated_kwh: float
    estimated_sessions: int
    # Vorgaenge ohne Betrag (kein Satz bzw. kein Preis) - gezaehlt, nicht
    # still mit 0 verrechnet.
    missing_amount_sessions: int
    total_amount: float


# ---------- Erinnerungen (siehe models.Reminder, reminders.py) ----------

ReminderKind = Literal[
    "hu", "inspection", "brake_fluid", "tire_winter", "tire_summer",
    "insurance", "tax", "thg", "custom",
]
ReminderStatus = Literal["ok", "due_soon", "overdue", "done"]


class ReminderBase(BaseModel):
    vehicle_id: str
    kind: ReminderKind = "custom"
    title: str | None = None
    due_date: datetime | None = None
    due_km: int | None = Field(default=None, ge=0)
    repeat_months: int | None = Field(default=None, ge=1, le=240)
    repeat_km: int | None = Field(default=None, ge=1)
    lead_days: int = Field(default=30, ge=0, le=365)
    lead_km: int = Field(default=1000, ge=0)
    notes: str | None = None
    last_done_date: datetime | None = None
    last_done_km: int | None = Field(default=None, ge=0)


class ReminderCreate(ReminderBase):
    pass


class ReminderUpdate(BaseModel):
    vehicle_id: str | None = None
    kind: ReminderKind | None = None
    title: str | None = None
    due_date: datetime | None = None
    due_km: int | None = Field(default=None, ge=0)
    repeat_months: int | None = Field(default=None, ge=1, le=240)
    repeat_km: int | None = Field(default=None, ge=1)
    lead_days: int | None = Field(default=None, ge=0, le=365)
    lead_km: int | None = Field(default=None, ge=0)
    notes: str | None = None
    last_done_date: datetime | None = None
    last_done_km: int | None = Field(default=None, ge=0)


class ReminderComplete(BaseModel):
    # Standard: heute bzw. der juengste km-Stand aus den Ladevorgaengen.
    done_date: datetime | None = None
    done_km: int | None = Field(default=None, ge=0)


class ReminderOut(ReminderBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    # Nur lesend, berechnet in reminders.evaluate().
    status: ReminderStatus = "ok"
    current_km: int | None = None
    km_remaining: int | None = None
    km_forecast_date: date | None = None
    days_remaining: int | None = None
    next_due_date: date | None = None
    # Kategorie, die "Erledigt" fuer einen Kosteneintrag vorschlaegt.
    cost_category: str | None = None


# ---------- Provider ----------

# Wo die kWh abgelesen werden (siehe models.Provider.energy_meter, battery.py):
# Ladesaeule/Rechnung (inkl. Ladeverluste) oder Anzeige im Fahrzeug.
EnergyMeter = Literal["charger", "vehicle"]

# Wo geladen wird (siehe models.Provider.charging_place).
ChargingPlace = Literal["home", "work", "public"]

class ProviderBase(BaseModel):
    name: str
    last_price_ac_per_kwh: float | None = None
    last_price_dc_per_kwh: float | None = None
    notes: str | None = None
    energy_meter: EnergyMeter = "charger"
    charging_place: ChargingPlace = "public"


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(BaseModel):
    name: str | None = None
    last_price_ac_per_kwh: float | None = None
    last_price_dc_per_kwh: float | None = None
    notes: str | None = None
    energy_meter: EnergyMeter | None = None
    charging_place: ChargingPlace | None = None


class ProviderOut(ProviderBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


# ---------- Grundgebuehren (siehe models.ProviderFee, fees.py) ----------

class ProviderFeeBase(BaseModel):
    provider_id: str
    # Betrag je Periode in EUR. Negativ = Gutschrift (Rabatt, Gutschein,
    # seit v0.56.0).
    amount: float
    interval: FeeInterval = FeeInterval.MONTHLY
    # Nur bei `once` (seit v0.56.0): ganzer Betrag auf die erste Ladung des
    # Anbieters ab `start_date`.
    single_session: bool = False
    # Nur bei `once` (seit v0.56.0): Zeitraum in Monaten ab `start_date`, der
    # Server setzt `end_date` daraus.
    spread_months: int | None = Field(default=None, ge=1, le=120)
    # Nur das Datum zaehlt, eine Uhrzeit wird beim Speichern verworfen (siehe
    # routers/provider_fees.py) - wie bei TireSet.installed_on als naive
    # datetime, weil die Apps nur dieses Format dekodieren.
    start_date: datetime
    # Letzter Tag, an dem die Gebuehr gilt (inklusive). Bei `once` Pflicht,
    # sonst optional (= Kuendigung).
    end_date: datetime | None = None
    label: str | None = None
    notes: str | None = None


class ProviderFeeCreate(ProviderFeeBase):
    pass


class ProviderFeeUpdate(BaseModel):
    provider_id: str | None = None
    amount: float | None = None
    interval: FeeInterval | None = None
    # null = unveraendert (aeltere Apps kennen die Felder nicht).
    single_session: bool | None = None
    # Mitgeschicktes null entfernt die Angabe (wie end_date), fehlt das Feld,
    # bleibt sie stehen.
    spread_months: int | None = Field(default=None, ge=1, le=120)
    start_date: datetime | None = None
    end_date: datetime | None = None
    label: str | None = None
    notes: str | None = None


class ProviderFeeOut(ProviderFeeBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    # Nur lesend: was die Gebuehr bis heute insgesamt gekostet hat (Summe der
    # begonnenen Perioden). Fuer die Anzeige in der Liste.
    charged_to_date: float = 0


# ---------- Reifen ----------

def _clean_dot(value: str | None) -> str | None:
    # Import hier, nicht oben: tires.py zieht consumption/temperature nach,
    # die Schemas sollen davon unabhaengig laden.
    from .tires import parse_dot

    return parse_dot(value)


class TreadInput(BaseModel):
    """Profiltiefe in mm - ein Gesamtwert und/oder vier Einzelwerte.

    Gespeichert wird als `depth_mm` immer die GERINGSTE Angabe; wer nur die
    vier Raeder eintraegt, bekommt deren Minimum.
    """

    depth_mm: float | None = Field(default=None, ge=0, le=20)
    front_left_mm: float | None = Field(default=None, ge=0, le=20)
    front_right_mm: float | None = Field(default=None, ge=0, le=20)
    rear_left_mm: float | None = Field(default=None, ge=0, le=20)
    rear_right_mm: float | None = Field(default=None, ge=0, le=20)

    def wheels(self) -> list[float]:
        return [
            v
            for v in (self.front_left_mm, self.front_right_mm, self.rear_left_mm, self.rear_right_mm)
            if v is not None
        ]

    def minimum(self) -> float | None:
        values = self.wheels() + ([self.depth_mm] if self.depth_mm is not None else [])
        return min(values) if values else None


class TireSetBase(BaseModel):
    vehicle_id: str
    kind: TireKind
    # Montagedatum. Datum ohne Uhrzeit waere sauberer, aber die ganze App
    # rechnet in naiven datetimes (siehe ChargingSession.start_time) - ein
    # zweiter Typ waere nur eine weitere Umrechnungsstelle.
    installed_on: datetime
    # Kilometerstand beim Wechsel - macht die Laufleistung eines Satzes exakt
    # statt sie aus den Fahrten zusammenzuzaehlen (siehe tires.py).
    odometer_km: float | None = None
    # Groesse aller Raeder oder, bei Mischbereifung, die der Vorderachse;
    # `size_rear` bleibt dann fuer die Hinterachse (siehe models.TireSet).
    size: str | None = None
    size_rear: str | None = None
    brand: str | None = None
    model: str | None = None
    notes: str | None = None
    # DOT-Datumscode (Woche+Jahr, "2323") je Achse; siehe models.TireSet.
    dot: str | None = None
    dot_rear: str | None = None

    _v_dot = field_validator("dot", "dot_rear")(lambda cls, v: _clean_dot(v))


class TireSetCreate(TireSetBase):
    # Beim Wechsel gleich mitmessen: `tread` gilt fuer den aufgezogenen Satz,
    # `removed_tread` fuer den abgenommenen (die vorherige Montage an diesem
    # Fahrzeug). Beide landen als Messung mit dem Wechseldatum und dem
    # Kilometerstand des Wechsels.
    tread: TreadInput | None = None
    removed_tread: TreadInput | None = None


class TireSetUpdate(BaseModel):
    kind: TireKind | None = None
    installed_on: datetime | None = None
    odometer_km: float | None = None
    size: str | None = None
    size_rear: str | None = None
    brand: str | None = None
    model: str | None = None
    notes: str | None = None
    dot: str | None = None
    dot_rear: str | None = None

    _v_dot = field_validator("dot", "dot_rear")(lambda cls, v: _clean_dot(v))


class TireSetOut(TireSetBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime

    # Beim Ausliefern nicht erneut pruefen - ein Altwert, der heute nicht mehr
    # durchginge, darf die Liste nicht mit 500 scheitern lassen.
    _v_dot = field_validator("dot", "dot_rear")(lambda cls, v: v)


class TreadMeasurementCreate(TreadInput):
    measured_on: datetime
    odometer_km: float | None = None


class TreadMeasurementUpdate(TreadInput):
    measured_on: datetime | None = None
    odometer_km: float | None = None


class TreadMeasurementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    tire_set_id: str
    measured_on: datetime
    odometer_km: float | None = None
    depth_mm: float
    front_left_mm: float | None = None
    front_right_mm: float | None = None
    rear_left_mm: float | None = None
    rear_right_mm: float | None = None
    created_at: datetime


class TireMountingOut(BaseModel):
    """Eine Montage mit ihrer Laufleistung - die Uebersicht, nicht der Vergleich."""

    tire_set_id: str
    vehicle_id: str
    kind: str
    label: str
    installed_on: datetime
    removed_on: datetime | None = None
    is_current: bool
    days: int
    drives: int
    km: float
    # "odometer" (Differenz der Kilometerstaende beider Wechsel) oder "drives"
    # (Summe der zugeordneten Fahrten). Der erste Weg ist exakt, der zweite
    # laesst die Fahrt ueber den Wechsel hinweg aussen vor - die Anzeige soll
    # das unterscheiden koennen.
    km_source: str
    energy_kwh: float
    avg_consumption_kwh_per_100km: float | None = None
    # Juengste Profilmessung dieser Montage; Status "ok" | "low" | "legal_min"
    # (Schwellen in tires.py).
    tread_depth_mm: float | None = None
    tread_measured_on: datetime | None = None
    tread_status: str | None = None


class TireSetSummaryOut(BaseModel):
    """Ein Satz ueber alle seine Montagen hinweg."""

    key: str
    label: str
    kind: str
    mountings: int
    first_installed_on: datetime
    # Alter seit der ersten Montage UND die Tage, die er wirklich drauf war -
    # Gummi altert auch im Keller, die Laufleistung tut es nicht.
    age_days: int
    days_mounted: int
    drives: int
    km: float
    km_source: str
    energy_kwh: float
    is_current: bool
    avg_consumption_kwh_per_100km: float | None = None
    # Aus der DOT (aeltere Achse): Produktionsdatum, Alter ab da und
    # "ok" | "check" (ab 6 Jahren) | "replace" (ab 10). None ohne DOT.
    produced_on: date | None = None
    production_age_days: int | None = None
    age_status: str | None = None
    tread_depth_mm: float | None = None
    tread_measured_on: datetime | None = None
    tread_status: str | None = None


class TireOverviewOut(BaseModel):
    mountings: list[TireMountingOut] = []
    sets: list[TireSetSummaryOut] = []
    drives_without_set: int = 0
    drives_spanning_change: int = 0


class TireGroupOut(BaseModel):
    key: str
    label: str
    kind: str
    drives: int
    km: float
    avg_consumption_kwh_per_100km: float
    avg_temp_c: float
    min_temp_c: float
    max_temp_c: float
    # Erst diese beiden Werte sind zwischen den Gruppen vergleichbar: der rohe
    # Durchschnitt misst vor allem, bei welchen Temperaturen gefahren wurde.
    adjusted_consumption_kwh_per_100km: float | None = None
    delta_pct_vs_model: float | None = None


class TireComparisonOut(BaseModel):
    by_kind: list[TireGroupOut] = []
    by_set: list[TireGroupOut] = []
    # Temperatur, auf die beide Gruppen umgerechnet wurden.
    reference_temp_c: float | None = None
    model: str | None = None
    r2: float | None = None
    drives_without_set: int = 0
    drives_spanning_change: int = 0
    # Gemeinsamer Temperaturbereich der Arten. Ohne ihn ist die Bereinigung
    # eine Hochrechnung - die Oberflaeche sagt das dann auch.
    overlap_span_c: float | None = None
    overlap_ok: bool = False
    winter_vs_summer_pct: float | None = None


# ---------- ChargingLocation ----------

class LocationBase(BaseModel):
    name: str
    latitude: float
    longitude: float
    radius_m: int = 100
    default_provider_id: str | None = None


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    radius_m: int | None = None
    default_provider_id: str | None = None


class LocationOut(LocationBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


# ---------- ChargingSession ----------

class SessionBase(BaseModel):
    vehicle_id: str
    provider_id: str | None = None
    location_id: str | None = None
    start_time: datetime
    end_time: datetime | None = None
    charging_type: ChargingType | None = None
    soc_start: int | None = None
    soc_end: int | None = None
    energy_kwh: float | None = None
    energy_is_estimated: bool = False
    # Messort der kWh fuer DIESEN Vorgang. Leer = wie der Anbieter. Clients
    # duerfen auch den Anbieterwert selbst schicken - der Server speichert eine
    # Angabe, die dem Anbieter entspricht, als leer (routers/sessions.py), damit
    # eine spaetere Aenderung am Anbieter auf den Vorgang durchschlaegt.
    energy_meter: EnergyMeter | None = None
    # Davon aus dem Netz bezogene kWh (Heimladung mit PV/Hausakku, gemessen
    # von Home Assistant), der Rest von energy_kwh kam von der Sonne bzw. aus
    # dem Hausakku. Leer = unbekannt, nicht "alles aus dem Netz". Der Server
    # kappt den Wert auf energy_kwh (routers/sessions.py::clamp_grid_energy).
    grid_energy_kwh: float | None = Field(default=None, ge=0)
    odometer_km: int | None = None
    # Aussentemperatur in Grad Celsius beim Ladebeginn. Grenzen bewusst weit
    # (-60..60): sie sollen einen vertauschten Wert oder eine Fahrenheit-Angabe
    # abfangen, nicht die Wetterlage bewerten.
    outside_temp_c: float | None = Field(default=None, ge=-60, le=60)
    # Herkunft der Temperatur (siehe models.TemperatureSource). Clients muessen
    # das Feld nicht setzen: wer einen Wert schickt, ohne die Quelle zu nennen,
    # hat ihn von Hand eingetragen - der Server traegt dann MANUAL nach (siehe
    # routers/sessions.py).
    outside_temp_source: TemperatureSource | None = None
    # Durchschnittsgeschwindigkeit seit dem letzten Laden (Bordcomputer),
    # siehe models.ChargingSession und drive_breakdown.py.
    avg_speed_kmh: float | None = Field(default=None, ge=5, le=250)
    price_total: float | None = None
    price_per_kwh: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    # Freitext-Ortsname: entweder automatisch per Offline-Reverse-Geocoding gesetzt
    # (wenn kein bekannter ChargingLocation-Eintrag matcht) oder manuell eingetragen,
    # falls gar keine Koordinaten vorliegen. Wird nach dem Anlegen nie automatisch
    # ueberschrieben, daher bleibt eine manuelle Eingabe stabil.
    geocoded_place: str | None = None
    notes: str | None = None


class SessionCreate(SessionBase):
    pass


class SessionUpdate(BaseModel):
    # Die drei folgenden Felder stehen nur im erweiterten Bearbeiten der
    # Web-UI ("Alle Felder"). Ein Fahrzeugwechsel ist dort fuer falsch
    # zugeordnete automatische Vorgaenge gedacht; `null` bei vehicle_id/source
    # laesst den Wert stehen (beides ist in der DB Pflicht).
    vehicle_id: str | None = None
    source: SessionSource | None = None
    external_session_id: str | None = None
    provider_id: str | None = None
    location_id: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    charging_type: ChargingType | None = None
    soc_start: int | None = None
    soc_end: int | None = None
    energy_kwh: float | None = None
    energy_is_estimated: bool | None = None
    energy_meter: EnergyMeter | None = None
    grid_energy_kwh: float | None = Field(default=None, ge=0)
    odometer_km: int | None = None
    outside_temp_c: float | None = Field(default=None, ge=-60, le=60)
    outside_temp_source: TemperatureSource | None = None
    avg_speed_kmh: float | None = Field(default=None, ge=5, le=250)
    price_total: float | None = None
    price_per_kwh: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    geocoded_place: str | None = None
    notes: str | None = None
    needs_review: bool | None = None


class ConsumptionBreakdownOut(BaseModel):
    """Verbrauch einer Fahrt in kWh/100 km, aufgeteilt (drive_breakdown.py).
    base + speed + temperature + rest = consumption_kwh_per_100km. Roh, nicht
    gerundet - gerundet wird in der Anzeige."""
    model_config = ConfigDict(from_attributes=True)
    base: float
    speed: float
    temperature: float
    rest: float
    reference_speed_kmh: float


class SessionOut(SessionBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source: SessionSource
    needs_review: bool
    external_session_id: str | None = None
    consumption_kwh_per_100km: float | None = None
    consumption_method: str | None = None
    # Umgelegter Anteil an Grundgebuehren des Anbieters (fees.py), nur
    # lesend und - wie der Verbrauch - bei jedem Abruf frisch gerechnet.
    # `price_total` bleibt der an der Saeule bezahlte Betrag; die Kosten des
    # Vorgangs insgesamt sind price_total + fee_share.
    fee_share: float | None = None
    # Tatsaechlich geltender Messort (Ausnahme am Vorgang, sonst Anbieter,
    # sonst Ladesaeule) - damit Clients nicht selbst nachschlagen muessen.
    energy_meter_effective: EnergyMeter = "charger"
    # Aufteilung des Verbrauchs in Basis, Tempo, Temperatur und Rest
    # (drive_breakdown.py), nur lesend. None ohne avg_speed_kmh/Temperatur
    # oder solange das Fahrzeug zu wenige solcher Fahrten hat.
    consumption_breakdown: ConsumptionBreakdownOut | None = None
    # Anzahl Punkte der Ladekurve (charge_curve.py, v0.60.0), None ohne Kurve.
    # Die Punkte selbst liefert GET /api/sessions/{id}/curve.
    curve_point_count: int | None = None
    created_at: datetime
    updated_at: datetime


# ---------- Home Assistant Push (automatischer Ladevorgang) ----------

class AutoSessionPush(BaseModel):
    """Payload, den Home Assistant nach Ladeende per POST schickt."""
    vehicle_external_id: str
    external_session_id: str
    start_time: datetime
    end_time: datetime | None = None
    charging_type: ChargingType | None = None
    soc_start: int | None = None
    soc_end: int | None = None
    odometer_km: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    energy_kwh: float | None = None
    # Aussentemperatur beim Einstecken (siehe models.ChargingSession). Home
    # Assistant merkt sie sich beim `begin_charging_session` und schickt sie
    # beim Ladeende mit - genau wie SoC-Start und Lade-Art, und aus demselben
    # Grund: zum Ladeende hat sich die Temperatur schon geaendert, und die
    # Fahrt DAVOR ist das, was die Verbrauchsanalyse auswertet.
    outside_temp_c: float | None = Field(default=None, ge=-60, le=60)
    # Wo energy_kwh gemessen wurde. Die HA-Integration schickt "charger", wenn
    # sie die kWh aus dem Energiezaehler der Wallbox abgeleitet hat - sonst
    # wuerde ein Heim-Anbieter mit "Fahrzeug" (Wallbox ohne Zaehler, kWh im
    # Auto abgelesen) diese echte Ladesaeulenmessung faelschlich aus der
    # Verlustrechnung werfen. Ohne energy_kwh bedeutungslos und ignoriert.
    energy_meter: EnergyMeter | None = None
    # Heimladung mit PV-Anlage/Hausakku (v0.41.0): Home Assistant misst, wie
    # viel von energy_kwh aus dem Netz kam (Rest: Sonne/Hausakku), und was der
    # Vorgang tatsaechlich gekostet hat - auch bei zeitabhaengigem Tarif.
    # price_total hat Vorrang vor dem Preis-Gedaechtnis des Anbieters
    # (routers/sessions.py::push_auto_session). Beide optional; ein
    # unbrauchbarer Sensorwert verwirft den Push nicht (siehe unten).
    grid_energy_kwh: float | None = Field(default=None, ge=0)
    price_total: float | None = Field(default=None, ge=0)
    # Rueckdatierung des Ladebeginns (v0.58.0, Lademonitor-HA 0.11.0): auch
    # Home Assistant bemerkt das Einstecken erst beim naechsten Abruf der
    # Fahrzeug-Cloud. `soc_before`/`soc_before_time` sind der letzte SoC VOR
    # dem Einstecken aus dem HA-Verlauf, `detected_time` der Moment, in dem HA
    # das Einstecken bemerkt hat (ohne Angabe: start_time). Kommt start_time
    # aus dem Wallbox-Zaehler (`start_time_measured`), bleibt sie stehen und
    # nur der Start-SoC wird nachgerechnet. Siehe
    # charge_detection.backdate_pushed_start().
    soc_before: int | None = None
    soc_before_time: datetime | None = None
    detected_time: datetime | None = None
    start_time_measured: bool = False
    # Ladekurve aus dem HA-Verlauf (v0.60.0, Lademonitor-HA 0.13.0): Punkte
    # `{"t": <ISO mit Zone>, "power_kw": .., "soc": ..}`. Bewusst lose
    # typisiert - charge_curve.normalize() verwirft Unbrauchbares still, eine
    # kaputte Kurve darf den Push nie scheitern lassen.
    curve: list[Any] | None = None

    @field_validator("soc_before", mode="before")
    @classmethod
    def _tolerate_unknown_soc_before(cls, value: object) -> object:
        """Ein unbrauchbarer Wert laesst nur die Korrektur weg, nie den Push."""
        if isinstance(value, bool):
            return None
        if isinstance(value, str):
            try:
                value = float(value.strip())
            except ValueError:
                return None
        if isinstance(value, (int, float)):
            return int(round(value)) if 0 <= value <= 100 else None
        return None

    @field_validator("grid_energy_kwh", "price_total", mode="before")
    @classmethod
    def _tolerate_unknown_measurement(cls, value: object) -> object:
        """Wie bei der Temperatur: 'unknown'/'unavailable'/leer aus einem
        HA-Sensor und ein negativer Wert (Zaehlerreset mitten im Vorgang)
        lassen das Feld weg, statt den ganzen Push per 422 zu verwerfen. Dann
        gilt das Bisherige: Preis vom Anbieter, Netzanteil unbekannt."""
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            try:
                value = float(value)
            except ValueError:
                return None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value < 0:
            return None
        return value

    @field_validator("energy_meter", mode="before")
    @classmethod
    def _tolerate_unknown_meter(cls, value: object) -> object:
        """Ein unbekannter Wert verwirft den Push nicht - dann gilt der Anbieter."""
        if not isinstance(value, str):
            return value
        lower = value.strip().lower()
        return lower if lower in ("charger", "vehicle") else None

    @field_validator("outside_temp_c", mode="before")
    @classmethod
    def _tolerate_unknown_temperature(cls, value: object) -> object:
        """Wie bei der Lade-Art: ein unbrauchbarer Sensorwert ('unknown',
        'unavailable', leerer String - in Home Assistant der Normalfall, wenn
        eine Quelle kurz weg ist) darf den kompletten Push nicht per 422
        verwerfen. Dann lieber ohne Temperatur annehmen."""
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            try:
                return float(value)
            except ValueError:
                return None
        return value

    @field_validator("charging_type", mode="before")
    @classmethod
    def _normalize_charging_type(cls, value: object) -> object:
        """MySkoda-Sensor (sensor.skoda_enyaq_charge_type) liefert kleingeschrieben
        ('ac'/'dc'), das ChargingType-Enum erwartet Großbuchstaben.

        Der Sensor faellt bei Ladeende oft schon auf 'unknown' zurueck, bevor die
        HA-Automation den Push abschickt (Timing, nicht loesbar ohne den Wert beim
        Start zwischenzuspeichern - siehe CLAUDE.md). Ein ungueltiger Wert soll den
        kompletten Push NICHT per 422 ablehnen: lieber ohne Lade-Art annehmen, statt
        den automatischen Import ganz zu verlieren - needs_review faengt das ab."""
        if not isinstance(value, str):
            return value
        upper = value.upper()
        return upper if upper in (t.value for t in ChargingType) else None


class ActiveSessionPush(BaseModel):
    """Home Assistant meldet einen laufenden Ladevorgang (beim Einstecken,
    optional spaeter mit aktuellem SoC). Wiederholte Meldungen fuer dasselbe
    Fahrzeug aktualisieren den Eintrag; der Push am Ladeende raeumt ihn weg.
    Alles ausser dem Fahrzeug ist optional und tolerant wie AutoSessionPush -
    eine Anzeige soll nie an einem 'unknown'-Sensor scheitern."""
    vehicle_external_id: str
    start_time: datetime | None = None
    charging_type: ChargingType | None = None
    soc_start: int | None = None
    soc_current: int | None = None
    energy_kwh: float | None = None
    odometer_km: int | None = None
    outside_temp_c: float | None = None
    # Position beim Einstecken (seit 0.55.0), nur fuer die Preisschaetzung.
    latitude: float | None = None
    longitude: float | None = None

    @field_validator("latitude", "longitude", mode="before")
    @classmethod
    def _tolerate_unknown_coordinate(cls, value: object, info) -> object:
        """'unknown'/leer/ausserhalb des Wertebereichs -> weglassen statt 422."""
        if isinstance(value, str):
            try:
                value = float(value.strip())
            except ValueError:
                return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        limit = 90 if info.field_name == "latitude" else 180
        return value if -limit <= value <= limit else None

    @field_validator(
        "soc_start", "soc_current", "energy_kwh", "odometer_km", "outside_temp_c",
        mode="before",
    )
    @classmethod
    def _tolerate_unknown_number(cls, value: object, info) -> object:
        """'unknown'/leer/unplausibel -> Feld weglassen statt 422."""
        if isinstance(value, str):
            try:
                value = float(value.strip())
            except ValueError:
                return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if info.field_name == "outside_temp_c":
            return value if -60 <= value <= 60 else None
        if value < 0:
            return None
        if info.field_name in ("soc_start", "soc_current"):
            return round(value) if value <= 100 else None
        if info.field_name == "odometer_km":
            return round(value)
        return value

    @field_validator("charging_type", mode="before")
    @classmethod
    def _normalize_charging_type(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        upper = value.upper()
        return upper if upper in (t.value for t in ChargingType) else None


class ActiveSessionOut(BaseModel):
    """Ein laufender Ladevorgang (siehe active_sessions.py). Kein
    ChargingSession-Datensatz, deshalb ohne id - die Clients zeigen ihn nur an."""
    vehicle_id: str
    vehicle_name: str | None = None
    # myskoda | vw_data_act | renault | home_assistant
    source: str
    start_time: datetime | None = None
    charging_type: str | None = None
    soc_start: int | None = None
    # Juengster bekannter SoC (Poller: letzter Bericht, HA: letzte Meldung).
    soc_current: int | None = None
    energy_kwh: float | None = None
    energy_is_estimated: bool = False
    max_power_kw: float | None = None
    odometer_km: int | None = None
    outside_temp_c: float | None = None
    # Lokalzeit des Berichts, aus dem die Werte stammen.
    updated_at: datetime | None = None
    # Rohzustand der Quelle (z.B. CHARGING, CONSERVING), nur Poller.
    charging_state: str | None = None
    # Preisschaetzung (seit 0.55.0, siehe active_sessions.py): Ladeort und
    # Anbieter nur, wenn die Position zu einem Ladeort passt.
    location_name: str | None = None
    provider_name: str | None = None
    price_per_kwh: float | None = None
    price_total: float | None = None
    # provider = letzter Preis des Anbieters am Ladeort,
    # average = Durchschnittspreis, None = keine Schaetzung moeglich.
    price_source: str | None = None


# ---------- Statistik ----------

class MonthlyStat(BaseModel):
    month: str  # "2026-08"
    total_cost: float
    total_kwh: float
    session_count: int
    # Anteil der Grundgebuehren an total_cost (der enthaelt sie bereits).
    total_fees: float = 0
    # Km-gewichteter Monatsdurchschnitt (gleiche Fallback-Kette wie pro
    # Ladevorgang, siehe consumption.py) - None wenn in dem Monat kein
    # Vorgang einen berechenbaren Wert hat
    avg_consumption_kwh_per_100km: float | None = None


class ProviderStat(BaseModel):
    provider_name: str
    total_kwh: float
    # Inklusive Grundgebuehren; der Anteil daran steht in total_fees.
    total_cost: float
    total_fees: float = 0


class GeocodeResult(BaseModel):
    display_name: str
    latitude: float
    longitude: float


class PlaceStat(BaseModel):
    place: ChargingPlace
    session_count: int
    total_kwh: float
    # inkl. Grundgebuehren, wie ueberall in StatsSummary
    total_cost: float
    avg_price_per_kwh: float | None = None


class CostCategoryStat(BaseModel):
    # charging | depreciation | leasing | eine der CostCategory-Kategorien
    category: str
    amount: float


class YearCostStat(BaseModel):
    """Kosten eines Kalenderjahres je Kategorie (Seite "Fahrzeug")."""

    year: int
    total: float
    cost_per_km: float | None = None
    km_driven: int | None = None
    by_category: list[CostCategoryStat]


class VehicleCostSummary(BaseModel):
    """Gesamtkosten des Fahrzeugs im Zeitraum (Dashboard-Abschnitt
    "Gesamtkosten"). Die uebrigen Kennzahlen in StatsSummary bleiben reine
    Ladekosten."""

    charging_cost: float
    other_cost: float
    # Wertverlust bzw. Leasing
    ownership_cost: float
    total_cost: float
    cost_per_km: float | None = None
    # Groesster Posten zuerst
    by_category: list[CostCategoryStat] = []


class StatsSummary(BaseModel):
    total_sessions: int
    total_kwh: float
    # Seit v0.27.0 inklusive Grundgebuehren (fees.py) - ebenso
    # avg_price_per_kwh, price_per_100km, by_provider und monthly.
    total_cost: float
    # Davon Grundgebuehren insgesamt, und davon wiederum der Teil aus
    # Perioden ohne einen einzigen Ladevorgang (an keinem Vorgang sichtbar).
    total_fees: float = 0
    unallocated_fees: float = 0
    avg_price_per_kwh: float | None
    avg_consumption_kwh_per_100km: float | None
    price_per_100km: float | None = None
    # Ab jetzt kWh-gewichtet statt Anteil an der Vorgangs-ANZAHL (siehe
    # CLAUDE.md) - ac_kwh/dc_kwh zusaetzlich fuer absolute Beschriftung
    ac_share_pct: float | None
    dc_share_pct: float | None
    ac_kwh: float = 0
    dc_kwh: float = 0
    # Von der Sonne bzw. aus dem Hausakku geladen (energy_kwh - grid_energy_kwh),
    # nur ueber Vorgaenge mit gemessenem Netzanteil - 0, solange es keine gibt.
    solar_kwh: float = 0
    total_km_driven: int | None = None
    by_provider: list[ProviderStat] = []
    # Zuhause/Arbeit/Unterwegs - leer, solange kein einziger Vorgang im
    # Zeitraum an einem Anbieter "Zuhause" oder "Arbeit" liegt (sonst stuende
    # dort nur "Unterwegs 100 %").
    by_place: list[PlaceStat] = []
    monthly: list[MonthlyStat]
    # None, solange keines der betrachteten Fahrzeuge Kauf/Leasing oder einen
    # Kosteneintrag hat (siehe vehicle_costs.has_cost_data).
    vehicle_costs: VehicleCostSummary | None = None


# ---------- WebDAV-Backup ----------

class WebdavBackupConfigIn(BaseModel):
    enabled: bool = False
    url: str = ""
    username: str | None = None
    # None/leer = Passwort unveraendert lassen (Formular zeigt ein bereits
    # gesetztes Passwort nie im Klartext an, siehe has_password unten)
    password: str | None = None
    frequency: WebdavBackupFrequency = WebdavBackupFrequency.DAILY
    retention_days: int = 30


class WebdavBackupConfigOut(BaseModel):
    enabled: bool
    url: str
    username: str | None
    has_password: bool
    frequency: WebdavBackupFrequency
    retention_days: int
    last_run_at: datetime | None
    last_status: str | None
    last_error: str | None


# ---------- MyŠkoda Public API (automatische Ladeerkennung) ----------

class MySkodaConfigIn(BaseModel):
    enabled: bool = False
    # None/leer = API-Key unveraendert lassen (das Formular zeigt einen bereits
    # gesetzten Key nie im Klartext an, siehe has_api_key unten)
    api_key: str | None = None
    vin: str | None = None
    # Untergrenze 1 Minute (seit 0.60.0, vorher 3): das Kontingent liegt laut
    # `RateLimit-Limit` inzwischen bei 50 Anfragen je Stunde statt 20. Kommazahl,
    # damit 1,25 min (48/h) moeglich ist. Laeuft das Kontingent trotzdem leer,
    # wartet der Poller bis zur Freigabe (myskoda_poller._schedule_next).
    poll_interval_idle_minutes: float = Field(default=20, ge=1, le=1440)
    poll_interval_active_minutes: float = Field(default=5, ge=1, le=1440)
    detect_missed_sessions: bool = True
    missed_session_min_soc_delta: int = Field(default=5, ge=1, le=100)
    # Ladebeginn auf den letzten Abruf davor zurueckdatieren (siehe
    # myskoda_poller.py). 0 = Zeitfenster automatisch aus dem Leerlaufintervall.
    backdate_session_start: bool = True
    backdate_max_gap_minutes: int = Field(default=0, ge=0, le=1440)
    log_enabled: bool = True
    log_raw_payload: bool = True

    @field_validator("vin", "api_key", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class MySkodaConfigOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    enabled: bool
    has_api_key: bool
    vin: str | None
    poll_interval_idle_minutes: float
    poll_interval_active_minutes: float
    detect_missed_sessions: bool
    missed_session_min_soc_delta: int
    backdate_session_start: bool
    backdate_max_gap_minutes: int
    log_enabled: bool
    log_raw_payload: bool

    last_poll_at: datetime | None
    next_poll_at: datetime | None
    last_status: str | None
    last_error: str | None
    last_charging_state: str | None
    last_soc: int | None
    last_captured_at: datetime | None
    api_key_expires_at: datetime | None
    rate_limit_limit: int | None
    rate_limit_remaining: int | None
    rate_limit_resets_at: datetime | None
    # Kuerzestes Intervall, das das Kontingent dauerhaft traegt (Knopf
    # "Maximale Abrufe", v0.60.0) - aus `RateLimit-Limit` (ohne Angabe 50),
    # abzueglich der Reserve und geteilt durch die Fahrzeuge mit demselben
    # API-Key. Andere Programme mit demselben Key kennt der Server nicht.
    max_rate_interval_minutes: float = 1.25
    quota_limit_assumed: int = 50
    quota_shared_vehicles: int = 1

    # Laufender, noch nicht abgeschlossener Ladevorgang (None = keiner offen)
    open_start_time: datetime | None
    open_soc_start: int | None
    open_soc_last: int | None
    open_charging_type: str | None
    open_max_power_kw: float | None
    open_poll_count: int


class MySkodaTestResult(BaseModel):
    ok: bool
    error: str | None = None
    # Geparste Zusammenfassung der Antwort (VehicleSnapshot.summary()) - zeigt
    # in der Web-UI direkt, welche Felder die API fuer dieses Fahrzeug liefert
    summary: dict | None = None
    config: MySkodaConfigOut


class MySkodaLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    level: str
    event: str
    message: str
    charging_state: str | None
    soc_percent: int | None
    charge_power_kw: float | None
    captured_at: datetime | None
    has_payload: bool


# ---------- BMW CarData (Ladehistorie) ----------

class BmwCarDataConfigIn(BaseModel):
    enabled: bool = False
    # None/leer = unveraendert lassen
    client_id: str | None = None
    vin: str | None = None
    # 50 Anfragen je Tag und Konto - stuendlich waeren 24, das ist die
    # sinnvolle Untergrenze
    poll_interval_hours: int = Field(default=4, ge=1, le=48)
    initial_history_days: int = Field(default=30, ge=1, le=365)

    @field_validator("vin", "client_id", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class BmwCarDataConfigOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    enabled: bool
    has_client_id: bool
    vin: str | None
    poll_interval_hours: int
    initial_history_days: int
    connected: bool
    refresh_expires_at: datetime | None
    # Laufende Geraetebestaetigung (None = keine)
    pending_user_code: str | None
    pending_verification_uri: str | None
    pending_expires_at: datetime | None
    pending_interval: int | None

    history_cursor: datetime | None
    last_poll_at: datetime | None
    next_poll_at: datetime | None
    last_status: str | None
    last_error: str | None
    last_imported_count: int | None
    requests_today: int
    requests_left: int


class BmwCarDataAuthResult(BaseModel):
    # pending | connected | expired
    status: str
    config: BmwCarDataConfigOut


class BmwCarDataLogOut(BaseModel):
    id: str
    created_at: datetime
    level: str
    event: str
    message: str
    has_payload: bool


# ---------- VW-Datenportal (EU Data Act) ----------

class VwDataActConfigIn(BaseModel):
    enabled: bool = False
    brand: str = "VOLKSWAGEN_PASSENGER_CARS"
    country: str = Field(default="de", min_length=2, max_length=2)
    language: str = Field(default="de", min_length=2, max_length=2)
    # None/leer = unveraendert lassen (Passwort wird nie zurueckgegeben)
    email: str | None = None
    password: str | None = None
    vin: str | None = None
    # Das Portal liefert hoechstens alle 15 Minuten neue Daten.
    poll_interval_minutes: int = Field(default=15, ge=15, le=240)
    detect_missed_sessions: bool = True
    missed_session_min_soc_delta: int = Field(default=5, ge=1, le=50)
    backdate_session_start: bool = True
    backdate_max_gap_minutes: int = Field(default=0, ge=0, le=720)
    log_enabled: bool = True
    log_raw_payload: bool = True

    @field_validator("email", "vin", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("password", mode="before")
    @classmethod
    def _empty_password(cls, value: object) -> object:
        # Nicht strippen - Leerzeichen koennen zum Passwort gehoeren.
        return value or None if isinstance(value, str) else value

    @field_validator("country", "language", mode="before")
    @classmethod
    def _lower(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class VwDataActConfigOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    enabled: bool
    brand: str
    country: str
    language: str
    email: str | None
    has_password: bool
    vin: str | None
    has_request: bool
    poll_interval_minutes: int
    detect_missed_sessions: bool
    missed_session_min_soc_delta: int
    backdate_session_start: bool
    backdate_max_gap_minutes: int
    log_enabled: bool
    log_raw_payload: bool

    last_poll_at: datetime | None
    next_poll_at: datetime | None
    last_status: str | None
    last_error: str | None
    last_dataset_at: datetime | None
    last_charging_state: str | None
    last_soc: int | None
    open_start_time: datetime | None
    open_soc_start: int | None
    open_soc_last: int | None
    open_energy_kwh: float | None


class VwDataActTestResult(BaseModel):
    ok: bool
    error: str | None
    vehicles: list[str]
    datasets: int | None
    summary: dict | None
    config: VwDataActConfigOut


class VwDataActLogOut(BaseModel):
    id: str
    created_at: datetime
    level: str
    event: str
    message: str
    charging_state: str | None
    soc_percent: int | None
    charge_power_kw: float | None
    captured_at: datetime | None
    has_payload: bool


# ---------- Renault (Renault, Dacia, Alpine) ----------

class RenaultConfigIn(BaseModel):
    enabled: bool = False
    locale: str = "de_DE"
    # None/leer = unveraendert lassen (Passwort wird nie zurueckgegeben)
    email: str | None = None
    password: str | None = None
    vin: str | None = None
    # Normal kostet ein Abruf eine Anfrage, bei 60 je Stunde und Konto
    # (Richtwert aus Home Assistant) bleibt also viel Luft.
    poll_interval_idle_minutes: int = Field(default=15, ge=5, le=240)
    poll_interval_active_minutes: int = Field(default=5, ge=3, le=60)
    detect_missed_sessions: bool = True
    missed_session_min_soc_delta: int = Field(default=5, ge=1, le=50)
    backdate_session_start: bool = True
    backdate_max_gap_minutes: int = Field(default=0, ge=0, le=720)
    log_enabled: bool = True
    log_raw_payload: bool = True

    @field_validator("email", "vin", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("password", mode="before")
    @classmethod
    def _empty_password(cls, value: object) -> object:
        # Nicht strippen - Leerzeichen koennen zum Passwort gehoeren.
        return value or None if isinstance(value, str) else value


class RenaultConfigOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    enabled: bool
    locale: str
    email: str | None
    has_password: bool
    vin: str | None
    connected: bool
    vehicle_model: str | None
    poll_interval_idle_minutes: int
    poll_interval_active_minutes: int
    detect_missed_sessions: bool
    missed_session_min_soc_delta: int
    backdate_session_start: bool
    backdate_max_gap_minutes: int
    log_enabled: bool
    log_raw_payload: bool

    last_poll_at: datetime | None
    next_poll_at: datetime | None
    last_status: str | None
    last_error: str | None
    last_captured_at: datetime | None
    last_charging_state: str | None
    last_soc: int | None
    open_start_time: datetime | None
    open_soc_start: int | None
    open_soc_last: int | None
    open_charging_type: str | None


class RenaultCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)


class RenaultLoginResult(BaseModel):
    # connected | code_sent | failed | expired
    status: str
    email_hint: str | None
    error: str | None
    config: RenaultConfigOut


class RenaultTestResult(BaseModel):
    ok: bool
    error: str | None
    vehicles: list[dict]
    summary: dict | None
    config: RenaultConfigOut


class RenaultLogOut(BaseModel):
    id: str
    created_at: datetime
    level: str
    event: str
    message: str
    charging_state: str | None
    soc_percent: int | None
    charge_power_kw: float | None
    captured_at: datetime | None
    has_payload: bool


# ---------- E-Mail / SMTP ----------

class SmtpConfigIn(BaseModel):
    enabled: bool = False
    host: str = ""
    port: int = Field(default=587, ge=1, le=65535)
    security: SmtpSecurity = SmtpSecurity.STARTTLS
    username: str | None = None
    # None/leer = Passwort unveraendert lassen (das Formular zeigt ein bereits
    # gesetztes Passwort nie im Klartext, siehe has_password unten) - dieselbe
    # Handhabung wie beim WebDAV-Backup.
    password: str | None = None
    from_address: str = ""
    from_name: str = "Lademonitor"
    base_url: str = ""

    @field_validator("from_address")
    @classmethod
    def _validate_from(cls, value: str) -> str:
        value = value.strip()
        if value and not _EMAIL_RE.match(value):
            raise ValueError("Keine gültige Absenderadresse")
        return value

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("Basis-Adresse muss mit http:// oder https:// beginnen")
        return value


class SmtpConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    enabled: bool
    host: str
    port: int
    security: SmtpSecurity
    username: str | None
    from_address: str
    from_name: str
    base_url: str
    last_test_at: datetime | None
    last_status: str | None
    last_error: str | None
    # Das Passwort selbst wird nie zurueckgegeben.
    has_password: bool = False


class SmtpTestRequest(BaseModel):
    # Leer = an die eigene Adresse des angemeldeten Admins.
    to_address: str | None = None

    _v_email = field_validator("to_address")(lambda cls, v: _clean_email(v))


class EmailLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    to_address: str
    subject: str
    kind: str
    status: str
    error: str | None


# ---------- Sync: Grabsteine geloeschter Datensaetze ----------

class DeletedRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    entity_type: SyncEntityType
    entity_id: str
    deleted_at: datetime


class DeletionsOut(BaseModel):
    """Antwort von GET /api/sync/deletions.

    `server_time` ist der Cursor fuer den naechsten Aufruf: die Uhr des Servers
    zum Zeitpunkt der Abfrage, nicht die des Geraets. Sonst wuerde jede Abweichung
    der Geraeteuhr (Zeitzone, Drift, manuelle Umstellung) entweder Grabsteine
    ueberspringen oder sie endlos erneut liefern."""

    server_time: datetime
    deletions: list[DeletedRecordOut]


# ---------- Verbrauch nach Temperatur / Jahreszeit ----------

class TempPointOut(BaseModel):
    """Ein Punkt im Streudiagramm: eine Fahrt mit Temperatur und Verbrauch."""

    session_id: str
    start_time: datetime
    temp_c: float
    consumption_kwh_per_100km: float
    km: float
    consumption_method: str
    season: str


class TempBucketOut(BaseModel):
    from_c: float
    to_c: float
    avg_consumption_kwh_per_100km: float
    session_count: int
    km: float


class SeasonStatOut(BaseModel):
    # winter | spring | summer | autumn
    season: str
    avg_consumption_kwh_per_100km: float
    session_count: int
    km: float


class TempCurveVertexOut(BaseModel):
    temp_c: float
    consumption: float


class TempTrendOut(BaseModel):
    # slope/intercept beschreiben IMMER die einfache Ausgleichsgerade, auch
    # wenn model == "breakpoint" - aeltere Clients zeichnen damit weiter eine
    # plausible Linie. Wer die Kurve kennt, nimmt `curve` als Streckenzug.
    slope: float
    intercept: float
    r2: float
    consumption_at_0c: float
    consumption_at_20c: float
    extra_pct_at_0c: float
    model: str = "linear"
    curve: list[TempCurveVertexOut] = []
    breakpoint_c: float | None = None
    slope_cold: float | None = None
    slope_warm: float | None = None
    at_0c_is_extrapolated: bool = False


class TempRangeRowOut(BaseModel):
    temp_c: int
    # Verbrauch AB AKKU (Ladeverlust herausgerechnet, falls bekannt)
    consumption_kwh_per_100km: float
    # Reichweite 100 -> 0 %
    range_km: int
    # Ausserhalb der gemessenen Fahrten - Hochrechnung, keine Messung
    extrapolated: bool


class TempRangeOut(BaseModel):
    """Reale Reichweite je Temperatur (range_estimate.py)."""

    vehicle_id: str
    capacity_kwh: float
    # Abgezogener Ladeverlust in Prozent; None = unbekannt, nichts abgezogen
    loss_pct: float | None = None
    measured_from_c: float
    measured_to_c: float
    rows: list[TempRangeRowOut]
    # Verbrauch ab Akku je ganzem Grad (-20..40) fuer den Reichweitenrechner
    # der Apps - sie interpolieren und muessen das Kurvenmodell nicht kennen.
    curve: list[TempCurveVertexOut]


class TemperatureStats(BaseModel):
    points: list[TempPointOut]
    buckets: list[TempBucketOut]
    seasons: list[SeasonStatOut]
    # None, wenn zu wenige Punkte oder ein zu schmaler Temperaturbereich
    # vorliegen - siehe temperature.build_trend().
    trend: TempTrendOut | None = None
    # Vorgaenge mit berechenbarem Verbrauch, aber ohne Temperatur. Macht
    # sichtbar, wie vollstaendig die Grundlage ist.
    sessions_without_temp: int = 0
    bucket_width_c: int
    # Nur bei genau einem Fahrzeug mit Akkukapazitaet und belastbarer Kurve.
    range: TempRangeOut | None = None


# ---------- Mehrverbrauch: Tempo und Temperatur (drive_breakdown.py) ----------

class DriveBreakdownModelOut(BaseModel):
    # Verbrauch = base_consumption + aero * v^2
    #   + (base_load_kw + heat_kw_per_k * max(heat_below_c - T, 0)
    #      + cool_kw_per_k * max(T - cool_above_c, 0)) * 100 / v
    base_consumption: float
    aero: float
    base_load_kw: float
    heat_kw_per_k: float
    cool_kw_per_k: float
    heat_below_c: float
    cool_above_c: float
    reference_speed_kmh: float
    drive_count: int
    # Verbrauch bei Bezugstempo im Komfortband ("dein Normal").
    normal_consumption: float


class DriveBreakdownPointOut(BaseModel):
    session_id: str
    start_time: datetime
    speed_kmh: float
    temp_c: float
    km: float
    consumption_kwh_per_100km: float
    base: float
    speed: float
    temperature: float
    rest: float


class DriveBreakdownStats(BaseModel):
    vehicle_id: str | None = None
    # True, wenn mehrere Fahrzeuge in Frage kommen und keins gewaehlt ist -
    # ein Modell gilt immer nur fuer EIN Fahrzeug.
    needs_vehicle: bool = False
    # None, solange es weniger als min_drives Fahrten mit Tempo und
    # Temperatur gibt.
    model: DriveBreakdownModelOut | None = None
    drives: list[DriveBreakdownPointOut] = []
    drives_without_speed: int = 0
    drives_without_temp: int = 0
    min_drives: int


# ---------- Akku-Gesundheit und Ladeverluste (battery.py) ----------

class BatteryPointOut(BaseModel):
    session_id: str
    start_time: datetime
    # AC | DC | unknown
    charging_type: str
    soc_delta: int
    energy_kwh: float
    apparent_capacity_kwh: float
    loss_pct: float | None = None
    energy_meter: EnergyMeter = "charger"


class BatteryLossGroupOut(BaseModel):
    # Lade-Art (AC/DC/unknown) bzw. Anbietername ("" = ohne Anbieter)
    key: str
    session_count: int
    energy_kwh: float
    apparent_capacity_kwh: float
    # Mehrbedarf gegenueber der Nennkapazitaet in Prozent, None ohne sie
    loss_pct: float | None = None


class BatteryHealthPeriodOut(BaseModel):
    period: str
    index_pct: float
    session_count: int


class BatteryExclusionsOut(BaseModel):
    estimated_energy: int
    missing_values: int
    small_soc_delta: int
    implausible: int
    # Im Fahrzeug gemessen: im Akku-Index enthalten, nur nicht bei den Verlusten
    vehicle_measured: int = 0


class BatteryVehicleOut(BaseModel):
    vehicle_id: str
    vehicle_name: str
    nominal_capacity_kwh: float | None = None
    points: list[BatteryPointOut]
    losses_by_type: list[BatteryLossGroupOut]
    losses_by_provider: list[BatteryLossGroupOut]
    # Index 100 = wie zu Beginn der Aufzeichnung, je Quartal (siehe battery.py)
    health_periods: list[BatteryHealthPeriodOut]
    health_latest_index_pct: float | None = None
    health_trend_pct_per_year: float | None = None
    health_baselines: dict[str, float] = {}
    excluded: BatteryExclusionsOut
    min_soc_delta: int


class BatteryStats(BaseModel):
    vehicles: list[BatteryVehicleOut]


# ---------- Aussentemperatur vom Wetterdienst (weather.py) ----------

class WeatherSettingsUpdate(BaseModel):
    """Pro Nutzer, Standard aus - siehe weather.py.

    `api_url` leer/None bedeutet "oeffentlicher Open-Meteo-Dienst". Ein
    eigener Wert zeigt auf eine selbst gehostete Instanz; validiert wird nur
    grob auf http(s), den Rest klaert der erste Abruf.
    """

    enabled: bool
    api_url: str | None = None

    @field_validator("api_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().rstrip("/")
        if not value:
            return None
        if not value.startswith(("http://", "https://")):
            raise ValueError("Adresse muss mit http:// oder https:// beginnen")
        return value


class WeatherSettingsOut(BaseModel):
    enabled: bool
    api_url: str | None = None
    # Der tatsaechlich verwendete Dienst (Vorgabe, wenn api_url leer ist) -
    # damit in den Einstellungen steht, wohin die Koordinaten wirklich gehen.
    effective_api_url: str
    # Nachkommastellen, auf die Koordinaten vor dem Abruf gerundet werden.
    coordinate_precision: int


class BackfillPreviewItem(BaseModel):
    session_id: str
    start_time: datetime
    previous_temp_c: float | None = None
    temp_c: float


class WeatherBackfillResult(BaseModel):
    """Ergebnis eines Nachtrag-Laufs.

    Dieselbe Struktur fuer Probelauf und Ernstfall - nur `written` bleibt beim
    Probelauf 0. So zeigt die Vorschau exakt das, was danach passieren wuerde,
    statt einer Schaetzung.
    """

    dry_run: bool
    considered: int
    already_set: int
    without_coordinates: int
    resolved: int
    unresolved: int
    written: int
    preview: list[BackfillPreviewItem] = []


# ---------- Jahres- und Monatsrueckblick (review.py) ----------

FuelType = Literal["petrol", "diesel"]


class CombustionVehicleIn(BaseModel):
    """Vergleichsfahrzeug - PUT erwartet alle vier Felder."""

    fuel_type: FuelType
    consumption_l_per_100km: float = Field(ge=1, le=30)
    fuel_price_per_l: float = Field(ge=0.5, le=5)
    grid_co2_kg_per_kwh: float = Field(ge=0, le=1.5)


class CombustionVehicleOut(CombustionVehicleIn):
    # false = Standardwerte, noch nie gespeichert.
    configured: bool
    updated_at: datetime | None = None


class ReviewTotals(BaseModel):
    sessions: int
    kwh: float
    # inkl. Grundgebuehr-Anteil und (ohne Fahrzeugfilter) nicht umgelegter
    # Perioden, die im Zeitraum beginnen
    cost: float
    km: float
    avg_price_per_kwh: float | None = None
    price_per_100km: float | None = None
    avg_consumption_kwh_per_100km: float | None = None


class ReviewSavings(BaseModel):
    fuel_type: FuelType
    consumption_l_per_100km: float
    fuel_price_per_l: float
    grid_co2_kg_per_kwh: float
    configured: bool
    fuel_liters: float
    fuel_cost: float
    charging_cost: float
    # darf negativ sein
    saved_eur: float
    co2_combustion_kg: float
    co2_ev_kg: float
    saved_co2_kg: float


class ReviewSessionRecord(BaseModel):
    session_id: str
    start_time: datetime
    value: float
    place: str | None = None
    vehicle_name: str | None = None
    # nur bei longest_distance: der Vorgang, ab dem gezaehlt wurde
    previous_start_time: datetime | None = None


class ReviewRankRecord(BaseModel):
    name: str
    sessions: int
    kwh: float


class ReviewMonthRecord(BaseModel):
    month: int
    value: float


class ReviewRecords(BaseModel):
    cheapest_per_kwh: ReviewSessionRecord | None = None
    most_expensive_per_kwh: ReviewSessionRecord | None = None
    biggest_charge: ReviewSessionRecord | None = None
    coldest: ReviewSessionRecord | None = None
    warmest: ReviewSessionRecord | None = None
    longest_distance: ReviewSessionRecord | None = None
    top_location: ReviewRankRecord | None = None
    top_provider: ReviewRankRecord | None = None
    lowest_consumption_month: ReviewMonthRecord | None = None
    highest_consumption_month: ReviewMonthRecord | None = None


class ReviewSplit(BaseModel):
    ac_kwh: float
    dc_kwh: float
    ac_share_pct: float | None = None
    dc_share_pct: float | None = None
    # wie StatsSummary.by_place - leer ohne einen Vorgang "Zuhause"/"Arbeit"
    by_place: list[PlaceStat] = []


class ReviewMonthRow(BaseModel):
    month: int
    sessions: int
    kwh: float
    cost: float
    avg_consumption_kwh_per_100km: float | None = None


class ReviewOut(BaseModel):
    period: Literal["year", "month"]
    year: int
    month: int | None = None
    start_date: date
    end_date: date
    vehicle_id: str | None = None
    totals: ReviewTotals
    # null, wenn die Vorperiode keinen einzigen Ladevorgang hat
    previous: ReviewTotals | None = None
    # null, wenn totals.km <= 0
    savings: ReviewSavings | None = None
    records: ReviewRecords
    split: ReviewSplit
    # nur bei period=year (immer 12 Zeilen), sonst leer
    monthly: list[ReviewMonthRow] = []
