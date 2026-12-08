import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .crypto import EncryptedFloat, EncryptedString
from .database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


class ChargingType(str, enum.Enum):
    AC = "AC"
    DC = "DC"


class TemperatureSource(str, enum.Enum):
    """Woher die Aussentemperatur eines Ladevorgangs stammt.

    Nicht nur Buchhaltung: ein Wert vom Wetterdienst (WEATHER) ist nicht
    dasselbe wie einer vom Fahrzeugsensor (VEHICLE) - der liest je nach
    Restwaerme, Sonne und Standort gern 1-2 K hoeher. Ohne diese Spalte wuerde
    ein nachtraeglicher Sammel-Nachtrag (weather.py) beide Arten unbemerkt
    vermischen, und der Trend in `temperature.py` bekaeme einen systematischen
    Knick an genau dem Tag, an dem jemand den Knopf gedrueckt hat. Mit ihr
    laesst sich das spaeter trennen.
    """

    VEHICLE = "vehicle"
    MANUAL = "manual"
    # Nur noch Bestandszeilen: bis v0.24.1 holte der Wetterdienst den Wert zum
    # Ladebeginn. Neue Abrufe schreiben ausschliesslich WEATHER_DAILY.
    WEATHER = "weather"
    # Vom Wetterdienst, aber als Mittel der Tagstunden (6-20 Uhr) ueber den
    # Zeitraum seit dem vorherigen Ladevorgang statt zu einem Zeitpunkt - seit
    # v0.24.1 der Normalfall fuer JEDEN geholten Wert. Eigener Wert, weil das eine andere Messgroesse ist als ein
    # Fahrzeugsensor: der misst zwangslaeufig punktuell und kann nicht mitteln,
    # ein Tagesmittel ist dafuer unschaerfer als ein echter Zeitpunkt. Ohne die
    # Unterscheidung wuerden beide Arten in temperature.py unbemerkt vermischt.
    WEATHER_DAILY = "weather_daily"


class SessionSource(str, enum.Enum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"
    IMPORT = "import"


class TireKind(str, enum.Enum):
    """Art eines Reifensatzes.

    Bewusst nur diese drei: die Auswertung (`tires.py`) vergleicht Saetze
    GEGENEINANDER, und dafuer ist die Art nur die Gruppierung. Alles Weitere
    (Marke, Modell, Groesse) steht als Freitext daneben, weil eine Liste
    gepflegter Reifenmodelle in einer selbstgehosteten App niemand aktuell
    haelt.
    """

    SUMMER = "summer"
    WINTER = "winter"
    ALL_SEASON = "all_season"


class FeeInterval(str, enum.Enum):
    """Rhythmus einer Grundgebuehr (siehe ProviderFee und fees.py).

    MONTHLY/YEARLY wiederholen sich ab `start_date` bis `end_date` (oder bis
    heute), ONCE ist genau ein Zeitraum von `start_date` bis `end_date`.
    """

    MONTHLY = "monthly"
    YEARLY = "yearly"
    ONCE = "once"


class WebdavBackupFrequency(str, enum.Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class SmtpSecurity(str, enum.Enum):
    """Wie die Verbindung zum Mailserver abgesichert wird. STARTTLS (Port 587)
    ist bei den meisten Anbietern der Normalfall, SSL/TLS (Port 465) der
    aeltere implizite Weg. NONE existiert nur fuer einen Relay im eigenen
    Netz - ueber das offene Internet gehoert es nicht benutzt."""
    NONE = "none"
    STARTTLS = "starttls"
    SSL = "ssl"


class UserTokenPurpose(str, enum.Enum):
    """Wofuer ein einmaliger, per Mail verschickter Token gilt. Bewusst EINE
    Tabelle mit Verwendungszweck statt drei fast identischer Tabellen -
    Erzeugung, Ablauf, Einloesung und Aufraeumen sind in allen drei Faellen
    derselbe Code."""
    PASSWORD_RESET = "password_reset"
    EMAIL_VERIFY = "email_verify"
    INVITE = "invite"


class ReviewDigestFrequency(str, enum.Enum):
    """Sammelmeldung ueber noch zu pruefende Ladevorgaenge - pro Nutzer
    einstellbar, weil das je nach Fahrprofil taeglich sinnvoll oder laestig
    ist."""
    OFF = "off"
    DAILY = "daily"
    WEEKLY = "weekly"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    # Weder `unique=True` noch `index=True` hier: Eindeutigkeit UND Lookup
    # laufen komplett ueber einen funktionalen Index auf lower(username)
    # (siehe database.py, uq_users_username_lower) - alle Abfragen filtern
    # ohnehin ueber func.lower(), ein zusaetzlicher case-sensitiver Index auf
    # der Rohspalte wuerde nur ungenutzt danebenliegen. Ohne den funktionalen
    # Index waere "Domi" und "domi" als zwei Konten registrierbar, obwohl die
    # Anmeldung Gross-/Kleinschreibung inzwischen ignoriert
    # (_find_user_by_login).
    username: Mapped[str] = mapped_column(String)
    password_hash: Mapped[str] = mapped_column(String)
    # Erster jemals registrierter Nutzer wird automatisch Admin (siehe routers/auth.py)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # UI-Sprache ("de"/"en"), manuell in den Einstellungen gewaehlt (siehe
    # routers/auth.py::set_language) - kein Auto-Erkennen ueber Accept-Language
    # als primaerer Mechanismus. Liegt bewusst direkt am User statt in einer
    # eigenen Settings-Tabelle (die es fuer sowas noch nicht gibt) und wird
    # zusaetzlich in ein Cookie gespiegelt (main.py::_resolve_language), damit
    # auch die noch nicht eingeloggten Login-/Registrieren-Seiten die zuletzt
    # gewaehlte Sprache kennen.
    language: Mapped[str] = mapped_column(String, default="de")

    # Optional - ein Konto funktioniert komplett ohne Adresse, nur eben ohne
    # Mailversand und ohne "Passwort vergessen". Eindeutig ueber einen
    # funktionalen Index auf lower(email) (siehe database.py): ohne den
    # koennten zwei Konten dieselbe Adresse tragen und ein Reset waere nicht
    # mehr eindeutig zuzuordnen.
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    # Gesetzt, sobald der Bestaetigungslink angeklickt wurde. Fuer
    # Benachrichtigungen reicht eine unbestaetigte Adresse; zum ZURUECKSETZEN
    # des Passworts nicht - eine vertippte Adresse wuerde sonst einem Fremden
    # einen gueltigen Token fuer dieses Konto in die Hand geben.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Benachrichtigungen, jeweils pro Nutzer abschaltbar. Standardmaessig an -
    # wer eine Adresse hinterlegt, will in aller Regel genau die Meldungen,
    # die sonst nur beim Aufrufen der Einstellungen sichtbar waeren.
    notify_backup_failed: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_myskoda_error: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_monthly_report: Mapped[bool] = mapped_column(Boolean, default=False)
    # Nur fuer Admins relevant (offene Registrierung, siehe routers/auth.py)
    notify_new_registration: Mapped[bool] = mapped_column(Boolean, default=True)
    # Faellige Erinnerungen (HU, Inspektion, ... siehe reminders.py).
    notify_reminders: Mapped[bool] = mapped_column(Boolean, default=True)
    # Jahresrueckblick (review.py) am 1. Januar fuer das Vorjahr. Standard an,
    # auch fuer Bestandsnutzer - eine Mail im Jahr ist kein Rauschen.
    notify_yearly_review: Mapped[bool] = mapped_column(Boolean, default=True)

    review_digest: Mapped[ReviewDigestFrequency] = mapped_column(
        Enum(ReviewDigestFrequency), default=ReviewDigestFrequency.OFF
    )
    # Merker gegen Doppelversand: der Scheduler laeuft alle 15 Minuten, ohne
    # diese Zeitstempel wuerde derselbe Bericht bis zum naechsten Tageswechsel
    # in jedem Durchlauf erneut rausgehen.
    last_review_digest_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_monthly_report_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Jahr des zuletzt verschickten (oder mangels Ladevorgaengen
    # uebersprungenen) Jahresrueckblicks.
    last_yearly_review_year: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Vergleichsfahrzeug fuer die Ersparnis im Rueckblick (review.py). Global
    # je Nutzer, damit Web, Mail und Apps mit denselben Werten rechnen. Alle
    # NULL = noch nie gespeichert, dann gelten die Standardwerte aus
    # review.COMBUSTION_DEFAULTS (die Antwort sagt das mit configured=false).
    combustion_fuel_type: Mapped[str | None] = mapped_column(String, nullable=True)
    combustion_consumption_l_per_100km: Mapped[float | None] = mapped_column(Float, nullable=True)
    combustion_fuel_price_per_l: Mapped[float | None] = mapped_column(Float, nullable=True)
    combustion_grid_co2_kg_per_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    combustion_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Aussentemperatur automatisch beim Wetterdienst nachschlagen (siehe
    # weather.py). Bewusst pro Nutzer und bewusst mit Standard AUS: dabei
    # verlaesst eine Koordinate den Server, und zwar moeglicherweise die des
    # eigenen Zuhauses. Wer das nicht will, muss dafuer nichts tun.
    weather_autofill_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Leer = oeffentlicher Open-Meteo-Dienst. Wer eine eigene Instanz betreibt
    # (Open-Meteo ist quelloffen), traegt sie hier ein und der Server ruft
    # ueberhaupt nichts Fremdes mehr auf.
    weather_api_url: Mapped[str | None] = mapped_column(String, nullable=True)
    # Zuletzt gewaehlte Quelle auf der Seite "API & Debug" (myskoda/bmw/vw/
    # renault). Auf dem Server statt nur im Browser, damit sie auch in der
    # HA-App und auf einem zweiten Geraet gilt. Leer = erste aktive Quelle
    # (main.py::api_debug_page).
    api_debug_source: Mapped[str | None] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tokens: Mapped[list["AuthToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    onetime_tokens: Mapped[list["UserToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AuthToken(Base):
    """Opake, server-seitig gespeicherte Tokens statt JWT - einfacher zu
    widerrufen (Logout = Zeile loeschen) und ohne Signatur-/Clock-Skew-Themen.
    Laufen bewusst NICHT ab: werden fuer Browser-Cookie-Sessions genauso wie
    fuer die iOS-App und den Home-Assistant-rest_command-Header verwendet -
    letzterer kann nicht interaktiv neu einloggen, ein staendig ablaufendes
    Token wuerde die Automation regelmaessig kaputt machen. Widerruf laeuft
    ausschliesslich ueber Logout bzw. Loeschen des Nutzers durch einen Admin.

    Gespeichert wird seit 2026-09 nur noch der SHA-256-Hash des Tokens, nicht
    mehr der Token selbst: ein Auth-Token IST eine fertige Anmeldung, wer die
    Tabelle lesen konnte, war damit sofort jeder Nutzer. Bewusst SHA-256 und
    NICHT bcrypt wie beim Passwort - der Lookup geht ueber Gleichheit, ein
    gesalzener, absichtlich langsamer Hash koennte gar nicht nachgeschlagen
    werden. Das ist hier auch nicht noetig: der Token ist mit
    `secrets.token_urlsafe(32)` bereits 256 Bit Zufall, da gibt es kein
    Woerterbuch und nichts zu erraten (anders als bei einem menschlichen
    Passwort, das genau deshalb bcrypt braucht)."""
    __tablename__ = "auth_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped["User"] = relationship(back_populates="tokens")


class UserToken(Base):
    """Einmalige, per Mail verschickte Tokens: Passwort zuruecksetzen,
    Adresse bestaetigen, Einladung annehmen (siehe UserTokenPurpose).

    Auch hier nur der Hash, aus demselben Grund wie bei AuthToken - ein
    gueltiger Reset-Token ist so gut wie das Passwort selbst.

    `used_at` statt Loeschen beim Einloesen: ein zweiter Klick auf denselben
    Link soll "Link bereits verwendet" melden koennen statt "ungueltig" -
    das ist der haeufigste Support-Fall ueberhaupt (Mail-Client oeffnet den
    Link beim Vorschauen, Nutzer klickt danach nochmal)."""
    __tablename__ = "user_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[UserTokenPurpose] = mapped_column(Enum(UserTokenPurpose), index=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True)
    # Bei EMAIL_VERIFY die zu bestaetigende Adresse: sie steht bis zur
    # Bestaetigung schon am Nutzer, der Token muss aber wissen, WELCHE Adresse
    # er bestaetigt - sonst wuerde ein alter Link eine inzwischen geaenderte
    # Adresse als geprueft markieren.
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    user: Mapped["User"] = relationship(back_populates="onetime_tokens")


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("user_id", "external_id", name="uq_vehicles_user_external_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    # Nullable, da bestehende Zeilen aus der Zeit vor Multi-User per Migration
    # nachtraeglich dem ersten Nutzer zugeordnet werden (siehe database.py)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # Kurzer, stabiler Schluessel z.B. fuer HA-Automations ("enyaq"), getrennt von der DB-ID.
    # Eindeutig PRO NUTZER (siehe __table_args__), nicht global - zwei Nutzer
    # koennen also beide ein Fahrzeug "enyaq" haben.
    # NICHT verschluesselt (siehe crypto.py) - wird exakt per SQL abgefragt
    # (HA-Push in routers/sessions.py, Dublettencheck in routers/vehicles.py)
    # und ist per __table_args__ eindeutig pro Nutzer; Fernet ist nicht
    # deterministisch (Zufalls-IV), zwei Verschluesselungen desselben Werts
    # ergeben unterschiedlichen Ciphertext - ein SQL-Gleichheitsvergleich UND
    # der DB-Unique-Constraint wuerden beide sang- und klanglos aufhoeren zu
    # funktionieren. Ohne Blind-Index (deterministischer Zweit-Hash als
    # eigene Spalte) nicht sinnvoll verschluesselbar - siehe CLAUDE.md.
    external_id: Mapped[str] = mapped_column(String, index=True)
    # Verschluesselt (siehe crypto.py) - reines Anzeigelabel, keine
    # Unique-Constraint und keine SQL-Filterung darauf (im Gegensatz zu
    # external_id oben).
    name: Mapped[str] = mapped_column(EncryptedString)
    brand: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    battery_capacity_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Kauf oder Leasing (siehe vehicle_costs.py): "none" | "purchase" |
    # "leasing". String statt Enum wie Provider.energy_meter. Die Betraege
    # sind kein personenbezogenes Datum und nicht verschluesselt - die
    # Statistik rechnet damit.
    ownership: Mapped[str] = mapped_column(String, default="none")
    purchase_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    purchase_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Erstzulassung - daraus das Alter beim Kauf. Leer heisst Neuwagen
    # (Erstzulassung = Kaufdatum).
    first_registration: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    purchase_odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Fester Wertverlust je Monat statt des berechneten Vorschlags.
    depreciation_monthly_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    leasing_rate_monthly: Mapped[float | None] = mapped_column(Float, nullable=True)
    leasing_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    leasing_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Anzahlung/Sonderzahlung, gleichmaessig auf die Laufzeit verteilt.
    leasing_down_payment: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Dienstwagen und Erstattungsbericht (siehe reimbursement.py, ab v0.35.0).
    # "flat" = Pauschale je kWh aus ReimbursementRate, "actual" = tatsaechliche
    # Kosten der Heimladungen. String statt Enum wie ownership.
    is_company_car: Mapped[bool] = mapped_column(Boolean, default=False)
    reimbursement_mode: Mapped[str] = mapped_column(String, default="flat")
    # Nur bei "actual": Grundgebuehren-Anteil (fees.py) mit erstatten.
    reimbursement_include_fees: Mapped[bool] = mapped_column(Boolean, default=False)
    # Kopf des Berichts. Verschluesselt (siehe crypto.py) - Name, Personal-
    # nummer und Kennzeichen sind personenbezogen, gefiltert wird nicht danach.
    employee_name: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    employee_number: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    license_plate: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # Monatsmail mit dem Bericht des Vormonats als CSV (Standard aus).
    reimbursement_monthly_mail: Mapped[bool] = mapped_column(Boolean, default=False)
    # Merker "YYYY-MM" des zuletzt verschickten Monats - nur Serverzustand,
    # nicht in der API und nicht im Sync (wie Reminder.notified_stage).
    reimbursement_last_mailed: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    sessions: Mapped[list["ChargingSession"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )
    reimbursement_rates: Mapped[list["ReimbursementRate"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )
    costs: Mapped[list["VehicleCost"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )
    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )
    # Kaskade wie bei den Ladevorgaengen: ohne sie scheitert das Loeschen
    # eines Fahrzeugs an Postgres' Fremdschluessel, sobald ein Reifensatz
    # daran haengt (genau der Fehlertyp aus der Loeschfunktion von 2026-09-09).
    tire_sets: Mapped[list["TireSet"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )


class Provider(Base):
    __tablename__ = "providers"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_providers_user_name"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # NICHT verschluesselt (siehe crypto.py) - eindeutig PRO NUTZER
    # (__table_args__ oben) UND per SQL-Gleichheitsvergleich beim Anlegen auf
    # Dubletten geprueft (routers/providers.py::create_provider). Fernet ist
    # nicht deterministisch, ein Ciphertext-Vergleich wuerde nie treffen und
    # der DB-Unique-Constraint waere wirkungslos - ohne Blind-Index nicht
    # sinnvoll verschluesselbar, siehe CLAUDE.md. Ausserdem eher ein
    # Anbietername ("EnBW") als personenbezogenes Datum.
    name: Mapped[str] = mapped_column(String)
    last_price_ac_per_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_price_dc_per_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Verschluesselt (siehe crypto.py) - Freitext, keine SQL-Filterung darauf.
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # Wo die kWh dieses Anbieters abgelesen werden: "charger" (Ladesaeule/
    # Rechnung, inkl. Ladeverluste) oder "vehicle" (Anzeige im Auto, ohne
    # Verluste). Standard fuer alle seine Ladevorgaenge, siehe
    # ChargingSession.energy_meter und battery.py. String statt Enum, damit
    # ein spaeterer dritter Wert keine ALTER TYPE-Migration braucht.
    energy_meter: Mapped[str] = mapped_column(String, default="charger")
    # Wo geladen wird: "home" (eigene Wallbox), "work" (Arbeitgeber) oder
    # "public" (unterwegs). Trennt im Dashboard Kosten und Preis je kWh nach
    # Ladeort-Art und bestimmt im Tarifrechner der Apps, welche Anbieter als
    # "ohne Tarif" zaehlen. String statt Enum wie energy_meter.
    charging_place: Mapped[str] = mapped_column(String, default="public")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    sessions: Mapped[list["ChargingSession"]] = relationship(back_populates="provider")
    locations: Mapped[list["ChargingLocation"]] = relationship(back_populates="default_provider")
    fees: Mapped[list["ProviderFee"]] = relationship(back_populates="provider")


class ProviderFee(Base):
    """Grundgebuehr bzw. Abo eines Anbieters, z.B. Ionity Powerpass 15 EUR im
    Monat.

    Haengt am ANBIETER, nicht am Ladevorgang: "Anbieter" ist in dieser App,
    wer abrechnet (Karte/Vertrag) - genau daran haengt ein Abo. Wer mit einer
    fremden Karte an einer Ionity-Saeule laedt, zahlt dort keinen
    Powerpass-Anteil.

    Der Anteil pro Ladevorgang wird NICHT gespeichert, sondern bei jedem
    Abruf frisch umgelegt (fees.py) - dieselbe Ueberlegung wie beim Verbrauch
    in consumption.py: kommt ein Ladevorgang in der Periode dazu oder aendert
    sich eine Gebuehr, verschieben sich alle Anteile der Periode mit. In
    `price_total` geschrieben waere ausserdem der echte Saeulenpreis weg und
    das Preis-Gedaechtnis des Anbieters (sync_provider_last_price) wuerde den
    Mischpreis uebernehmen.

    Eine wiederkehrende Gebuehr ist EINE Zeile ("ab 03.05. monatlich 15 EUR"),
    die Perioden erzeugt fees.periods(). Gekuendigt wird ueber `end_date`,
    eine Preisaenderung ist eine zweite Zeile ab dem neuen Datum - dasselbe
    Muster wie bei den Reifensaetzen.
    """

    __tablename__ = "provider_fees"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"), index=True)
    # Betrag JE PERIODE in Euro. Nicht verschluesselt: kein personenbezogenes
    # Datum, und die Statistik rechnet damit.
    # NEGATIV = Gutschrift (Rabatt, Gutschein, seit v0.56.0): wird genauso
    # umgelegt und senkt damit den effektiven Preis. Bewusst ein Vorzeichen
    # statt eines eigenen Feldes - aeltere Apps rechnen so ohne Anpassung
    # richtig mit (sie legen einfach einen negativen Betrag um).
    amount: Mapped[float] = mapped_column(Float)
    interval: Mapped[FeeInterval] = mapped_column(Enum(FeeInterval), default=FeeInterval.MONTHLY)
    # Nur bei `once` (seit v0.56.0): ganzer Betrag auf die ERSTE Ladung des
    # Anbieters ab `start_date` statt auf einen Zeitraum ("5 EUR Gutschein
    # beim naechsten Laden"). `end_date` bleibt dann leer.
    single_session: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Nur bei `once` (seit v0.56.0): Zeitraum in Monaten ab `start_date`.
    # Der Server leitet daraus `end_date` ab, aeltere Apps sehen also einen
    # gewoehnlichen einmaligen Zeitraum; gespeichert, damit das Formular
    # "3 Monate" statt eines Enddatums wieder anzeigt.
    spread_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Erster Tag der ersten Periode und - optional - letzter Tag, an dem die
    # Gebuehr noch gilt (Kuendigung; bei ONCE Pflicht). Beide als naive
    # datetime um Mitternacht statt als Date, aus demselben Grund wie
    # TireSet.installed_on: die ganze App rechnet in naiven datetimes, und die
    # Datums-Decoder beider Apps kennen nur dieses Format.
    start_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Verschluesselt (siehe crypto.py) - Freitext wie Provider.notes.
    label: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    provider: Mapped["Provider"] = relationship(back_populates="fees")


class VehicleCost(Base):
    """Sonstige Kosten eines Fahrzeugs: Versicherung, Steuer, Wartung, ...

    Wie ProviderFee ist ein wiederkehrender Betrag EINE Zeile ("ab 01.01.
    jaehrlich 480 EUR"), die Zahlungstermine erzeugt
    vehicle_costs.occurrences(). Anders als dort ist `once` eine einzelne
    Zahlung am `start_date` (kein Zeitraum), und es wird nichts auf
    Ladevorgaenge umgelegt - die Kosten gehoeren dem Fahrzeug.
    """

    __tablename__ = "vehicle_costs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    # Betrag je Zahlung in EUR.
    amount: Mapped[float] = mapped_column(Float)
    # insurance | tax | maintenance | repair | tires | wallbox | parking |
    # toll | cleaning | thg | other (schemas.CostCategory). String statt Enum.
    # "thg" ist eine Gutschrift (vehicle_costs.CREDIT_CATEGORIES).
    category: Mapped[str] = mapped_column(String, default="other")
    # once | monthly | yearly
    interval: Mapped[str] = mapped_column(String, default="once")
    # Datum der (ersten) Zahlung und - nur bei wiederkehrenden - der letzten
    # Tag, an dem noch gezahlt wird. Naive datetime um Mitternacht wie
    # ProviderFee.start_date.
    start_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Seit v0.49.0: jede Zahlung gleichmaessig auf so viele Monate ab dem
    # Zahltag verteilen (vehicle_costs.spread_shares). NULL/1 = nicht verteilen.
    spread_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Verschluesselt (siehe crypto.py) - Freitext.
    label: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="costs")


class ReimbursementRate(Base):
    """Erstattungssatz je kWh fuer einen Dienstwagen, gueltig ab einem Tag
    (siehe reimbursement.py, ab v0.35.0).

    Ein neuer Jahreswert ist eine zweite Zeile - so veraendert er die
    Vormonate nicht. Vor dem ersten `valid_from` gilt kein Satz.
    """

    __tablename__ = "reimbursement_rates"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    # Naive datetime um Mitternacht wie ProviderFee.start_date.
    valid_from: Mapped[datetime] = mapped_column(DateTime, index=True)
    rate_per_kwh: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="reimbursement_rates")


class Reminder(Base):
    """Erinnerung je Fahrzeug: HU, Inspektion, Reifenwechsel, ... (ab v0.33.0).

    Faellig nach Datum und/oder km-Stand. Der Status (ok / bald faellig /
    ueberfaellig) und die km-Prognose werden bei jedem Abruf frisch
    gerechnet (reminders.py), gespeichert wird nur die naechste Faelligkeit.
    "Erledigt" schreibt sie aus der Wiederholung fort.
    """

    __tablename__ = "reminders"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    # hu | inspection | brake_fluid | tire_winter | tire_summer | insurance |
    # tax | thg | custom (schemas.ReminderKind). String statt Enum.
    kind: Mapped[str] = mapped_column(String, default="custom")
    # Leer = Name der Art in der Sprache des Nutzers. Verschluesselt wie
    # VehicleCost.label (Freitext).
    title: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    due_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    repeat_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    repeat_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lead_days: Mapped[int] = mapped_column(Integer, default=30)
    lead_km: Mapped[int] = mapped_column(Integer, default=1000)
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    last_done_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_done_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Merker gegen Doppelversand (notifications.py): die Stufe, fuer die
    # zuletzt eine Mail rausging ("due_soon" | "overdue"). Wird bei jeder
    # Aenderung der Faelligkeit geleert. Nur Serverzustand, nicht im Sync.
    notified_stage: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="reminders")


class ChargingLocation(Base):
    __tablename__ = "charging_locations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # Verschluesselt (siehe crypto.py) - der schaerfste Fall personenbezogener
    # Daten dieser App ist ein Ladeort mit dem Namen "Zuhause". Keine
    # Unique-Constraint und keine SQL-Filterung darauf (nur order_by, siehe
    # routers/locations.py - sortiert deshalb seit hier in Python), im
    # Gegensatz zu Vehicle.external_id/Provider.name.
    name: Mapped[str] = mapped_column(EncryptedString)
    # Verschluesselt (siehe crypto.py), aus demselben Grund wie name oben.
    latitude: Mapped[float] = mapped_column(EncryptedFloat)
    longitude: Mapped[float] = mapped_column(EncryptedFloat)
    radius_m: Mapped[int] = mapped_column(Integer, default=100)
    default_provider_id: Mapped[str | None] = mapped_column(
        ForeignKey("providers.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    default_provider: Mapped["Provider"] = relationship(back_populates="locations")
    sessions: Mapped[list["ChargingSession"]] = relationship(back_populates="location")


class ChargingSession(Base):
    __tablename__ = "charging_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    # Denormalisiert (waere ueber vehicle.user_id ableitbar) fuer einfache
    # WHERE-Filter in jedem Router, ohne ueberall zu joinen
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"))
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("providers.id"), nullable=True)
    location_id: Mapped[str | None] = mapped_column(
        ForeignKey("charging_locations.id"), nullable=True
    )

    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    charging_type: Mapped[ChargingType | None] = mapped_column(
        Enum(ChargingType), nullable=True
    )

    soc_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    soc_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # energy_kwh: entweder direkt gemessen (manuell/Wallbox) oder aus SoC-Delta berechnet
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    # Ausnahme vom Messort des Anbieters (Provider.energy_meter). NULL heisst
    # "wie der Anbieter" - so wirkt eine spaetere Aenderung am Anbieter auf
    # alle seine Vorgaenge zurueck. Gesetzt ist der Wert nur, wenn er vom
    # Anbieter ABWEICHT (normalisiert in routers/sessions.py).
    energy_meter: Mapped[str | None] = mapped_column(String, nullable=True)
    # Davon aus dem Netz bezogen (kWh), gemessen von Home Assistant bei der
    # Heimladung mit PV-Anlage/Hausakku. Der Rest von energy_kwh kam von der
    # Sonne bzw. aus dem Hausakku. NULL = unbekannt (der Normalfall) - NICHT
    # "alles aus dem Netz", deshalb rechnet niemand einen Sonnenanteil, wo
    # der Wert fehlt. Nie groesser als energy_kwh (siehe
    # routers/sessions.py::clamp_grid_energy).
    grid_energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)

    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Aussentemperatur in Grad Celsius zum Zeitpunkt des Ladebeginns.
    # NICHT verschluesselt (siehe crypto.py): eine Temperatur ist kein
    # personenbezogenes Datum, und die Auswertung (temperature.py) filtert und
    # sortiert per SQL danach - auf einer Fernet-Spalte ginge beides nicht.
    #
    # Warum der Wert BEIM EINSTECKEN gemessen wird und nicht waehrend des
    # Ladens: interessant ist er fuer die Verbrauchsanalyse, und der Verbrauch
    # eines Vorgangs beschreibt die Strecke DAVOR (siehe consumption.py). Der
    # Moment des Einsteckens liegt unmittelbar am Ende dieser Fahrt und ist
    # damit der beste Einzelwert, den man ohne Fahrtaufzeichnung bekommt.
    outside_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Herkunft des Werts daneben - siehe TemperatureSource. NULL, solange
    # keine Temperatur gesetzt ist, und fuer Bestandszeilen aus der Zeit vor
    # dieser Spalte (die sind alle VEHICLE oder MANUAL, nur eben nicht mehr
    # unterscheidbar - geraten wird nichts).
    outside_temp_source: Mapped[TemperatureSource | None] = mapped_column(
        Enum(TemperatureSource), nullable=True
    )

    # Durchschnittsgeschwindigkeit (km/h) seit dem letzten Laden, abgelesen
    # im Bordcomputer ("Seit Laden"). Beschreibt dieselbe Strecke wie der
    # Verbrauch dieses Vorgangs (N-1 bis N) und teilt dessen Mehrverbrauch in
    # Tempo und Temperatur auf (drive_breakdown.py). Keine automatische Quelle
    # liefert sie; nicht verschluesselt (kein personenbezogenes Datum).
    avg_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)

    price_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_per_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Verschluesselt (siehe crypto.py) - GPS-Position eines Ladevorgangs ist
    # genauso personenbezogen wie ein gespeicherter Ladeort.
    latitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    longitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    # Automatisch per Offline-Reverse-Geocoding ermittelter Ortsname, nur gesetzt wenn
    # kein bekannter ChargingLocation-Eintrag zu den Koordinaten passt. Ebenfalls
    # verschluesselt - ein Ortsname wie "Leonberg" waere sonst trotz verschluesselter
    # Koordinaten im Klartext lesbar.
    geocoded_place: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    source: Mapped[SessionSource] = mapped_column(Enum(SessionSource), default=SessionSource.MANUAL)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    external_session_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    # Verschluesselt (siehe crypto.py) - Freitext, oft mit Ortsangaben aus der
    # MyŠkoda-Rueckdatierung oder eigenen Notizen des Nutzers.
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="sessions")
    provider: Mapped["Provider"] = relationship(back_populates="sessions")
    location: Mapped["ChargingLocation"] = relationship(back_populates="sessions")


class ActiveChargeReport(Base):
    """Laufender Ladevorgang, den Home Assistant beim Einstecken meldet.

    Die HA-Integration schickt den fertigen Vorgang erst beim Ladeende
    (`POST /api/sessions/auto`) - bis dahin wuesste der Server nichts davon.
    Diese Zeile haelt nur die Anzeige "laedt gerade" (siehe active_sessions.py)
    und verschwindet mit dem Push am Ende. Hoechstens eine je Fahrzeug.
    Die Poller brauchen sie nicht: deren laufender Vorgang steht ohnehin in den
    `open_*`-Spalten ihrer Konfiguration.
    """
    __tablename__ = "active_charge_reports"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), unique=True, index=True)
    # Naive LOKALZEIT wie ChargingSession.start_time.
    start_time: Mapped[datetime] = mapped_column(DateTime)
    charging_type: Mapped[str | None] = mapped_column(String, nullable=True)
    soc_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    soc_current: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outside_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Position beim Einstecken (seit 0.55.0) - nur fuer die Preisschaetzung
    # ueber den Ladeort. Verschluesselt wie jede andere GPS-Spalte.
    latitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    longitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    # Naive UTC: wann HA zuletzt etwas gemeldet hat (Stand der Anzeige).
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class IdempotencyKey(Base):
    """Merkt sich, welche Zeile eine Anlage-Anfrage mit `Idempotency-Key` erzeugt hat.

    Die Apps speichern offline zuerst lokal und laden spaeter hoch. Geht die
    Antwort auf ein POST verloren (Funkloch), wiederholen sie es beim naechsten
    Sync - ohne diese Tabelle stuende die Zeile dann doppelt da. Schickt ein
    Client denselben Schluessel noch einmal, liefert der Endpunkt die schon
    angelegte Zeile zurueck (siehe idempotency.py). Ist sie inzwischen
    geloescht, wird neu angelegt. Bewusst ohne Ablauf: eine Zeile je angelegtem
    Datensatz, ein paar Dutzend Byte.
    """
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "entity_type", "key", name="uq_idempotency_user_type_key"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    # __tablename__ des angelegten Modells, z.B. "charging_sessions".
    entity_type: Mapped[str] = mapped_column(String)
    key: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DataQualityReview(Base):
    """Ein als geprueft markierter Fund der Datenqualitaets-Karte.

    Je Fund eine Zeile (`check_name` + stabiler `key`, siehe data_quality.py). Die
    Karte zaehlt danach nur noch Funde, deren Schluessel hier fehlt - ein neuer
    Fund derselben Pruefung taucht also wieder auf. Aendert der Nutzer nichts an
    den Daten, bleibt der Schluessel derselbe.
    """
    __tablename__ = "data_quality_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "check_name", "key", name="uq_dq_review_user_check_key"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    check_name: Mapped[str] = mapped_column(String)
    key: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChargingCurve(Base):
    """Ladekurve eines Ladevorgangs: Leistung und Akkustand ueber die Zeit
    (siehe charge_curve.py). Hoechstens eine je Vorgang, geht mit ihm.

    `points` ist JSON `[[UTC-Epochsekunden, kW, SoC], ...]`. Nicht
    verschluesselt: weder Ort noch Person, nur Leistung und Akkustand. Nicht im
    Sync und nicht im Backup.
    """
    __tablename__ = "charging_curves"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("charging_sessions.id", ondelete="CASCADE"), unique=True, index=True
    )
    # home_assistant | myskoda | vwda | renault
    source: Mapped[str] = mapped_column(String)
    points: Mapped[str] = mapped_column(Text)
    point_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DataQualityMerge(Base):
    """Rueckgaengig-Information fuer eine ueber die Datenqualitaets-Karte
    zusammengefuehrte Dublette.

    `kept_before` ist der behaltene Vorgang VOR dem Zusammenfuehren, `dropped`
    der geloeschte - beide als JSON aller Spalten, verschluesselt wie Notizen
    und GPS (sie enthalten beides). Rueckgaengig stellt den behaltenen wieder
    her und legt den geloeschten mit NEUER ID an: die alte steht als Grabstein
    bei den Apps, eine wiederauferstandene ID waere dort Glueckssache.
    """
    __tablename__ = "data_quality_merges"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    kept_id: Mapped[str] = mapped_column(String)
    kept_before: Mapped[str] = mapped_column(EncryptedString)
    dropped: Mapped[str] = mapped_column(EncryptedString)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TireSet(Base):
    """Ein Reifensatz ab seinem Montagedatum.

    **Eine Zeile ist eine MONTAGE, nicht ein physischer Satz.** Wird derselbe
    Satz im Herbst wieder aufgezogen, kommt eine zweite Zeile dazu. Das ist
    bewusst so: die Alternative waere eine zweite Tabelle (Satz + Montagen),
    also ein zweites Formular und eine Auswahlliste fuer einen Vorgang, den
    man zweimal im Jahr macht. Die Auswertung fasst Wiedermontagen ohnehin
    zusammen, indem sie nach `(kind, brand, model, size)` gruppiert - zweimal
    derselbe Satz ist dort ein Eintrag.

    Welcher Satz zu einem Ladevorgang gehoert, entscheidet nicht diese
    Tabelle, sondern `tires.py`: der jeweils letzte Wechsel VOR dem Vorgang.
    Deshalb gibt es kein Enddatum - ein Wechsel beendet den vorherigen Satz.

    Bewusst NICHT Teil von `SyncEntityType`: Reifen gibt es vorerst nur auf
    dem Server und in der Web-Oberflaeche. Einen Grabstein anzulegen wuerde
    den Apps eine Entitaet ankuendigen, die sie gar nicht kennen.
    """

    __tablename__ = "tire_sets"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # Pflicht: ohne Fahrzeug liesse sich ein Satz keinem Ladevorgang zuordnen.
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    kind: Mapped[TireKind] = mapped_column(Enum(TireKind))
    # Montagedatum. Nur ein Datum, keine Uhrzeit - niemand weiss noch, ob der
    # Wechsel vormittags war, und fuer die Zuordnung ganzer Fahrten reicht es.
    installed_on: Mapped[datetime] = mapped_column(DateTime, index=True)
    # Kilometerstand beim Wechsel. Optional, aber die genaueste Quelle fuer
    # die Laufleistung eines Satzes: die Differenz zweier Wechsel enthaelt
    # auch die Fahrt, die ueber den Wechsel hinweg lief und deshalb keinem
    # Satz zugeordnet werden kann (siehe tires.py).
    odometer_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Freitext, alle vier optional - ein Satz ohne Marke ist immer noch ein
    # Satz, und die Auswertung braucht nur `kind` und `installed_on`.
    #
    # `size` ist die Groesse aller vier Raeder ODER, bei Mischbereifung, die
    # der VORDERACHSE; `size_rear` bleibt dann fuer die Hinterachse. Zwei
    # Felder statt eines Freitexts ("vorne X, hinten Y"), weil sonst jeder
    # seine eigene Schreibweise haette und ein spaeterer Vergleich ueber die
    # Groesse daran scheitern wuerde. Gleiche Groesse rundum: nur `size`
    # fuellen - ein Pflichtfeld "hinten" waere bei den allermeisten
    # Fahrzeugen eine Dopplung.
    size: Mapped[str | None] = mapped_column(String, nullable=True)
    size_rear: Mapped[str | None] = mapped_column(String, nullable=True)
    brand: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    # Verschluesselt (siehe crypto.py) - Freitext, keine SQL-Filterung darauf,
    # gleiche Behandlung wie Provider.notes.
    notes: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # DOT-Code: die vier Ziffern am Ende der DOT-Nummer, Produktionswoche und
    # -jahr ("2323" = KW 23/2023). Daraus rechnet tires.py das Reifenalter -
    # Gummi altert auch ungefahren. Wie bei der Groesse ein zweites Feld fuer
    # die Hinterachse, weil die Achsen oft aus verschiedenen Chargen stammen;
    # innerhalb einer Achse genuegt ein Wert (der aeltere zaehlt). Bewusst
    # NICHT Teil von tires._signature(): wer die DOT erst beim zweiten Winter
    # nachtraegt, soll damit keinen neuen Satz erzeugen.
    dot: Mapped[str | None] = mapped_column(String, nullable=True)
    dot_rear: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="tire_sets")
    tread_measurements: Mapped[list["TireTreadMeasurement"]] = relationship(
        back_populates="tire_set", cascade="all, delete-orphan"
    )


class TireTreadMeasurement(Base):
    """Eine Profiltiefen-Messung an einer Montage.

    Haengt an der MONTAGE (TireSet-Zeile), nicht an einem physischen Satz -
    den gibt es als Zeile nicht (siehe TireSet). Die Uebersicht fasst die
    Messungen aller Montagen desselben Satzes zusammen. Typischer Fall: beim
    Wechsel wird der abgenommene Satz gemessen (Messung an der ALTEN Montage,
    Datum = Wechseldatum) und der aufgezogene (Messung an der neuen).

    `depth_mm` ist immer die GERINGSTE gemessene Tiefe - das ist der Wert,
    der fuer Mindestprofil und Austausch zaehlt. Die vier Einzelwerte sind
    optional; sind sie angegeben, ergibt sich `depth_mm` daraus.
    """

    __tablename__ = "tire_tread_measurements"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    tire_set_id: Mapped[str] = mapped_column(ForeignKey("tire_sets.id"), index=True)
    measured_on: Mapped[datetime] = mapped_column(DateTime, index=True)
    odometer_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    depth_mm: Mapped[float] = mapped_column(Float)
    front_left_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    front_right_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    rear_left_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    rear_right_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tire_set: Mapped["TireSet"] = relationship(back_populates="tread_measurements")


class SyncEntityType(str, enum.Enum):
    """Die Entitaeten, die App und Web-UI spiegeln (siehe DeletedRecord)."""

    VEHICLE = "vehicle"
    PROVIDER = "provider"
    LOCATION = "location"
    SESSION = "session"
    # Seit v0.27.0. Aeltere Apps ueberspringen einen unbekannten Typ (siehe
    # SyncService.applyDeletions in beiden Apps), scheitern also nicht daran.
    PROVIDER_FEE = "provider_fee"
    # Seit v0.32.0.
    VEHICLE_COST = "vehicle_cost"
    # Seit v0.33.0.
    REMINDER = "reminder"
    # Seit v0.35.0.
    REIMBURSEMENT_RATE = "reimbursement_rate"


class DeletedRecord(Base):
    """Grabstein ("Tombstone") fuer eine geloeschte Zeile einer der vier
    Kern-Entitaeten.

    Existiert, weil die Apps (iOS/Android) ihren lokalen Spiegel sonst nie
    erfahren, dass ein Datensatz auf dem Server - z.B. ueber die Web-UI oder
    ein zweites Geraet - geloescht wurde. Aus der blossen ABWESENHEIT in einer
    Pull-Antwort darf eine App das nicht schliessen: jede Luecke (Serverfehler,
    unerwartet leere Antwort, abgebrochene Uebertragung) haette sonst stillen,
    unwiderruflichen Datenverlust bedeutet - genau deshalb hatten beide Apps
    das Aufraeumen bewusst abgeschaltet und lebten stattdessen mit
    "Geisterzeilen". Ein Grabstein ist das Gegenteil davon: ein POSITIVES,
    ausdrueckliches Signal "diese ID ist geloescht", das eine unvollstaendige
    Antwort nicht erfinden kann.

    Bewusst ohne Ablauf/Aufraeum-Job: eine Zeile ist ein paar Dutzend Byte, und
    ein Grabstein, der zu frueh verschwindet, bringt die Geisterzeile still
    zurueck (ein Geraet, das laenger als die Aufbewahrungsfrist offline war,
    wuerde die Loeschung nie sehen). Der Bestand waechst nur mit der Anzahl
    tatsaechlicher Loeschungen, nicht mit der Datenmenge.
    """

    __tablename__ = "deleted_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    entity_type: Mapped[SyncEntityType] = mapped_column(Enum(SyncEntityType))
    # Die ID der geloeschten Zeile - bewusst KEIN Fremdschluessel (die Zeile,
    # auf die er zeigen wuerde, ist ja gerade weg).
    entity_id: Mapped[str] = mapped_column(String, index=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class WebdavBackupConfig(Base):
    """Ein Konfigurationssatz pro Nutzer (passend zur Pro-Nutzer-
    Datentrennung im Rest der App - jeder Nutzer sichert nur seine eigenen
    Daten auf sein eigenes WebDAV-Ziel). `url`/`username`/`password` liegen
    optional verschluesselt (siehe crypto.py, `FIELD_ENCRYPTION_KEY`), sonst
    im Klartext - kein Secrets-Vault vorhanden, Postgres ist ohnehin nur via
    localhost im selben Container erreichbar."""
    __tablename__ = "webdav_backup_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Verschluesselt (siehe crypto.py) - Cloud-Adressen wie Nextcloud
    # enthalten oft den eigenen Kontonamen im Pfad
    # (z.B. .../remote.php/dav/files/<username>/...).
    url: Mapped[str] = mapped_column(EncryptedString, default="")
    # Verschluesselt (siehe crypto.py) - Login-Name des WebDAV-Ziels, keine
    # SQL-Filterung darauf.
    username: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # Verschluesselt (siehe crypto.py) - kein API-Zugriff/keine Unique-
    # Constraint darauf, wird nur an httpx fuer den WebDAV-PUT weitergereicht.
    password: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    frequency: Mapped[WebdavBackupFrequency] = mapped_column(
        Enum(WebdavBackupFrequency), default=WebdavBackupFrequency.DAILY
    )
    retention_days: Mapped[int] = mapped_column(Integer, default=30)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Wann zuletzt wegen eines Fehlers eine Mail rausging. Gemeldet wird der
    # Uebergang von "laeuft" nach "kaputt" und danach hoechstens woechentlich
    # eine Erinnerung - taeglich waere bei einem dauerhaft falschen Passwort
    # schlicht Spam, gar nicht mehr zu melden wuerde den Fehler dagegen in
    # Vergessenheit geraten lassen.
    last_failure_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WebdavBackupFile(Base):
    """Protokoll der selbst hochgeladenen Backup-Dateien pro Nutzer, damit
    die Aufbewahrungsfrist durchgesetzt werden kann, ohne bei jedem Lauf ein
    WebDAV-PROPFIND-Verzeichnislisting parsen zu muessen (Server-Antworten
    dafuer unterscheiden sich stark) - wir kennen unsere eigenen Uploads
    bereits aus der DB."""
    __tablename__ = "webdav_backup_files"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class SourceHealthMixin:
    """Merker fuer die Status-Mail bei anhaltenden Abruffehlern
    (notifications._run_stalled_sources, seit v0.56.3). `stalled_since` ist der
    Zeitpunkt, an dem der Scheduler den Fehler zum ersten Mal gesehen hat,
    `stalled_notified_at` verhindert eine zweite Mail fuer dieselbe Stoerung.
    Beides wird geleert, sobald ein Abruf wieder klappt. Nur Serverzustand."""

    stalled_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    stalled_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChargeDetectionStateMixin:
    """Einstellungen und Zustand der Ladeerkennung aus wiederholt abgefragten
    Fahrzeugzustaenden (siehe charge_detection.py) - gemeinsam fuer jede Quelle,
    die nur Zustaende liefert und keine fertigen Ladevorgaenge (MyŠkoda Public
    API, VW-Datenportal). Ein Mixin statt einer eigenen Tabelle, damit jede
    Quelle ihre Zeile behaelt und die Spaltennamen in `myskoda_configs` beim
    Herausloesen unveraendert bleiben konnten. Neu dazugekommen sind nur die
    drei Energie-Spalten (Migration in database.py)."""

    # Nachtraegliche Erkennung: wenn das Fahrzeug zwischen zwei Abfragen
    # geschlafen hat, kann ein kompletter Ladevorgang unbemerkt bleiben und sich
    # nur als SoC-Sprung zeigen. Schwelle bewusst nicht zu klein - Rekuperation
    # auf langer Gefaellestrecke hebt den SoC ebenfalls um ein paar Prozent.
    detect_missed_sessions: Mapped[bool] = mapped_column(Boolean, default=True)
    missed_session_min_soc_delta: Mapped[int] = mapped_column(Integer, default=5)

    # Rueckdatierung des Ladebeginns auf den SoC des letzten Abrufs VOR dem
    # Einstecken - der Teil des Ladevorgangs, den das Abfrageintervall sonst
    # verschluckt (bei DC-Schnellladen zweistellige Prozentpunkte). Warum das
    # zulaessig ist und welche zwei Waechter es begrenzen: ausfuehrlich in
    # charge_detection.py, Abschnitt "Rueckdatierung des Ladebeginns".
    backdate_session_start: Mapped[bool] = mapped_column(Boolean, default=True)
    # 0 = automatisch, dann das Doppelte des Leerlaufintervalls. Bewusst kein
    # fester Default in Minuten: wer selten abfragt, braucht ein groesseres
    # Fenster, sonst greift die Korrektur nie.
    backdate_max_gap_minutes: Mapped[int] = mapped_column(Integer, default=0)

    # Debug-Protokoll der jeweiligen Quelle. Solange unklar ist, wie die API
    # waehrend eines echten Ladevorgangs tatsaechlich antwortet, ist das der
    # einzige Weg, die Erkennung nachtraeglich zu beurteilen.
    log_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    log_raw_payload: Mapped[bool] = mapped_column(Boolean, default=True)

    # --- Zustand des letzten verarbeiteten Berichts ---------------------------
    last_charging_state: Mapped[str | None] = mapped_column(String, nullable=True)
    last_soc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_captured_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Letzter Stand des Energiezaehlers im Fahrzeug, falls die Quelle einen
    # liefert (siehe charge_detection.py, "Gemessene Energie") - Ausgangswert
    # fuer den naechsten Vorgang.
    last_energy_raw_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Kilometerstand aus dem Bericht, der `last_soc` geliefert hat (None, wenn
    # er keinen trug). Daran erkennt charge_detection.energy_based_start(), ob
    # seit dem letzten SoC gefahren wurde (dann ist er als Start zu hoch).
    last_soc_odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Der Energiezaehler ist schon einmal gefallen, zaehlt also je Vorgang
    # (siehe charge_detection.py, "Gemessene Energie"). Dauerhaft, kein
    # Zustand des laufenden Vorgangs.
    energy_counter_per_session: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # --- Laufender, noch nicht abgeschlossener Ladevorgang -------------------
    open_start_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    open_soc_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # SoC direkt VOR dem ersten "steckt"-Abruf. Nur fuer die Diagnose: die
    # Differenz zu open_soc_start ist genau der Teil des Ladevorgangs, den das
    # Polling-Intervall verschluckt hat (bei DC-Schnellladen der relevante
    # Fehler). Landet als Notiz am angelegten Ladevorgang.
    open_soc_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_soc_last: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Kilometerstand, zu dem open_soc_start gemessen wurde.
    open_soc_start_odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_charging_type: Mapped[str | None] = mapped_column(String, nullable=True)
    open_max_power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Aussentemperatur beim Einstecken - aus demselben Grund zwischengespeichert
    # wie soc_start: beim Ladeende ist sie eine andere als die, unter der die
    # Fahrt davor stattfand (siehe ChargingSession.outside_temp_c). Nicht
    # verschluesselt, ebenfalls aus demselben Grund wie dort.
    open_outside_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Verschluesselt (siehe crypto.py) - dieselbe GPS-Position wie
    # ChargingSession.latitude/longitude, nur als Zwischenspeicher fuer den
    # noch laufenden Vorgang (wird 1:1 dorthin kopiert, sobald er
    # abgeschlossen wird, siehe charge_detection.py::create_session()).
    open_latitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    open_longitude: Mapped[float | None] = mapped_column(EncryptedFloat, nullable=True)
    open_poll_count: Mapped[int] = mapped_column(Integer, default=0)
    open_gap_before_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Beim EINSTECKEN erfasst, nicht beim Ausstecken: da steht das Fahrzeug
    # sicher am Ladepunkt, waehrend es beim Ausstecken oft schon wieder faehrt
    open_in_saved_location: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Ladekurve des offenen Vorgangs, je Abruf ein Punkt (charge_curve.py,
    # v0.60.0). JSON wie ChargingCurve.points.
    open_curve: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Aufsummierte Zuwaechse des Energiezaehlers seit dem Einstecken und sein
    # zuletzt gesehener Rohwert (siehe charge_detection.py::_add_energy).
    open_energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_energy_raw_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Davon schon beim ersten Bericht mit steckendem Kabel gezaehlt - dann lief
    # die Ladung bereits (charge_detection.energy_based_start).
    open_energy_first_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Hat die Quelle waehrend des Steckens einmal "laedt" gemeldet? Dann wird
    # der Vorgang auch ohne SoC-Zuwachs/Leistung/Zaehler angelegt.
    open_charging_seen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class MySkodaConfig(SourceHealthMixin, ChargeDetectionStateMixin, Base):
    """Konfiguration UND Zustandsspeicher der automatischen Ladeerkennung ueber
    die MyŠkoda Public API - eine Zeile pro Fahrzeug.

    Zweite, von Home Assistant unabhaengige Quelle fuer `source=AUTOMATIC`-
    Ladevorgaenge; der HA-Push auf `/api/sessions/auto` bleibt unveraendert
    daneben bestehen (siehe myskoda_poller.py).

    `api_key` und `vin` liegen optional verschluesselt (siehe crypto.py,
    `FIELD_ENCRYPTION_KEY`), sonst im Klartext wie die uebrigen Zugangsdaten
    dieser App - kein Secrets-Vault vorhanden, Postgres ist ohnehin nur
    containerlokal erreichbar. `api_key` wird allerdings NICHT in die
    Backup-ZIP exportiert (siehe routers/backup.py), weil die ZIP
    typischerweise auf fremdem Speicher (WebDAV/Nextcloud) landet.

    Die `open_*`-Spalten halten den gerade laufenden, noch nicht abgeschlossenen
    Ladevorgang. Sie liegen bewusst in der DB und nicht im Prozessspeicher:
    ein Container-Neustart mitten im Laden ist der Normalfall (Update, Reboot
    des Hosts) und wuerde sonst den halben Vorgang verlieren.
    """
    __tablename__ = "myskoda_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), unique=True, index=True)

    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Verschluesselt (siehe crypto.py) - keine SQL-Filterung/Unique-Constraint
    # darauf, wird nur an httpx fuer den MyŠkoda-API-Aufruf weitergereicht.
    api_key: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # Verschluesselt (siehe crypto.py) - die Fahrzeug-Identifizierungsnummer
    # ist ein weltweit eindeutiger, ueber Zulassungs-/Versicherungsdaten auf
    # eine Person rueckfuehrbarer Identifikator. Keine SQL-Filterung/Unique-
    # Constraint darauf (der API-Aufruf in myskoda.py bekommt sie direkt vom
    # ORM-Objekt, nicht per Datenbank-Lookup ueber die VIN).
    vin: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    # Adaptives Polling: das Kontingent von 20 Anfragen/Stunde pro API-Key
    # reicht nicht fuer durchgaengig enge Abfragen. Im Leerlauf selten, waehrend
    # eines laufenden Ladevorgangs haeufiger - Standard 20/5 Minuten ergibt
    # 3/h im Leerlauf und 12/h beim Laden, beides mit Reserve.
    # Seit 0.60.0 Kommazahl (ab 1 Minute, z. B. 1,25 bei 50 Abrufen je Stunde).
    poll_interval_idle_minutes: Mapped[float] = mapped_column(Float, default=20)
    poll_interval_active_minutes: Mapped[float] = mapped_column(Float, default=5)

    # --- Zustand des letzten Abrufs (nur lesend fuer die Web-UI) -------------
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_key_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Welche Ablaufwarnung (14/7/1 Tage) schon per Mail rausging - ohne den
    # Merker wuerde der Scheduler die Warnung viertelstuendlich wiederholen.
    # Wird auf NULL zurueckgesetzt, sobald ein neuer API-Key eingetragen wird.
    api_key_expiry_notified_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_resets_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vehicle: Mapped["Vehicle"] = relationship()


class MySkodaLogEntry(Base):
    """Debug-Protokoll der MyŠkoda-Abfragen, pro Fahrzeug.

    Existiert, weil das Antwortverhalten der API waehrend eines echten
    Ladevorgangs noch nicht bekannt ist: welche Zustaende in welcher
    Reihenfolge kommen, wie stark `carCapturedTimestamp` nachlaeuft, ob
    `chargeType` beim Ladeende schon wieder auf OFF steht. Die kleinen
    Zusammenfassungsspalten machen die Tabelle in der Web-UI ohne Aufklappen
    lesbar, `payload` haelt optional die komplette Rohantwort.

    Wird pro Fahrzeug auf LOG_MAX_ENTRIES Zeilen begrenzt (siehe
    myskoda_poller.py), damit ein dauerhaft laufender Poller die DB nicht
    unbegrenzt fuellt.
    """
    __tablename__ = "myskoda_log_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    # info | warning | error
    level: Mapped[str] = mapped_column(String, default="info")
    # Maschinenlesbarer Anlass, z.B. poll | session_started | session_finished |
    # session_discarded | missed_session | charging_error | api_error | rate_limit | test
    event: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)

    charging_state: Mapped[str | None] = mapped_column(String, nullable=True)
    soc_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    charge_power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Verschluesselt (siehe crypto.py) - komplette Rohantwort als JSON-Text,
    # nur wenn log_raw_payload aktiv ist (Standard: an). Enthaelt praktisch
    # alles, was die MyŠkoda-API ueber das Fahrzeug preisgibt (GPS-Position,
    # VIN, SoC, Ladeleistung) - bei bis zu LOG_MAX_ENTRIES Zeilen pro Fahrzeug
    # der mit Abstand groesste zusammenhaengende Bestand personenbezogener
    # Rohdaten in dieser App.
    payload: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)


class BmwCarDataConfig(SourceHealthMixin, Base):
    """Konfiguration UND Anmeldezustand der Ladehistorie ueber BMW CarData -
    eine Zeile pro Fahrzeug (siehe bmw_cardata.py, bmw_cardata_poller.py).

    Anders als bei MySkodaConfig gibt es keinen "laufenden Vorgang": BMW
    liefert nur abgeschlossene Ladevorgaenge, die Zeile haelt deshalb neben
    der Anmeldung nur einen Cursor (`history_cursor`), ab dem die Historie
    beim naechsten Abruf gelesen wird.

    Verschluesselt (siehe crypto.py) sind die FIN aus demselben Grund wie bei
    MySkodaConfig.vin, sowie Client-ID, beide Tokens und die Daten des
    laufenden Geraetecode-Flows - zusammen ergeben sie einen lesenden Zugang
    zum BMW-Konto. Nichts davon geht in die Backup-ZIP.
    """
    __tablename__ = "bmw_cardata_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), unique=True, index=True)

    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    client_id: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    vin: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    # Das Tageskontingent von 50 Anfragen (pro Konto, nicht pro Fahrzeug)
    # bestimmt die Untergrenze; Standard 4 h = 6 Abrufe am Tag.
    poll_interval_hours: Mapped[int] = mapped_column(Integer, default=4)
    # So weit reicht der allererste Abruf zurueck (danach ab dem Cursor).
    initial_history_days: Mapped[int] = mapped_column(Integer, default=30)

    # --- Anmeldung ----------------------------------------------------------
    access_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    refresh_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Laufender Device Code Flow (nur zwischen "Mit BMW verbinden" und der
    # Bestaetigung im Browser gefuellt).
    pending_device_code: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    pending_code_verifier: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    pending_user_code: Mapped[str | None] = mapped_column(String, nullable=True)
    pending_verification_uri: Mapped[str | None] = mapped_column(String, nullable=True)
    pending_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    pending_interval: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Abrufzustand --------------------------------------------------------
    # Naives UTC: ab hier wird die Historie beim naechsten Abruf gelesen.
    history_cursor: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_imported_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Eigene Buchfuehrung ueber das Tageskontingent ("YYYY-MM-DD" in UTC) -
    # die API liefert keine Restanfragen im Header.
    requests_day: Mapped[str | None] = mapped_column(String, nullable=True)
    requests_today: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vehicle: Mapped["Vehicle"] = relationship()


class BmwCarDataLogEntry(Base):
    """Protokoll der CarData-Abrufe pro Fahrzeug, schlanker als das
    MyŠkoda-Protokoll: jeder Abruf liefert fertige Ladevorgaenge, es gibt
    keinen Zwischenzustand zu beobachten. `payload` haelt optional die
    Rohantwort eines Eintrags der Ladehistorie (verschluesselt, enthaelt
    Position und Adresse)."""
    __tablename__ = "bmw_cardata_log_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    # info | warning | error
    level: Mapped[str] = mapped_column(String, default="info")
    # poll | session_created | session_skipped | auth | api_error | rate_limit
    event: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)
    payload: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)


class VwDataActConfig(SourceHealthMixin, ChargeDetectionStateMixin, Base):
    """Konfiguration UND Zustandsspeicher der Ladeerkennung ueber das
    Datenportal des VW-Konzerns nach EU Data Act (siehe vw_data_act.py) - eine
    Zeile pro Fahrzeug. Gilt fuer alle Konzernmarken ausser Porsche.

    Anders als BMW (Geraetecode) braucht das Portal E-Mail und PASSWORT des
    Herstellerkontos. Beides liegt verschluesselt (wenn FIELD_ENCRYPTION_KEY
    gesetzt ist), wird nie zurueckgegeben und landet nicht im Backup.
    """
    __tablename__ = "vw_data_act_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), unique=True, index=True)

    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Schluessel aus vw_data_act.BRANDS, z.B. CUPRA, SKODA. String statt Enum,
    # damit eine weitere Marke keine Migration braucht.
    brand: Mapped[str] = mapped_column(String, default="VOLKSWAGEN_PASSENGER_CARS")
    # Land und Sprache des Kontos - stehen im OIDC-state und im
    # Accept-Language-Header (siehe vw_data_act._accept_language).
    country: Mapped[str] = mapped_column(String, default="de")
    language: Mapped[str] = mapped_column(String, default="de")
    email: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    password: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    vin: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    # Kennung der fortlaufenden Datenanfrage im Portal - wird beim ersten Abruf
    # geholt und erneut, wenn die ZIP-Liste leer oder unbekannt ist (der Nutzer
    # hat die Anfrage neu angelegt).
    identifier: Mapped[str | None] = mapped_column(String, nullable=True)
    # Cursor: das zuletzt verarbeitete ZIP. Verglichen wird ueber createdOn,
    # bei Gleichstand ueber den Namen.
    last_dataset_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_dataset_created: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_dataset_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    poll_interval_minutes: Mapped[int] = mapped_column(Integer, default=15)
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # ok | auth_error | rate_limited | no_request | error
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Aufeinanderfolgende Fehler - bestimmt die Pause (5/15/30 min).
    error_streak: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vehicle: Mapped["Vehicle"] = relationship()


class VwDataActLogEntry(Base):
    """Protokoll der Abrufe aus dem VW-Datenportal, pro Fahrzeug - gleicher
    Aufbau wie MySkodaLogEntry, `payload` haelt optional den kompletten
    Datensatz (verschluesselt)."""
    __tablename__ = "vw_data_act_log_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    level: Mapped[str] = mapped_column(String, default="info")
    # poll | dataset | session_started | session_finished | session_discarded |
    # session_backdated | missed_session | api_error | rate_limit | test
    event: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)

    charging_state: Mapped[str | None] = mapped_column(String, nullable=True)
    soc_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    charge_power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payload: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)


class RenaultConfig(SourceHealthMixin, ChargeDetectionStateMixin, Base):
    """Konfiguration UND Zustandsspeicher der Ladeerkennung ueber die
    Fahrzeug-API der Renault-Gruppe (Renault, Dacia, Alpine; siehe renault.py)
    - eine Zeile pro Fahrzeug.

    Wie beim VW-Datenportal braucht die API E-Mail und PASSWORT des Kontos.
    Zusaetzlich wird das Login-Token von Gigya gespeichert, damit nicht bei
    jedem Neustart mit dem Passwort angemeldet werden muss (sonst kaeme jedes
    Mal eine Bestaetigung per E-Mail-Code), und die Geraetekennung, die Gigya
    nach einer Bestaetigung wiedererkennt. Alles davon verschluesselt (wenn
    FIELD_ENCRYPTION_KEY gesetzt ist), nie in der Antwort, nicht im Backup.
    """
    __tablename__ = "renault_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), unique=True, index=True)

    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Schluessel aus renault.LOCALES, z.B. de_DE - bestimmt Anmeldedienst,
    # API-Schluessel und den Parameter `country`.
    locale: Mapped[str] = mapped_column(String, default="de_DE")
    email: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    password: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    vin: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)

    # --- Anmeldung ----------------------------------------------------------
    login_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # JSON {"gmid": ..., "ucid": ...}
    device_ids: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    account_id: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    # Modellkennung (z.B. X101VE = ZOE Phase 1, die die Leistung in Watt meldet)
    # und Bezeichnung fuer die Anzeige - kein personenbezogenes Datum.
    model_code: Mapped[str | None] = mapped_column(String, nullable=True)
    model_label: Mapped[str | None] = mapped_column(String, nullable=True)

    # --- Abrufzustand --------------------------------------------------------
    # Wie bei MyŠkoda zwei Takte: ohne Kabel selten, waehrend des Ladens oft.
    # Normal kostet ein Abruf EINE Anfrage (battery-status), siehe
    # renault_poller.py.
    poll_interval_idle_minutes: Mapped[int] = mapped_column(Integer, default=15)
    poll_interval_active_minutes: Mapped[int] = mapped_column(Integer, default=5)
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # ok | auth_error | tfa_required | rate_limited | error
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_streak: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vehicle: Mapped["Vehicle"] = relationship()


class RenaultLogEntry(Base):
    """Protokoll der Abrufe bei Renault, pro Fahrzeug - gleicher Aufbau wie
    MySkodaLogEntry, `payload` haelt optional die Rohantworten
    (verschluesselt, enthalten u.a. die Position)."""
    __tablename__ = "renault_log_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    level: Mapped[str] = mapped_column(String, default="info")
    # poll | session_started | session_finished | session_discarded |
    # session_backdated | missed_session | auth | api_error | rate_limit | test
    event: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)

    charging_state: Mapped[str | None] = mapped_column(String, nullable=True)
    soc_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    charge_power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payload: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)


class SmtpConfig(Base):
    """SMTP-Zugang der GESAMTEN Installation - genau eine Zeile, nur von
    Admins aenderbar.

    Bewusst NICHT pro Nutzer wie WebdavBackupConfig: dort sichert jeder seine
    eigenen Daten auf sein eigenes Ziel, hier verschickt der Server Mails im
    Namen der Anwendung. Entscheidend ist der Passwort-vergessen-Fall - in dem
    Moment ist niemand angemeldet, eine am Nutzer haengende Konfiguration
    waere also gar nicht erreichbar.

    `password` liegt im Klartext, weil es gar nicht anders geht: SMTP-AUTH
    uebertraegt das Passwort selbst, aus einem Hash liesse es sich nicht
    zurueckgewinnen (anders als beim Nutzer-Login, wo nur VERGLICHEN wird).
    Dieselbe Lage wie beim WebDAV-Passwort und beim MyŠkoda-API-Key. Der
    wirksame Schutz ist deshalb nicht Verstecken, sondern den Schaden
    begrenzen: In der Web-UI steht der Hinweis, ein App-spezifisches Passwort
    bzw. ein eigenes Absender-Konto zu verwenden. Ausgegeben wird das Passwort
    ueber die API nie (nur `has_password`), und in die Backup-ZIP kommt es
    ebenso wenig wie der MyŠkoda-Key (siehe routers/backup.py)."""
    __tablename__ = "smtp_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    host: Mapped[str] = mapped_column(String, default="")
    port: Mapped[int] = mapped_column(Integer, default=587)
    security: Mapped[SmtpSecurity] = mapped_column(
        Enum(SmtpSecurity), default=SmtpSecurity.STARTTLS
    )
    username: Mapped[str | None] = mapped_column(String, nullable=True)
    # Verschluesselt (siehe crypto.py) - keine SQL-Filterung/Unique-Constraint
    # darauf, wird nur an smtplib fuer SMTP-AUTH weitergereicht.
    password: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    from_address: Mapped[str] = mapped_column(String, default="")
    from_name: Mapped[str] = mapped_column(String, default="Lademonitor")

    # Absolute Basis-Adresse der Installation, z.B. "https://lade.example.de".
    # MUSS konfiguriert werden und wird bewusst NICHT aus dem Request
    # abgeleitet: der Host-Header kommt vom Client, wer den beim
    # Passwort-vergessen-POST faelscht, laesst dem Opfer eine Mail mit einem
    # Link auf seine eigene Domain zustellen (Host-Header-Poisoning). Ausserdem
    # gibt es bei geplanten Mails (naechtliche Backup-Warnung) ueberhaupt
    # keinen Request, aus dem sich etwas ableiten liesse. Ist das Feld leer,
    # sind alle Funktionen mit Link (Reset, Verifikation, Einladung) aus.
    base_url: Mapped[str] = mapped_column(String, default="")

    last_test_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class EmailLogEntry(Base):
    """Versandprotokoll, nach dem Muster von MySkodaLogEntry und aus demselben
    Grund: ein fehlgeschlagener Versand ist sonst voellig unsichtbar. "Ich habe
    nie eine Mail bekommen" laesst sich ohne das nicht von "der Server hat nie
    eine geschickt" unterscheiden, ohne in die Container-Logs zu steigen.

    Auf LOG_MAX_ENTRIES Zeilen gedeckelt (siehe mailer.py). Der Mailtext wird
    NICHT mitgeschrieben - er enthaelt bei Reset und Einladung den Token."""
    __tablename__ = "email_log_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    # Nullable: die Passwort-vergessen-Anfrage kann auf ein unbekanntes Konto
    # laufen, und Testmails haengen am Admin, nicht am Empfaenger.
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    to_address: Mapped[str] = mapped_column(String)
    subject: Mapped[str] = mapped_column(String)
    # test | password_reset | email_verify | invite | backup_failed |
    # myskoda_error | myskoda_key_expiring | cardata_error | review_digest | monthly_report |
    # new_registration | reminders
    kind: Mapped[str] = mapped_column(String, index=True)
    # sent | failed | skipped
    status: Mapped[str] = mapped_column(String, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
