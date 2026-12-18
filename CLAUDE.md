# Lademonitor – Projektkontext

Selbstgehostete Ladevorgang-Tracking-App für ein E-Auto (Škoda Enyaq via
MySkoda-Integration), inspiriert von Spritmonitor. Läuft komplett selbstgehostet
auf Unraid (Docker), kein Cloud-Dienst.

## Architektur-Entscheidung (wichtig für den Kontext)

Web-UI und iOS-App sind beide Clients gegen dieselbe REST-API, die
**Datenbank liegt zentral auf dem Server** (Unraid) - das bleibt unveraendert.

**Update 2026-08-16 (kippt einen Teil der urspruenglichen Entscheidung):**
Urspruenglich war die iOS-App bewusst **online-only** (kein lokales Speichern,
keine Sync-Schicht), weil der Nutzer ohnehin staendig mit Unraid+HA verbunden
ist und eine Sync-Schicht als unnoetige Komplexitaet galt. Das wurde bewusst
revidiert: die iOS-App bekommt jetzt einen **Local-Only-Modus** (SwiftData,
komplett ohne Server nutzbar) als Alternative zum bisherigen Server-Modus, mit
Moduswahl beim ersten Start statt erzwungenem Login. Grund: Nutzung auch ganz
ohne eigene Server-Infrastruktur ermoeglichen. Details/Architektur siehe
`ios/Lademonitor/CLAUDE.md` (falls vorhanden) bzw. die Local-Only-Implementierung
in `ios/Lademonitor/Repositories/` und `ios/Lademonitor/Models/LocalModels.swift`.
**Nachtrag:** der dort als "geplant" notierte Sync-Service existiert inzwischen
in BEIDEN Apps (`Repositories/SyncService.swift` bzw.
`data/repo/SyncService.kt`) - bidirektional, Push vor Pull in
FK-Reihenfolge, Konfliktregel "lokal dirty gewinnt", und der Wechsel
Local-Only -> Server ist dort kein Sonderfall, sondern der erste normale
Durchlauf (jede neue lokale Zeile startet `isDirty=true`/`serverId=nil`).
Seit v0.22.0 kommen serverseitige Loeschungen ueber Grabsteine mit an - siehe
Abschnitt "Sync: Grabsteine fuer geloeschte Datensaetze".

## Tech-Stack

- **Backend:** FastAPI (Python) + PostgreSQL + SQLAlchemy, Docker auf Unraid
- **Web-UI:** Server-rendered Jinja2, KEIN Chart.js/externe CDN-Libs mehr
  (wurden entfernt, weil Client keinen CDN-Zugriff hatte) - Charts sind
  selbstgebaute SVG-Balkendiagramme in reinem JS
- **iOS-App:** SwiftUI + SwiftData, async/await (eigenes Repo
  [Lademonitor-App](https://github.com/iDomi94/Lademonitor-App)). **Nicht mehr
  "reiner REST-Client"** - seit dem Local-Only-Modus (siehe
  Architektur-Entscheidung oben) liegt ein vollstaendiger lokaler Speicher
  darunter, der Server-Modus synchronisiert bidirektional dagegen
  (`Repositories/SyncService.swift`).
- **Android-App:** Kotlin + Jetpack Compose + Room, 1:1-Portierung der iOS-App
  (eigenes Repo
  [Lademonitor-Android](https://github.com/iDomi94/Lademonitor-Android)) -
  gleiche zwei Modi, gleiche Sync-Logik, gleiche Verbrauchs-Fallback-Kette.
- **Tests:** `backend/tests/` (pytest gegen SQLite-in-memory), CI in
  `.github/workflows/tests.yml`. Siehe eigenen Abschnitt "Tests" weiter unten -
  insbesondere, was dort bewusst NICHT abgedeckt ist.
- **Deployment:** `docker compose up -d --build` im Projekt-Root auf Unraid,
  Compose-Projektname/Stack-Name beim Nutzer: "Lademonitor"

## Projektstruktur

```
backend/app/
  models.py          - SQLAlchemy: Vehicle, Provider, ChargingLocation, ChargingSession,
                          DeletedRecord (Grabsteine, siehe Abschnitt "Sync"),
                          TireSet, TireTreadMeasurement (siehe Abschnitt "Reifensaetze")
                          ProviderFee (siehe Abschnitt "Grundgebuehren"),
                          VehicleCost (siehe Abschnitt "Fahrzeugkosten")
                          Reminder (siehe Abschnitt "Erinnerungen")
                          ReimbursementRate (siehe Abschnitt "Erstattungsbericht Dienstwagen")
                          User.combustion_* (Vergleichsfahrzeug, siehe Abschnitt
                          "Jahres- und Monatsrueckblick")
                          ChargeDetectionStateMixin (Zustand der Ladeerkennung,
                          von MySkodaConfig und VwDataActConfig geteilt)
                          VwDataActConfig/VwDataActLogEntry (siehe Abschnitt
                          "VW-Datenportal nach EU Data Act")
                          RenaultConfig/RenaultLogEntry (siehe Abschnitt "Renault")
  schemas.py          - Pydantic Request/Response-Schemas
  routers/
    vehicles.py, providers.py, locations.py, sessions.py, stats.py, importer.py,
    geocoding.py, backup.py, auth.py, webdav_backup.py, myskoda.py, email.py,
    sync.py, tires.py, provider_fees.py, vehicle_costs.py, reminders.py, reimbursement.py,
    combustion_vehicle.py, bmw_cardata.py, vw_data_act.py, renault.py, data_quality.py
  auth.py            - Passwort-Hashing, Token-Handling, Auth-Dependencies
  sync.py            - record_deletion(): Grabstein fuer eine geloeschte Zeile
  active_sessions.py - Laufende Ladevorgaenge ("laedt gerade") aus Pollern und HA
  data_quality.py    - Datenqualitaets-Karte (siehe Abschnitt "Datenqualitaet")
  charge_curve.py    - Ladekurve je Vorgang und je Akkustand (siehe Abschnitt "Ladekurve")
  session_merge.py   - Mehrere Quellen je Fahrzeug: ergaenzen statt Dublette (siehe Abschnitt
                          "Mehrere Datenquellen je Fahrzeug")
  tires.py           - Reifensaetze, temperaturbereinigter Vergleich
  fees.py            - Grundgebuehren/Abos: Perioden und Umlage nach kWh
  vehicle_costs.py   - Fahrzeugkosten, Wertverlust (Restwertkurve), Leasing
  reminders.py       - Erinnerungen: Status, km-Prognose, naechste Faelligkeit
  reimbursement.py   - Erstattungsbericht Dienstwagen (Heimladungen, CSV)
  review.py          - Jahres- und Monatsrueckblick, Vergleichsfahrzeug
  range_estimate.py  - Reale Reichweite je Temperatur (Verbrauch ab Akku)
  battery.py         - Akku-Index und Ladeverluste (siehe Abschnitt "Akku und Ladeverluste")
  myskoda.py         - Client fuer die offizielle MyŠkoda Public API (sync httpx)
  charge_detection.py - Zustandsmaschine der Ladeerkennung (Einstecken/Ausstecken,
                          Rueckdatierung, Nacherkennung, gemessene Energie) fuer
                          MyŠkoda und VW-Datenportal
  myskoda_poller.py  - MyŠkoda-Abruf, Kontingent, Debug-Log (nutzt charge_detection.py)
  myskoda_import.py  - Abgleich mit dem CSV-Export der MySkoda-App (siehe Abschnitt "MySkoda-Abgleich")
  myskoda_trips.py   - Ø-Geschwindigkeit/km-Stand aus der Fahrtenstatistik der MySkoda-App (ebenda)
  bmw_cardata.py     - Client fuer BMW CarData (Device Code Flow, Ladehistorie)
  bmw_cardata_poller.py - Uebernahme der BMW-Ladehistorie (siehe Abschnitt "BMW CarData")
  vw_data_act.py     - Client fuer das VW-Datenportal (EU Data Act), Datensatz-Auswertung
  vw_data_act_poller.py - ZIP-Abruf und Ladeerkennung ueber das VW-Datenportal
  renault.py         - Client fuer My Renault (Gigya-Login, Kamereon), nach renault-api
  renault_poller.py  - Abruf, Zwei-Faktor-Anmeldung und Ladeerkennung fuer Renault/Dacia
  mailer.py          - SMTP-Versand, Mail-Vorlagen, Versandprotokoll
  notifications.py   - Benachrichtigungen (ereignisgetrieben + zeitgesteuert)
  templates/          - Jinja2 Web-UI (index=Dashboard, sessions, map, tires, settings +
                          die Unterseiten import, settings_backup, settings_api,
                          settings_email; review fuer den Rueckblick;
                          auth_base.html fuer die Seiten ohne
                          Anmeldung; emails/ fuer die Mail-Vorlagen)
  static/style.css, static/filter.js, static/ui.js, static/sw.js,
  static/vendor/leaflet/  - Leaflet 1.9.4 lokal (siehe Abschnitt "Kartenansicht")
backend/tests/       - pytest (siehe Abschnitt "Tests")
```

Die Clients liegen in eigenen Repos, nicht mehr unter `ios/` in diesem Repo:
`Lademonitor-App` (iOS), `Lademonitor-Android`, `Lademonitor-HA` (HACS-
Integration) und `Lademonitor-HA-Addon` (Server als HA-Add-on).

## Datenmodell-Kernpunkte

- **ChargingSession** ist die zentrale Entität: vehicle_id, provider_id,
  location_id (alle FK), start_time, soc_start/soc_end, energy_kwh
  (kann geschätzt sein via `energy_is_estimated`, aus SoC-Delta × Akkukapazität),
  odometer_km, price_total/price_per_kwh, latitude/longitude, source
  (manual/automatic/import), needs_review (Flag für automatisch erkannte,
  noch zu prüfende Einträge)
- **Provider** hat ein "Preis-Gedächtnis": `last_price_ac_per_kwh` /
  `last_price_dc_per_kwh` werden bei jedem Speichern eines Sessions mit
  Preisangabe aktualisiert - beim nächsten Anlegen wird der Preis
  automatisch vorgeschlagen (Web-UI + iOS-App beide implementiert)
- **ChargingLocation** hat lat/lon + Radius + `default_provider_id` -
  Geo-Matching (Haversine-Formel in `routers/locations.py`) ordnet
  automatisch erkannte Sessions einem bekannten Ladeort zu
- **`ChargingSession.geocoded_place`**: Fallback-Ortstext (z.B. "Leonberg,
  Baden-Württemberg"), wird serverseitig per Offline-Reverse-Geocoding
  (`geocode.py`, Package `reverse_geocoder`) gesetzt, wenn Koordinaten
  vorhanden sind, aber **kein** bekannter `ChargingLocation`-Eintrag matcht.
  Bewusst offline/kein externer API-Call, um bei der "kein Cloud-Dienst"-Linie
  zu bleiben - dafür nur Orts-/Stadtebene, keine Adress-/POI-Genauigkeit.
  Web-UI zeigt Priorität: `location.name` > `geocoded_place` > Notiz-Parsing.
- **Adresssuche beim Anlegen von Ladeorten** (`GET /api/geocode/forward`,
  `geocode.py::forward_geocode`): bewusste EINZIGE Ausnahme von der "kein
  Cloud-Dienst"-Linie - ruft die oeffentliche OSM-Nominatim-API auf, weil
  Ladeort-Koordinaten praezise sein muessen (steuern das radius-basierte
  Geo-Matching gegen echte GPS-Punkte) und eine offline Adresssuche eine
  vollstaendige Strassendatenbank braeuchte. Nur bei Nutzeraktion beim
  Anlegen/Bearbeiten eines Ladeorts, nicht im laufenden Betrieb - daher
  unproblematisch bzgl. Nominatims Rate-Limit (max. 1 req/s). Web-UI
  (`settings.html`) zeigt die Kandidaten zur Bestätigung an statt den
  ersten Treffer blind zu übernehmen (Koordinatenfelder bleiben danach
  weiter manuell editierbar).

## Authentifizierung (`auth.py`, `routers/auth.py`)

Ein Mechanismus fuer alle drei Clients (Web-UI, iOS-App, Home-Assistant-
`rest_command`): opake, zufaellige Tokens (`secrets.token_urlsafe(32)`) in
der DB-Tabelle `auth_tokens` (Modell `AuthToken`) statt JWT - einfacher zu
widerrufen (Logout = Zeile loeschen), keine Signatur-/Ablauf-Logik noetig.
**Seit v0.14.0 liegt dort nur noch der SHA-256-Hash** (`token_hash`), nicht
mehr der Token selbst - Begruendung und Migration siehe den E-Mail-Abschnitt
weiter unten. Ein Reset oder eine eigene Passwortaenderung loescht seitdem ALLE
Tokens des Nutzers; HA und iOS muessen sich danach neu anmelden.
Werden ausschliesslich als `Authorization: Bearer <token>`-Header ODER als
httponly-Cookie (`session_token`) akzeptiert (`auth.get_current_user`, per
`dependencies=[Depends(get_current_user)]` auf jeden bestehenden Router in
`main.py` angewendet - nicht einzeln pro Endpunkt, um die Routen selbst
unangetastet zu lassen). Tokens laufen **bewusst nicht ab** - Home Assistant
kann nicht interaktiv neu einloggen, ein ablaufendes Token wuerde die
Automation regelmaessig kaputt machen. Widerruf nur ueber Logout oder
Loeschen des Nutzers durch einen Admin (kaskadiert auf dessen Tokens).

Angemeldet wird mit **Nutzername ODER E-Mail-Adresse** (seit v0.14.0, das
API-Feld heisst der Kompatibilitaet wegen weiterhin `username`).

Registrierung ist bewusst offen (jeder mit der URL kann sich ein Konto
anlegen) - der **erste jemals registrierte Nutzer wird automatisch Admin**
(`routers/auth.py::register`, prueft `User`-Tabelle auf Leerheit). Admins
sehen in den Einstellungen eine Nutzerverwaltung (`GET/DELETE
/api/auth/users`) und koennen Konten loeschen, aber sich nicht selbst
loeschen (Sperre gegen versehentliches Aussperren).

Passwoerter mit `bcrypt` gehasht (kein passlib, direkte Nutzung des
`bcrypt`-Pakets reicht). HTML-Seiten (`main.py::_page`) leiten bei
fehlendem/ungueltigem Cookie zu `/login` um (303), JSON-API-Endpunkte
antworten mit 401 (`auth.get_current_user` wirft `HTTPException`).

**Update 2026-08-24 (Bugfix, gefunden beim ersten echten CA-Test):** Cookie
hatte `secure=True` fest verdrahtet (urspruenglich fuer den eigenen
Nginx-HTTPS-Reverse-Proxy des Nutzers gesetzt) - das brach den Login fuer
JEDEN direkten HTTP-Zugriff (Unraid-CA-Standardfall `http://<ip>:8111`,
Docker, HA-Add-on): der Login-POST antwortete 200 OK, aber der Browser
verwirft ein Secure-Cookie ueber reines HTTP still, also kam nie ein Cookie
an - sah aus wie ein Redirect-Loop zurueck zu `/login` nach augenscheinlich
erfolgreichem Login. Jetzt dynamisch in `routers/auth.py::_is_https()`:
`secure=True` nur wenn `request.url.scheme == "https"` ODER ein
vorgeschalteter Reverse-Proxy `X-Forwarded-Proto: https` sendet (uebliches
Nginx-Verhalten) - damit funktioniert sowohl der direkte HTTP-Zugriff als
auch das eigene HTTPS-Setup des Nutzers weiter. Betrifft nur die
Browser-Cookie-Session, NICHT den Bearer-Token-Weg (iOS-App, Home-Assistant-
`rest_command`) - der funktioniert unabhaengig vom Schema weiter.

**iOS-App wurde bewusst NICHT angepasst** (siehe Hinweis unten zu
abweichenden iOS-Dateien) - fuer eine spaetere Anpassung: Login-Screen,
Token in Keychain speichern, `Authorization: Bearer <token>`-Header auf
allen Requests (`APIClient.swift`).

**Update 2026-08-25 (Web-UI ingress-faehig gemacht, v0.9.1):** Alle
serverseitig gerenderten Seiten/Redirects/`fetch()`-Aufrufe in
`templates/` und `main.py::_page()` nutzen jetzt relative statt absolute
Pfade - noetig, damit die App auch unter dem Home-Assistant-Ingress-
Unterpfad (`/api/hassio_ingress/<token>/...`) funktioniert, nicht nur am
Domain-Root. Ein Redirect auf einen absoluten Pfad wie `/login` fuehrte
dort auf die HA-Wurzel statt in den Add-on-Bereich (404). Da alle Seiten/
Endpunkte genau eine Ebene unter der jeweiligen Basis liegen, loesen
relative Pfade unter Ingress UND am bisherigen Domain-Root (Unraid+Nginx)
gleichermassen korrekt auf. Zusaetzlich neue Middleware
(`main.py::_no_cache_html`) setzt `Cache-Control: no-store` auf alle
HTML-Antworten - ein Nutzer sah nach einem Rebuild ueber seinen eigenen
Nginx-Reverse-Proxy die App erst nach manuellem Leeren des Browser-Caches
wieder erreichbar, plausibelste Erklaerung war eine vom Browser
zwischengespeicherte, veraltete Seite (kein Cache-Control-Header vorhanden
gewesen).

### Pro-Nutzer-Datentrennung

Bewusste Entscheidung (nicht der erste Entwurf!): **jeder Nutzer hat seinen
eigenen, komplett isolierten Datensatz** - keine geteilten Fahrzeuge/Ladeorte/
Anbieter/Sessions zwischen Konten, trotz offener Registrierung. Grund: Ohne
das koennte sich theoretisch jeder mit der URL registrieren und saehe sofort
die echten Ladeorte (inkl. GPS-Koordinaten von z.B. Zuhause) und das
Fahrverhalten des Admins - ein echtes Datenschutz-Thema, seit die App
oeffentlich per Nginx erreichbar ist.

Umsetzung: `user_id`-FK (nullable) auf `Vehicle`, `Provider`,
`ChargingLocation` UND `ChargingSession` (bei Sessions denormalisiert statt
nur ueber `vehicle.user_id` ableitbar, fuer einfache WHERE-Filter ohne Joins
in jedem Router). Jeder Router filtert Listen/Get/Update/Delete nach
`user_id == current_user.id` (404 statt 403 bei Fremdzugriff, um nicht zu
verraten dass eine ID existiert). `match_location()` (`routers/locations.py`)
und `resolve_location()`/`attach_consumption()` (`routers/sessions.py`)
bekommen dafuer explizit die `user_id` mitgegeben statt global zu suchen.

`Vehicle.external_id` und `Provider.name` waren vorher GLOBAL eindeutig
(`unique=True`) - jetzt zusammengesetzter Unique-Constraint `(user_id, *)`,
damit zwei Nutzer beide ein Fahrzeug "enyaq" nennen koennen. Die Migration
dafuer in `database.py::run_light_migrations()` ist nicht trivial (Postgres
kennt kein `ADD CONSTRAINT IF NOT EXISTS`, und der alte
`Vehicle.external_id`-Constraint ist ein UNIQUE INDEX (`ix_vehicles_...`),
der alte `Provider.name`-Constraint dagegen ein table-level UNIQUE CONSTRAINT
(`providers_name_key`) - unterschiedliche DROP-Befehle noetig, empirisch mit
echtem Postgres verifiziert statt geraten.

**Backfill bestehender Daten:** Alle Zeilen ohne `user_id` (aus der Zeit vor
Multi-User) werden beim Migrationslauf automatisch dem **ersten jemals
registrierten Nutzer** zugeordnet (`SELECT id FROM users ORDER BY created_at
LIMIT 1`) - das ist zuverlaessig der Admin, der die "alten" Daten ohnehin
als seine eigenen ansieht. Auf einer komplett neuen Installation (noch kein
Nutzer registriert) ist das UPDATE ein No-Op.

**Wichtige Konsequenz fuer Home Assistant:** Der `rest_command`-Token muss
zu dem Nutzer gehoeren, der das jeweilige Fahrzeug besitzt - bei einer
bestehenden Installation ist das der **Admin** (der die Bestandsdaten geerbt
hat), NICHT ein separates, leeres HA-Konto. Ein dediziertes HA-Konto haette
kein eigenes Fahrzeug und `POST /api/sessions/auto` wuerde 404 liefern.

**Bekannte Einschraenkung:** `Provider`/`ChargingLocation` sind jetzt
vollstaendig pro Nutzer getrennt, nicht "haushaltsweit geteilt" - falls
mehrere Personen dasselbe Auto/denselben Ladeort nutzen sollen, muesste
jede Person ihre eigenen Ladeorte/Anbieter anlegen (kein Teilen-Mechanismus
vorhanden).

## Home-Assistant-Anbindung (aktiv, Nutzer betreibt eigene Automation)

**Update 2026-08-23:** Die weiter unten beschriebene rest_command/Token-per-
Hand-Loesung ist die urspruengliche, weiterhin funktionierende Variante -
empfohlen wird inzwischen aber die neue HACS-Integration
[Lademonitor-HA](https://github.com/iDomi94/Lademonitor-HA) (separates Repo):
Config Flow fragt Zugangsdaten einmalig ab, Token-Handling (inkl. Re-Login
bei Invalidierung) laeuft intern, Push passiert ueber den HA-Service
`lademonitor.push_charging_session` statt `rest_command`. Ausserdem bringt
sie Statistik-Sensoren (Kosten/Verbrauch/km) als Pull-Richtung mit, die es
vorher gar nicht gab. Ergaenzend dazu
[Lademonitor-HA-Addon](https://github.com/iDomi94/Lademonitor-HA-Addon) fuer
den Betrieb des Servers selbst als HA-Supervisor-Add-on (bundled Postgres,
Submodule auf dieses Repo, `/data` statt `/config`). Damit ist das weiter
unten erwaehnte "Phase 2 des HA-Themas" (Blueprint-Version) obsolet - die
Integration loest dasselbe Problem allgemeiner (funktioniert nicht nur mit
YAML-Blueprints, sondern mit jeder normalen Automation).

**Seit Einfuehrung der Authentifizierung braucht `rest_command` einen
`Authorization: Bearer <token>`-Header**, sonst antwortet der Endpunkt mit
401. Wegen der Pro-Nutzer-Datentrennung (siehe Abschnitt "Authentifizierung"
oben) MUSS das der Token des Nutzers sein, dem das Fahrzeug gehoert -
praktisch also der Admin-Account, nicht ein separates HA-Konto (fruehere,
inzwischen ueberholte Empfehlung - ein leeres HA-Konto haette kein Fahrzeug
und der Push wuerde 404 liefern). Einmalig per `POST /api/auth/login`
einloggen und das zurueckgegebene `token` statisch in den
`rest_command`-Header eintragen (Tokens laufen nicht ab).

Endpunkt `POST /api/sessions/auto` nimmt Pushes entgegen (Schema
`schemas.AutoSessionPush`: vehicle_external_id, external_session_id
[Duplikatschutz], start_time, end_time, charging_type, soc_start, soc_end,
odometer_km, latitude, longitude, energy_kwh optional; dazu energy_meter,
outside_temp_c und seit v0.41.0 grid_energy_kwh/price_total - siehe Abschnitt
"Heimladung mit PV/Hausakku"), seit v0.58.0 soc_before/soc_before_time/
detected_time/start_time_measured - siehe "Rueckdatierung auch fuer den
HA-Push").

Datenquelle: MySkoda-Integration in Home Assistant liefert
`sensor.skoda_enyaq_battery_percentage`, `sensor.skoda_enyaq_charging_state`
(`device_class: enum`, GESCHLOSSENE Werteliste, keine 6. "unplugged"-Option:
connect_cable [Ruhezustand/Standard, KEIN 6. Wert existiert dafür],
ready_for_charging, conserving, charging, charging_interrupted [alle vier
= "verbunden/aktiv"]. Session-Grenze ist der Übergang connect_cable ↔ einer
der vier aktiven Werte, NICHT "wert außerhalb einer Liste" - das war ein
falscher erster Ansatz, der nie ausgelöst hat, weil kein Wert je außerhalb
der 5 `options` liegt), `sensor.skoda_enyaq_mileage`,
`sensor.skoda_enyaq_charge_type` (liefert `ac`/`dc` kleingeschrieben -
`schemas.AutoSessionPush._normalize_charging_type` uppercased das vor der
Validierung gegen `models.ChargingType`; **war bis 2026-08-15 vergessen**,
automatisch importierte Sessions hatten dadurch bislang immer
`charging_type: null` und bekamen ueber `apply_provider_price()` faelschlich
immer den AC-Preis des Anbieters vorgeschlagen statt des DC-Preises).
**Faellt bei Ladeende oft schon auf `unknown` zurueck, bevor die Automation
feuert** (Timing-Problem, nicht Backend-seitig loesbar) - deshalb zwei
Absicherungen: 1) die HA-Automation merkt sich den Wert per
`input_text.enyaq_charge_type` beim Einstecken (wie SoC-Start/Startzeit)
statt ihn beim Ladeende live zu lesen, 2) `_normalize_charging_type` wirft
bei einem trotzdem ungueltigen Wert (z.B. `unknown`, falls der
`input_text`-Helper leer ist) KEINEN 422-Fehler, sondern faellt still auf
`None` zurueck - der Push soll nie komplett verworfen werden, nur weil die
Lade-Art fehlt, das faengt `needs_review` beim manuellen Nachtragen ab.
`device_tracker.skoda_enyaq_position` (GPS als
Attribute latitude/longitude, nur bei "Position teilen"-Einstellung im
Škoda-Account). Energie-kWh wird bewusst NICHT vom Auto übernommen (MySkoda
liefert das nicht zuverlässig) - stattdessen serverseitige Schätzung aus
SoC-Delta × Akkukapazität. **Seit 2026-10-10 (v0.31.0, Lademonitor-HA
0.6.0)** kann stattdessen der Energiezaehler der WALLBOX die kWh liefern - siehe
Abschnitt "Wallbox-Zaehler aus Home Assistant" unter "Akku und Ladeverluste".

Umsetzung beim Nutzer: HA-Package (`packages/lademonitor.yaml`, NICHT in
`configuration.yaml` direkt, um die Hauptdatei sauber zu halten) mit
`input_text`/`input_number`-Helpern (SoC/Startzeit/Lade-Art merken beim
Einstecken - Werte, die beim Ladeende schon wieder unbekannt/zurueckgesetzt
sein koennen, MUESSEN so zwischengespeichert werden statt live gelesen zu
werden), `rest_command` (direkter HTTP-POST an `/api/sessions/auto`, kein
input_text-Umweg fuer den REST-Call selbst noetig, da eigener Server im
selben Netz läuft) und einer
YAML-Automation mit `id:` (bleibt trotzdem nur YAML-editierbar, da nicht in
`automations.yaml` - UI-Editor kann Packages nicht zurückschreiben). Die
urspruenglich hier als "Phase 2" geplante Blueprint-Version fuer
Wiederverwendbarkeit ist erledigt, nur anders geloest als angedacht: siehe
Update 2026-08-23 oben - der `lademonitor.push_charging_session`-Service aus
Lademonitor-HA ersetzt den `rest_command`-Aufruf, die restliche Automation
(Trigger + Helfer) bleibt konzeptionell gleich.

## MyŠkoda Public API (`myskoda.py`, `myskoda_poller.py`, `routers/myskoda.py`)

**Neu 2026-08-31.** Zweite Quelle fuer `source=AUTOMATIC`-Ladevorgaenge,
bewusst PARALLEL zum HA-Push oben und nicht als Ersatz: wer Home Assistant
betreibt, faehrt mit dem Push weiter besser (Push statt Polling, kein
Rate-Limit); der Server-Weg existiert fuer alle ohne HA. **Beide Quellen
wussten bis v0.45 nichts voneinander** - pro Fahrzeug durfte nur eine aktiv sein, sonst
entstanden Dubletten (seit v0.46.0 ergaenzt die zweite Quelle, siehe Abschnitt
"Mehrere Datenquellen je Fahrzeug") (die `external_session_id`-Praefixe unterscheiden sich:
HA liefert eine eigene, der Poller nutzt `myskoda-<Vehicle.id>-<Startzeit>` -
**Update 2026-09-09:** urspruenglich `myskoda-<FIN>-<Startzeit>`, auf die
interne Fahrzeug-UUID umgestellt, als die VIN im Zuge der DSGVO-Pruefung
verschluesselt wurde (siehe Abschnitt "Verschluesselung personenbezogener
Daten") - `external_session_id` braucht fuer den Dublettencheck einen
exakten SQL-Gleichheitsvergleich und kann deshalb selbst nicht verschluesselt
werden, hier waere die VIN sonst trotz verschluesselter `vin`-Spalte wieder
im Klartext gelandet. `Vehicle.id` ist ebenso pro Fahrzeug eindeutig, aber
kein personenbezogenes Datum).

Vorerst nur ueber die Web-UI konfigurierbar (Einstellungen), die Endpunkte
sind aber regulaerer Teil der REST-API, damit die iOS-App das ohne
Serveraenderung uebernehmen kann.

### Zwei Eigenschaften der API bestimmen das ganze Design

1. **Rate-Limit 20 Anfragen/Stunde PRO API-KEY**, geteilt ueber alle Fahrzeuge
   und alle Clients. Deshalb adaptives Polling: `poll_interval_idle_minutes`
   (Standard 20 -> 3/h) und `poll_interval_active_minutes` (Standard 5 ->
   12/h), Untergrenze im Schema 3 Minuten. Die `RateLimit-*`-Header werden
   ausgewertet; bei <= `RATE_LIMIT_RESERVE` Restanfragen wird bis zur Freigabe
   pausiert. Laeuft parallel die HA-Integration
   (`homeassistant-myskoda-public-api`) mit demselben Key, teilen sich beide
   das Kontingent - dann zweiten Key erzeugen.
2. **Reines Polling, kein Push, kein Historie-Endpunkt.** Es gibt genau einen
   lesenden Aufruf (`GET /api/v1/vehicles/{vin}`); ein "Ladevorgang" entsteht
   erst dadurch, dass der Server die Zustandsuebergaenge zusammensetzt - genau
   das, was sonst die HA-Automation macht. Die Antwort ist ein
   zwischengespeicherter Cloud-Stand mit eigenem `carCapturedTimestamp`, der
   bei schlafendem Fahrzeug Stunden bis Tage alt sein kann (im echten
   Test-Fixture der HA-Integration liegen `charging` und `odometer` einen Tag
   auseinander). Deshalb stammen ALLE Zeitstempel aus `carCapturedTimestamp`,
   nicht aus der lokalen Uhr.

### Schnitt eines Ladevorgangs

Deckungsgleich mit dem HA-Blueprint, damit beide Quellen dasselbe unter
"Ladevorgang" verstehen: Beginn = Uebergang "nicht verbunden"
(`CONNECT_CABLE`) -> "verbunden" (`CHARGING`, `CONSERVING`,
`READY_FOR_CHARGING`, `CHARGING_INTERRUPTED`), Ende = umgekehrt.
`DISCHARGING` (V2H/V2G) zaehlt als "nicht verbunden" und erzeugt keinen
Vorgang. Liefert eine Antwort gar keinen Ladezustand, wird bewusst NICHTS
entschieden (ein laufender Vorgang wuerde sonst faelschlich beendet).
**Seit v0.44.3** zaehlt dafuer zuerst `charging.status.plugConnectionState`
(API 1.1.0): die API laesst `state` weg, wenn Ladeprozess und Stecker keinen
benannten Zustand ergeben (eingesteckt+entriegelt ohne Ladung, kurz nach der
Fahrt), und sagt ausdruecklich, dass das NICHT ausgesteckt heisst. Ohne `state`
liefert `VehicleSnapshot.charging_state` dann `PLUG_CONNECTED`/
`PLUG_DISCONNECTED`; `DISCHARGING` bleibt "nicht verbunden". **Seit v0.57.0**
(API 1.2.0) zaehlt `CHARGING_ERROR` (Ladefehler bei steckendem Kabel) als
"verbunden", der Grund (`chargingErrorReason`) landet als `charging_error` im
Debug-Log. Ein UNBEKANNTER `state` ohne Steckerangabe ist "unbekannt"
(`is_plugged_in`/`charging_state` None, nichts entschieden) - bis 0.56.3 galt
er als ausgesteckt, die API kuendigt neue Werte aber ausdruecklich an. Der
Stand der API wird woechentlich geprueft (`analysen/skoda-public-api-stand.md`
im Projektordner).

### Bekannte Ungenauigkeiten (bewusst so, nicht uebersehen)

- **Der Ladebeginn wird erst beim naechsten Abruf bemerkt.** Seit 2026-09-06
  wird er zurueckdatiert, siehe eigenen Abschnitt unten - vorher war
  `soc_start` immer der SoC beim ERSTEN Abruf mit steckendem Kabel.
- `soc_end` ist `max()` ueber alle Beobachtungen waehrend des Steckens, nicht
  der Wert beim Ausstecken - sonst wuerde eine Vorklimatisierung aus der
  Batterie oder ein Stueck Fahrt vor dem naechsten Abruf den Wert druecken.
- **Ein schlafendes Fahrzeug kann einen ganzen Vorgang verstecken.** Dagegen
  `detect_missed_sessions`: steigt der SoC zwischen zwei Abrufen um
  >= `missed_session_min_soc_delta` (Standard 5), ohne dass je ein
  "verbunden"-Zustand gesehen wurde, wird nachtraeglich ein Vorgang angelegt
  (Start/Ende = die beiden Abrufe, Lade-Art unbekannt). Schwelle nicht zu
  klein waehlen - Rekuperation hebt den SoC auf langer Gefaellestrecke
  ebenfalls um ein paar Prozentpunkte.
- **Kabel steckte, aber es wurde nie geladen** (Zielladestand schon erreicht):
  SoC-Delta <= 0 UND nie Leistung > 0 -> kein Ladevorgang, nur ein
  `session_discarded`-Logeintrag.
- Es gibt **keinen Energiezaehler** in der API. `energy_kwh` bleibt wie beim
  HA-Weg die serverseitige Schaetzung aus SoC-Delta x Akkukapazitaet.

### Rueckdatierung des Ladebeginns (2026-09-06, kippt eine fruehere Entscheidung)

Urspruenglich war `soc_start` immer der SoC beim ersten Abruf mit steckendem
Kabel, mit der Begruendung "der SoC des vorherigen Abrufs waere falsch in die
andere Richtung, wenn das Fahrzeug zwischendurch gefahren ist". Das war nur zur
Haelfte richtig und ist bewusst revidiert - **Fahren senkt den SoC**. Solange
nicht geladen wird, ist der SoC monoton fallend, also gilt immer
`soc_echt <= min(open_soc_before, open_soc_start)`: der vorherige Wert kann nie
UNTER dem echten Startwert liegen, schlimmstenfalls (lange Fahrt dazwischen)
ist er zu wenig korrigiert. Der einzige Fall, in dem er wirklich in die falsche
Richtung zeigt, ist `open_soc_before > open_soc_start` - und der ist trivial
erkennbar.

Ausloeser war die im TODO oben geforderte Auswertung des Debug-Logs nach den
ersten echten DC-Ladevorgaengen (05./06.09.2026): erfasst wurden 30 %->77 % und
64 %->80 %, tatsaechlich waren es 8 %->77 % und 48 %->80 % - rund 17 bzw.
12 kWh, die ueber `estimate_energy_kwh` direkt in Energie, Kosten und
Verbrauchsstatistik gefehlt haben. Der jeweils letzte Abruf davor stand
punktgenau auf 8 % bzw. 48 %; beim zweiten sogar, obwohl dazwischen noch 5 km
gefahren wurden (der 15 min alte Wert enthielt die Fahrt schon). Genau deshalb
wird die Fahrstrecke (`odometer`) NICHT zusaetzlich abgezogen - das wuerde
ueberkorrigieren.

`_backdated_start()` in `myskoda_poller.py` (seit v0.39.0 ein duenner Wrapper
um `charge_detection.backdated_start()`, das auch das VW-Datenportal nutzt)
setzt `soc_start` deshalb auf
`open_soc_before`, unter zwei Waechtern (ohne sie waere ein unbemerkter
Ladevorgang zwischen den Abrufen - fahren, woanders laden, heimkommen,
einstecken - als Zuwachs DIESES Vorgangs gezaehlt worden):

1. **Alter** (`backdate_max_gap_minutes`, 0 = automatisch das Doppelte des
   Leerlaufintervalls): ist der Abruf davor aelter, kann zu viel passiert sein.
2. **Physik**: aus `open_max_power_kw` und `vehicle.battery_capacity_kwh` ergibt
   sich die Obergrenze dessen, was in der Luecke geladen worden sein KANN.
   Ohne hinterlegte Akkukapazitaet greift dieser Waechter nicht.

Die **Startzeit** wird aus derselben Physik mitgezogen (die Zeit, die das
nachgetragene SoC-Delta bei der beobachteten Leistung braucht, hoechstens bis
zum vorherigen Abruf) - sonst wird die aus Energie und Dauer abgeleitete
Durchschnittsleistung unphysikalisch: 53 kWh in den gemessenen 19 min waeren
168 kW avg bei 134 kW Peak. Mit Korrektur: 122 kW avg bei 26 min.

Abschaltbar per `backdate_session_start`. Die Rohwerte beider Abrufe stehen
weiterhin in `notes`, die angewandte Korrektur dort und als
`session_backdated`-Zeile im Debug-Log; die Vorgaenge bleiben `needs_review`.

**Rueckdatierung auch fuer den HA-Push (v0.58.0, Lademonitor-HA 0.11.0):**
Home Assistant liest dieselbe Cloud und bemerkt das Einstecken genauso spaet.
Die Integration holt beim `begin_charging_session` den letzten SoC VOR dem
Erkennen samt Zeitpunkt aus dem HA-Verlauf (Recorder) und schickt ihn beim
Ladeende mit (`soc_before`, `soc_before_time`). Mit Wallbox-Zaehler sucht sie
im Verlauf ausserdem den ersten Anstieg des Zaehlers seit diesem Zeitpunkt:
das ist der gemessene Ladebeginn (`start_time`, `start_time_measured=true`,
`detected_time` = Erkennen), und der Zaehlerstand davor ist der Ausgangswert
der kWh - vorher fehlte der verschluckte Anteil auch dort.
`charge_detection.backdate_pushed_start()` nutzt `backdated_start()` mit zwei
Unterschieden: die Leistung fuer den Physik-Waechter ist die mittlere NACH dem
Erkennen (SoC-Zuwachs x Kapazitaet / Dauer, eher zu klein bei DC), der
Alterswaechter steht fest auf 60 min (`PUSH_BACKDATE_MAX_GAP_SECONDS`). Bei
gemessenem Start entfaellt der Alterswaechter, die Luecke ist Zaehler-Start bis
Erkennen, die Startzeit bleibt. Ohne Akkukapazitaet oder SoC-Ende: keine
Korrektur. Die `external_session_id` bleibt die von HA.

**Zeitzone (Fix 2026-10-19, v0.43.4):** die Zustandsmaschine rechnet in
naiver UTC, `charge_detection.create_session()` rechnet Start/Ende per
`utc_to_local()` in die naive ORTSZEIT um, wie `start_time` ueberall sonst
liegt. Bis 0.43.3 fehlte das - Vorgaenge aus MyŠkoda, VW-Datenportal und
Renault standen 1-2 h zu frueh in der Liste (aufgefallen am ID.3: 05:24 statt
07:24). Bestandsvorgaenge sind nicht migriert. Die `external_session_id`
bleibt UTC-basiert.

### Zustand liegt in der DB, nicht im Prozess

`MySkodaConfig` ist Konfiguration UND Zustandsspeicher: die `open_*`-Spalten
halten den laufenden, noch nicht abgeschlossenen Vorgang. Grund: ein
Container-Neustart mitten im Laden ist der Normalfall (Update, Host-Reboot)
und wuerde sonst den halben Vorgang verlieren. Dieselbe Ueberlegung wie in
`session_store.py` der Lademonitor-HA-Integration.

### Ablauf und Fehlerbehandlung

Scheduler-Task in `main.py` (`_myskoda_scheduler_loop`, Takt 60 s, ueber
`asyncio.to_thread` wie beim WebDAV-Backup - alles hier ist synchron).
Der kurze Takt erzeugt keine zusaetzlichen API-Anfragen: faellig ist ein
Fahrzeug nur, wenn `next_poll_at` erreicht ist. `poll_vehicle()` wirft
bewusst nie weiter, sondern schreibt `last_status`/`last_error`:
`auth_error` -> 60 min Backoff (ein abgelaufener Key wird erst wieder gueltig,
wenn jemand in der App einen neuen erzeugt; HA hat dafuer einen Reauth-Dialog,
der Server nur die Anzeige in den Einstellungen), `rate_limited` ->
`Retry-After` bzw. 15 min, sonstige Fehler -> 15 min.

`POST .../test` und `POST .../poll` sind bewusst getrennt: der Test macht
einen Abruf OHNE Zustandsmaschine (kann also nie versehentlich einen
Ladevorgang anlegen oder beenden) und gibt die geparste Zusammenfassung
zurueck; `poll` ist die vollwertige Abfrage inkl. Auswertung und funktioniert
auch bei deaktivierter Automatik.

### Debug-Log (`MySkodaLogEntry`)

Existiert, weil das Antwortverhalten der API waehrend eines echten
Ladevorgangs noch nicht bekannt ist. Kleine Zusammenfassungsspalten
(`charging_state`, `soc_percent`, `charge_power_kw`, `captured_at`) machen die
Tabelle in der Web-UI ohne Aufklappen lesbar, `payload` haelt optional die
komplette Rohantwort (separater Endpunkt, damit die Listenansicht leicht
bleibt). Begrenzt auf `LOG_MAX_ENTRIES` (500) Zeilen pro Fahrzeug, JSON-Export
zum Weiterreichen.

### Secrets

`api_key` liegt in der DB wie alle uebrigen Zugangsdaten dieser App
(Auth-Tokens, WebDAV-Passwort) - optional verschluesselt seit 2026-09-09
(`FIELD_ENCRYPTION_KEY`, siehe Abschnitt "Verschluesselung personenbezogener
Daten"), sonst Klartext; kein Secrets-Vault vorhanden, Postgres ist nur
containerlokal erreichbar. **Er wird aber NICHT in die Backup-ZIP exportiert**
(siehe `routers/backup.py`), weil die ZIP typischerweise auf fremdem Speicher
(WebDAV/Nextcloud) landet. Nach einer Neuinstallation muss der Key also neu
eingetragen werden - das steht auch in der README innerhalb der ZIP.

## Verbrauchsberechnung pro Ladevorgang (`consumption.py`)

Da das Fahrzeug fast nie vollgeladen wird, gibt es keinen festen
Referenzpunkt für kWh/100km - daher eine priorisierte Fallback-Kette statt
einer festen Formel. Wird bei jedem Abruf frisch berechnet (NICHT in der DB
gespeichert), damit nachträgliche Korrekturen an SoC/Kilometerstand/kWh sich
automatisch auswirken. Ergebnis landet in `SessionOut.consumption_kwh_per_100km`
+ `consumption_method` (nur Response, nicht in Create/Update-Schemas als Input).

Grundformel (Einzelvorgang N mit chronologischem Vorgänger N-1 desselben
Fahrzeugs): `verbrauchte_energie = geladene_kWh(N) − Akkukapazität ×
(SoC_Ende(N) − SoC_Ende(N-1)) / 100`, `verbrauch = verbrauchte_energie /
(odometer_km(N) − odometer_km(N-1)) × 100`. `geladene_kWh` ist die primäre,
vertrauenswürdige Basis - der SoC-Term ist nur eine Korrektur, bestimmt NICHT
die Größenordnung.

Fallback-Kette (Priorität von oben nach unten, `consumption_method`-Wert):
1. `full_charge_interval` - Vorgang liegt zwischen zwei aufeinanderfolgenden
   Vollladungen (SoC_Ende=100). Goldstandard: Summe aller geladenen kWh im
   Intervall ÷ (odometer_km bei 2. Vollladung − odometer_km bei 1.
   Vollladung) × 100 ist die exakte Summe für das gesamte Intervall. Gilt für
   ALLE Vorgänge im Intervall, nicht nur die Vollladung selbst. Innerhalb des
   Intervalls wird NICHT mehr derselbe Durchschnittswert an alle Vorgänge
   verteilt, sondern individuell kalibriert (`consumption.py::_compute_interval`):
   pro Vorgang eine SoC-korrigierte Einzelschätzung (Formel wie Methode 2),
   die Abweichung zur bekannten Intervall-Summe wird km-gewichtet auf alle
   Vorgänge im Intervall verteilt, sodass die Einzelwerte wieder exakt zur
   bekannten Summe aufsummieren. Bei vollständiger SoC-Kette ist die
   Abweichung mathematisch immer exakt 0 (Teleskopsumme) - die Kalibrierung
   greift nur sichtbar, wenn einzelne Vorgänge im Intervall keine SoC-Werte
   haben. Fehlt bei einem Vorgang im Intervall der Kilometerstand (Korrektur
   nicht möglich), fällt das gesamte Intervall sicher auf den einheitlichen
   Durchschnittswert zurück.
2. `soc_corrected` - `energy_kwh` ist gemessen (`energy_is_estimated=false`),
   SoC_Ende(N) und SoC_Ende(N-1) sowie die Akkukapazität des Fahrzeugs sind
   bekannt → Korrekturformel oben.
3. `naive` - nur `energy_kwh` (gemessen) bekannt, keine SoC-Korrektur möglich
   (SoC oder Akkukapazität fehlt) → einfache kWh/km-Rechnung ohne Korrektur.
4. `estimated_energy` - `energy_kwh` ist selbst nur geschätzt
   (`energy_is_estimated=true`) → gleiche Rechnung wie 2/3, aber eigener
   Method-Tag, weil sich Schätzfehler potenzieren können.
5. `unavailable` - kein Vorgänger, `odometer_km` fehlt bei N/N-1, `odometer_km`
   nicht aufsteigend, oder `energy_kwh` fehlt → `consumption_kwh_per_100km: null`.

Web-UI (`sessions.html`) zeigt Wert + Icon je Methode (🎯 full_charge_interval,
✓ soc_corrected, ~ naive/estimated_energy, – unavailable) mit Tooltip.
**iOS-App wurde bewusst NICHT angepasst** (Dateien können vom hiesigen Stand
abweichen, siehe unten) - für eine spätere Anpassung sind
`consumption_kwh_per_100km: Double?` und `consumption_method: String?` in
`SessionOut`/`Models.swift` relevant, plus optional dieselbe
Icon/Tooltip-Logik in der SessionsList-View.

## Bekannte offene Punkte / TODOs

- **Rate-Limiting auf `/api/auth/login`/`/register`** - seit die App
  oeffentlich per Nginx erreichbar ist, war das offen (automatisiertes
  Passwort-Raten/Spam-Registrierungen technisch nicht gedrosselt). **Erledigt
  seit 2026-09-14** (Anlass: `lademonitor.cloud`-Launch): `rate_limit.py`
  haelt einen simplen In-Memory-Sliding-Window-Zaehler pro Client-IP (kein
  Redis/slowapi noetig, ein Prozess pro Container reicht) -
  `/login` 20 Versuche/5 min, `/register` 5/Stunde, beide 429 bei
  Ueberschreitung. Client-IP kommt aus `X-Forwarded-For` (gesetzt vom eigenen
  Reverse Proxy), Fallback `request.client.host` ohne Proxy - bei direktem
  Zugriff OHNE eigenen Reverse Proxy davor liesse sich der Header faelschen
  und der Limiter umgehen (Heimnetz-Fall, dort ist das Risiko gering; siehe
  Docstring in `rate_limit.py`). Bleibt eine zusaetzliche Schutzschicht, nicht
  der Ersatz fuer starke, einzigartige Passwoerter (weiterhin kein
  Kontosperren nach N Fehlversuchen o.ae.). **Der Passwort-vergessen-Endpunkt
  hat seit v0.14.0 ein eigenes, getrenntes Limit** (3 pro Konto und Stunde
  plus globale Obergrenze), weil er zusaetzlich Mails ausloest.
- **Nutzername war case-sensitiv eindeutig, Login ignorierte Gross-/
  Kleinschreibung aber schon vorher bei der E-Mail-Adresse.** Inkonsistenz:
  Anmeldung mit Nutzername war weiterhin exakt (`==`), zwei Konten "Domi"/
  "domi" waeren gleichzeitig registrierbar gewesen. **Erledigt seit
  2026-09-14** (gleicher Anlass): Login-Lookup UND Registrierungs-/
  Admin-Anlage-Check laufen jetzt einheitlich ueber `func.lower()`
  (`_username_taken()`, neu neben `_email_taken()`), der DB-Unique-Index
  wechselt von der Rohspalte auf `lower(username)`
  (`uq_users_username_lower`, `database.py`) - gleiches Muster wie
  `uq_users_email_lower`. Migration droppt den alten
  `ix_users_username`-Index (von `unique=True, index=True` auf der Spalte).
- **Auth-Tokens ueberleben einen Passwort-Reset nicht** (siehe E-Mail-Abschnitt):
  danach muessen der Home-Assistant-Token und die iOS-Anmeldung neu eingetragen
  werden. Die saubere Loesung waeren typisierte, benannte API-Tokens
  (`kind: session | api`) mit Widerruf pro Eintrag - noch nicht umgesetzt.
- **Verschluesselung der gespeicherten Zugangsdaten** (SMTP-, WebDAV-Passwort,
  MyŠkoda-Key) waere nur mit einem Schluessel ausserhalb von `/config` sinnvoll,
  also ueber eine Env-Variable im Unraid-Template. Bewusst zurueckgestellt,
  siehe Begruendung im E-Mail-Abschnitt. **Erledigt seit 2026-09-09** (noch am
  selben Tag wie die GPS-/Notizen-Verschluesselung): alle drei Secrets nutzen
  jetzt denselben `FIELD_ENCRYPTION_KEY`-Mechanismus (siehe Abschnitt
  "Verschluesselung personenbezogener Daten") - unproblematisch, weil keines
  davon per SQL gefiltert oder als Unique-Constraint gebraucht wird.
- **Feld-Verschluesselung deckt noch nicht alles ab:** `Vehicle.external_id`,
  `Provider.name`, `User.email` und `User.username` sind mangels
  Blind-Index-Loesung noch Klartext (haengen an SQL-Gleichheitsvergleichen
  und/oder DB-Unique-Constraints, siehe Abschnitt "Verschluesselung
  personenbezogener Daten" fuer die Details je Feld), und der eingebaute
  CSV-Export/das WebDAV-Backup liefern alle verschluesselten Felder
  weiterhin bewusst unverschluesselt (menschenlesbares Format).
- **MyŠkoda-Poller: erledigt bis auf die Rueckdatierung selbst.** Das
  Debug-Log ist inzwischen ueber je einen echten AC- und zwei DC-Ladevorgaenge
  ausgewertet (Stand 06.09.2026, 355 Zeilen) - Zustandsfolge, Nachlauf von
  `carCapturedTimestamp` und `chargeType` verhalten sich wie angenommen. Der
  verschluckte SoC-Anteil am Ladebeginn war mit 22 bzw. 16 Prozentpunkten
  deutlich groesser als befuerchtet; daraus entstand die Rueckdatierung (siehe
  Abschnitt oben). **Offen:** die Rueckdatierung selbst ist bisher nur gegen
  die drei Vorgaenge aus dem Log verifiziert, nicht im Live-Betrieb - der
  naechste echte DC-Vorgang sollte daraufhin geprueft werden, insbesondere ob
  der Physik-Waechter bei einer laenger als erwartet dauernden Luecke greift.
- **Kein Schutz gegen doppelte Erfassung, wenn HA-Push und MyŠkoda-Poller
  gleichzeitig fuer dasselbe Fahrzeug laufen** - bewusst nicht geloest
  (unterschiedliche `external_session_id`-Schemata, ein Abgleich ueber
  Zeitfenster waere Rateraetsel). Dokumentiert in README und Web-UI.
  **Erledigt seit 2026-10-26 (v0.46.0)**: Abgleich ueber ueberlappende
  Ladezeiten, siehe Abschnitt "Mehrere Datenquellen je Fahrzeug".
- **AC/DC fehlt bei Spritmonitor-Importen** - Spritmonitor-CSV-Export hat
  keine AC/DC-Spalte. Noch nicht umgesetzt: Muster-Erkennung anhand
  Ladeort-Name (z.B. "HPC"/"Ionity" → DC vorschlagen)
- **Spritmonitor-Spaltennamen** (`COLUMN_ALIASES` in `importer.py`) sind
  gegen die reale Export-Datei des Nutzers verifiziert (deutsche Exports:
  Datum, Km-Stand, Spritmenge, Kosten, Tankstelle, Ladezustand). Bei anderen
  Sprachen/Fahrzeugtypen ggf. weitere Aliase nötig
- **iOS-App: Fahrzeug kann beim Bearbeiten nicht gewechselt werden** (by
  design, da `SessionUpdate`-Schema kein vehicle_id-Feld hat). **Seit v0.44.0
  hat es eins** (fuer das erweiterte Bearbeiten im Web, siehe Abschnitt
  "Ladevorgang bearbeiten: alle Felder") - die Apps nutzen es noch nicht.
- **Ladevorgangs-Liste war auf 200 Eintraege gedeckelt** - `GET /api/sessions`
  hatte `limit=200` als Default und kein Client schickte je einen Wert.
  **Erledigt seit 2026-09-20 (v0.22.0)**, siehe Abschnitt "Paginierung von
  `GET /api/sessions`".
- **Serverseitige Loeschungen erreichten die Apps nie** ("Geisterzeilen").
  **Erledigt seit 2026-09-20 (v0.22.0)** ueber Grabsteine, siehe Abschnitt
  "Sync: Grabsteine fuer geloeschte Datensaetze". **Noch offen davon:** ein
  inkrementeller Delta-Pull auch fuer AENDERUNGEN - haengt daran, dass die
  Verbrauchsberechnung ueber die Kette laeuft und eine Aenderung die Werte der
  Nachbarn mitbewegt, ohne deren `updated_at` anzufassen (Begruendung im selben
  Abschnitt).
- **Keine automatisierten Tests** in keinem der fuenf Repos. **Teilweise
  erledigt seit 2026-09-20 (v0.22.0)**: pytest im Server-Repo, siehe Abschnitt
  "Tests". **Noch offen:** die Migrationen (`run_light_migrations()`, bewusst
  ausgeklammert - Postgres-eigenes SQL), der MyŠkoda-Poller als Ganzes
  (bisher nur `_backdated_start()`), die Leaflet-Logik der Kartenseite, sowie
  Tests in den vier uebrigen Repos (iOS/Android/HA/HA-Addon haben keine).
- **Web-Oberflaeche war nicht installierbar**, obwohl der Changelog von
  "PWA-Installation" sprach - Manifest und Service Worker fehlten schlicht.
  **Erledigt seit 2026-09-20 (v0.22.0)**, siehe Abschnitt "PWA".
- **`CLAUDE.md` lief dem Code hinterher** (Tech-Stack nannte die iOS-App noch
  einen "reinen REST-Client", die Android-App kam gar nicht vor, die
  TODO-Liste endete bei v0.14 bei damals v0.21.0). **Aufgeraeumt 2026-09-20.**
  Diese Datei ist die einzige Wissensquelle fuer das Projekt - sie
  mitzupflegen gehoert zu jedem groesseren Schritt, nicht in einen spaeteren
  Aufraeumlauf.
- **Aussentemperatur: noch keine Werte in Bestandsdaten.** Die Auswertung
  (siehe Abschnitt "Verbrauch nach Aussentemperatur") beginnt bei null und
  wird erst ueber die Monate belastbar - fuer alte Vorgaenge laesst sich der
  Wert nicht nachtraeglich ermitteln, ein geratener waere schlimmer als
  keiner. **Offen ausserdem:** ob die MyŠkoda Public API die Temperatur
  ueberhaupt liefert, ist an einer echten Antwort nicht nachgewiesen (die
  Auswertung klopft mehrere plausible Stellen ab) - beim naechsten Poll ins
  Debug-Protokoll sehen. **Erledigt seit 2026-09-21:** beide Apps kennen das
  Feld inzwischen (erfassen, anzeigen, synchronisieren - auch im
  Local-Only-Modus; Android brauchte dafuer die Room-Migration 1->2). Dass ein
  App-Speichern OHNE das Feld den Wert nicht loescht, haengt allein an
  `exclude_unset` in `update_session()` und ist in
  `tests/test_temperature.py` festgehalten. **Ebenfalls erledigt seit 2026-09-21:** die
  Auswertung selbst (Streudiagramm, Klassenmittel, Trend, Jahreszeiten) gibt es
  jetzt auch in beiden Apps - aber **nur im Server-Modus**, als fertige Antwort
  von `GET /api/stats/temperature`. Sie lokal nachzurechnen hiesse,
  `temperature.py` ein drittes Mal nachzubauen (wie schon bei
  `LocalConsumptionCalculator`), mit der Aussicht, dass App und Web frueher oder
  spaeter andere Zahlen zeigen. Im Local-Only-Modus bleibt der Abschnitt daher
  weg, ebenso wenn der Abruf scheitert (aelterer Server ohne den Endpunkt) -
  das Dashboard ist deshalb nicht fehlgeschlagen. **Weiterhin offen:** dieselbe
  Auswertung im Local-Only-Modus.
- **Bestandsdaten koennen ihre Temperatur seit 2026-09-21 (v0.24.0) nachtraeglich
  bekommen** - siehe Abschnitt "Aussentemperatur vom Wetterdienst". Damit ist der
  Satz weiter oben ("fuer alte Vorgaenge laesst sich der Wert nicht nachtraeglich
  ermitteln") ueberholt, allerdings nur fuer Vorgaenge MIT Koordinaten: ein
  Spritmonitor-Import ohne Ladeort bleibt ohne Wert. **Erledigt am selben Tag:** beide Apps
  zeigen die Herkunft (`outside_temp_source`) inzwischen in der Detailansicht an
  (iOS als zweite Zeile unter dem Wert, Android als Zusatz dahinter wie das
  "(geschaetzt)" bei den kWh). Das Feld ist in beiden Apps **nur lesend** - es
  fehlt bewusst im Payload, weil der Server MANUAL aus einer echten
  Wertaenderung ableitet: schickte eine App den alten Wert einfach zurueck,
  bliebe eine von Hand korrigierte Temperatur faelschlich als "vom
  Wetterdienst" stehen. Im Local-Only-Modus setzen die Apps die Quelle selbst,
  nach derselben Regel. Android brauchte dafuer die Room-Migration 2->3.
- **Reifen (Sommer/Winter) als eigene Dimension - erste Fassung steht seit
  2026-09-22 (v0.26.0)**, siehe Abschnitt "Reifensaetze". Umgesetzt sind
  Wechseldaten als Liste ("ab Datum gilt Satz X", ausdruecklich mehr als zwei
  Eintraege pro Jahr), der temperaturbereinigte Vergleich gegen `build_trend()`
  und die Offenlegung der Ueberlappung. **Ebenfalls erledigt (2026-09-22):** die
  Uebersicht (Laufleistung, Dauer, Alter je Montage und je Satz) und der Punkt
  "Reifen" in den Einstellungen BEIDER Apps - dort bewusst nur im Server-Modus,
  aus demselben Grund wie bei der Temperaturauswertung (die Rechnung liegt
  allein in `tires.py`; lokal nachgebaut wuerden App und Web frueher oder
  spaeter andere Zahlen zeigen). Reifen sind deshalb auch nicht Teil des
  lokalen Spiegels - Android brauchte keine Room-Migration. **Noch offen:** der
  Praxistest - die Trennung von Reifen- und Temperatureffekt ist bisher nur an
  synthetischen Daten verifiziert, weil die echten Daten des Nutzers erst ab
  Maerz reichen und noch keinen Winter enthalten. Ausserdem sind beide Apps in
  dieser Umgebung nicht kompilierbar (kein Xcode, kein Android-SDK), der Code
  ist also ungebaut.
- **Grundgebuehren/Abos der Anbieter - umgesetzt seit 2026-09-22 (v0.27.0)** in
  Server, Web-UI und beiden Apps, siehe Abschnitt "Grundgebuehren". **Offen:**
  beide Apps sind in dieser Umgebung nicht kompilierbar (kein Xcode, kein
  Android-SDK), der App-Code ist also ungebaut; ausserdem ist die Umlage in den
  Apps nur gegen die Regeln aus `tests/test_fees.py` von Hand nachgebaut, nicht
  automatisch gegengeprueft.
- **VW-Datenportal (v0.39.0) ist nicht gegen ein echtes Konto getestet.** Login
  und Datensaetze sind nach HA_VAG-EU-Data-Act und carconnectivity nachgebaut.
  Beim ersten echten Lauf im Debug-Protokoll pruefen: ob der Energiezaehler
  (`battery_state_report.charge_energy`) je Vorgang oder insgesamt zaehlt
  (beides wird verarbeitet), ob `plug_states.*` kommt oder nur der Ladezustand,
  welches Temperaturfeld der Tavascan liefert, und wie dicht die Datensaetze
  waehrend eines DC-Ladevorgangs kommen. Ausserdem offen: Ablaufdatum der
  Datenanfrage aus den Metadaten lesen und 30 Tage vorher warnen (bisher kommt
  die Mail erst, wenn sie abgelaufen ist), und die Sperre "nur eine Quelle je
  Fahrzeug" gibt es bisher nur beim Einschalten dieser Quelle, nicht
  umgekehrt bei MyŠkoda/BMW.
- **Renault (v0.42.0) ist nicht gegen ein echtes Konto getestet.** Login und
  Antworten sind nach renault-api nachgebaut. Beim ersten echten Lauf im
  Debug-Protokoll pruefen: ob die Zwei-Faktor-Abfrage ueberhaupt kommt und
  der gespeicherte Login-Token einen Neustart ueberlebt, ob `chargingStatus`
  waehrend des Ladens wirklich 1.0 meldet, in welcher Einheit
  `chargingInstantaneousPower` beim jeweiligen Modell kommt, und ob
  `hvac-status`/`location` fuer das Modell freigeschaltet sind.
- **Xcode-Beta-Umgebung des Nutzers:** macOS 27 Beta + Xcode 27 Beta
  (Erstbeta, Stand Aug 2026). Es gab einen `dyld_shared_cache_extract_dylibs`
  Bug beim Installieren auf echtem Gerät - gelöst durch Löschen von
  `~/Library/Developer/Xcode/iOS DeviceSupport/` und Neu-Pairing. Nutzer hat
  KEIN kostenpflichtiges Apple Developer Program - Distribution/Archive-Export
  funktioniert deshalb nicht, nur direktes Xcode-Run-Install
- **iOS-App-Dateien können vom Stand hier abweichen** - Nutzer hat bereits
  eigenständig über die "Claude in Xcode"-Integration Änderungen vorgenommen
  (u.a. Dashboard kWh-Chart ergänzt, Ladevorgänge-Zeilen komplett antippbar
  gemacht). Vor Änderungen am iOS-Code immer erst den aktuellen Datei-Stand
  einlesen, nicht blind überschreiben.

## Statistik-Endpunkt-Konventionen (`/api/stats/summary`)

- `avg_price_per_kwh` = gewichteter Durchschnitt (Gesamtkosten ÷ Gesamt-kWh),
  bewusst NICHT der einfache Mittelwert der Einzelpreise
- `avg_consumption_kwh_per_100km` = km-gewichtetes Mittel der
  Einzelverbraeuche (`consumption.py`, ueber die VOLLSTAENDIGE
  Fahrzeughistorie gerechnet) der Vorgaenge im Zeitraum - wie der Rueckblick
  und `monthly[]`. **Bis 0.49.0** war es "kWh ab dem zweiten Vorgang / km
  zwischen erstem und letztem Kilometerstand"; das glaettete ueber lange
  Zeitraeume, bei kurzen hing es aber am Akkustand an den Raendern
  (Fehlermeldung 04.11.2026, "Monat bis jetzt": 29,5 statt ~20 kWh/100 km
  bei zwei Ladungen mit 19,4 und 20,6). Bei lueckenloser SoC-Kette ist das
  neue Mittel eine Teleskopsumme und glaettet genauso.
- `price_per_100km` = dieser Verbrauch x `avg_price_per_kwh` (inkl.
  Grundgebuehren) - Gesamtkosten / km haette denselben Randfehler. Bewusst
  anders als `review.py` (dort Kosten / km).
- `monthly` Liste ist **absteigend sortiert** (neuester Monat zuerst)
- `total_km_driven` = je Fahrzeug letzter Stand im Zeitraum minus Anker
  (letzter Stand VOR dem Zeitraum, ohne den der erste im Zeitraum), summiert
  - dieselbe Regel wie `review.py::_km` (seit 0.49.1; vorher ohne Anker und
  ueber alle Fahrzeuge gemeinsam, also bei zwei Autos ohne Filter
  Kilometerstaende verschiedener Fahrzeuge voneinander abgezogen)
- Apps (`LocalStatsCalculator`) rechnen dieselben drei Regeln nach
- `ac_share_pct`/`dc_share_pct` sind **kWh-gewichtet**, NICHT Anteil an der
  Vorgangs-ANZAHL (war urspruenglich anders, bewusst umgestellt - ein langer
  AC-Vorgang zaehlte sonst genauso viel wie eine kurze DC-Schnellladung).
  `ac_kwh`/`dc_kwh` liefern zusaetzlich die absoluten Werte fuer die
  Beschriftung des Web-UI-Balkens (kein reiner Prozent-Chart, sondern ein
  zweigeteilter horizontaler Balken/"Linear Gauge")
- `by_provider` (Liste `{provider_name, total_kwh, total_cost}`, absteigend
  nach kWh sortiert): Sessions ohne `provider_id` landen unter
  `"Ohne Anbieter"`, damit die Summen immer vollstaendig bleiben. Web-UI
  gruppiert selbst auf max. 5 Anbieter + "Andere"-Sammelposten und nutzt
  **dieselbe Farbzuordnung** in beiden Kuchendiagrammen (kWh/bezahlt), damit
  ein Anbieter in beiden Charts sofort wiedererkennbar ist ("Farbe folgt der
  Entitaet")
- `monthly[].avg_consumption_kwh_per_100km`: nutzt dieselbe Fallback-Kette
  wie einzelne Ladevorgaenge (`consumption.py`), aber **km-gewichtet** pro
  Monat gemittelt statt naiv pro Session - dafuer wurde `ConsumptionResult`
  um ein `km`-Feld erweitert (nur als Gewicht gedacht, nicht fuer die
  Anzeige). `None` wenn im Monat kein Vorgang einen berechenbaren Wert hat.
  Web-UI zeigt das als vertikales Saeulendiagramm, chronologisch (aeltester
  zuerst) - bewusst anders als die uebrigen Monats-Balkendiagramme, die
  neuester-zuerst zeigen, weil ein Zeitverlauf von links nach rechts gelesen
  werden soll

## Web-UI: Responsive-Verhalten (`static/style.css`, ab 2026-09-06)

Bis dahin gab es **keine einzige Media Query** - die Oberflaeche war rein fuer
den Desktop gebaut und auf dem Handy praktisch unbenutzbar (Navigationsleiste
zu breit, die zwoelfspaltige Ladevorgangs-Tabelle weit ausserhalb des
Viewports). Ein Breakpoint bei **720 px**, mehr nicht - bewusst kein
Framework und kein zweiter Breakpoint, die App hat eine Handvoll Seiten.
(Aufbau und Navigation dieser Seiten haben sich mit v0.13.0 geaendert - siehe
den Abschnitt "Web-UI: Seitenaufbau und Navigation" weiter unten.)

**Navigation:** Die Links liegen in einem `.navlinks`-Container mit
`display: contents`. Auf dem Desktop ist das ein No-op - die `.topnav` bleibt
exakt dieselbe flache Flexbox wie vorher; mobil wird der Container sichtbar
und traegt die aufgeklappte Liste unter der Leiste. Umgeschaltet wird nur eine
Klasse (`.topnav.open`), was sichtbar ist, entscheidet die Media Query.

**Ladevorgaenge - Tabelle ODER Karten, nie beides.** Auf schmalen Schirmen
rendert `renderSessions()` (sessions.html) Karten statt Tabellenzeilen,
entschieden ueber `matchMedia('(max-width: 720px)')` und bei dessen
`change`-Event neu. Bewusst NICHT beide Varianten rendern und eine per CSS
verstecken - das baute jeden Ladevorgang doppelt auf. Beide Darstellungen
ziehen ihre Anzeigewerte aus derselben `sessionView()`-Funktion, damit sie
nicht auseinanderlaufen.

Der Kartenaufbau folgt bewusst der Zeile in der iOS-App
(`SessionsListView.swift::SessionRow`), damit App und Web sich gleich anfuehlen:
links Datum + AC/DC-Badge + Hinweis-Symbol, darunter Fahrzeug/Anbieter/Ort,
SoC + Kilometerstand, Verbrauch mit Methoden-Symbol; rechts kWh, Gesamtpreis,
Preis je kWh. Ein Tipp auf die Karte oeffnet den Bearbeiten-Modus - wie in der
App, wo der Nutzer die Zeilen selbst komplett antippbar gemacht hat. Loeschen
liegt dort hinter einer Wischgeste; im Web ist es ein zurueckhaltender
Ghost-Button am Rand (`event.stopPropagation()`), nicht der flaechig rote
Knopf der Tabelle - der waere sonst das auffaelligste Element der Liste.
`needs_review` zeigt sich als orange linke Kante statt als flaechige
Einfaerbung wie in der Tabelle (die schluckt auf kleinen Schirmen die
Sekundaertexte).

**Aufklappbare Bloecke** sind durchgaengig natives `<details>` (kein eigenes
JS): `details.help` fuer die langen Erklaertexte, `details.panel` fuer ganze
Abschnitte. Zwei Muster:

- `details.panel.plain` uebernimmt eine bestehende Abschnittsueberschrift als
  `<summary>` - in den Einstellungen tragen die `<h2 id="*-form-heading">`
  ohnehin schon den Wechsel zwischen "Fahrzeug anlegen" und "Fahrzeug
  bearbeiten", sie wurden nur zu `<summary>`. Jede `startEdit*()`-Funktion
  setzt `panel.open = true`, sonst scrollt das Bearbeiten ins Leere (seit
  v0.13.0 liegt dieses Panel geschachtelt in einem Abschnitts-Panel, es
  muessen also beide geoeffnet werden - siehe `openForEdit()`).
- Das MyŠkoda-Debug-Protokoll (seit v0.13.0 auf der Unterseite `api-debug`)
  laedt seine 200 Zeilen erst beim Aufklappen (`toggle`-Listener); zugeklappt
  entfaellt der API-Aufruf ganz.

Der Ausgangszustand des Ladevorgangs-Formulars haengt an der Breite
(`setupFormPanel()`, nur beim Laden) - wer danach selbst auf- oder zuklappt,
soll das beim Drehen des Geraets nicht wieder verlieren.

**Tabellen** stehen jetzt in `div.tablewrap` mit `overflow-x: auto`. Vorher
schoben die breiten (Ladeorte mit Koordinaten, das Protokoll) die ganze Seite
seitlich aus dem Bild.

**Statische Dateien MUESSEN einen `Cache-Control`-Header haben** (2026-09-06,
teuer gelernt): `StaticFiles` liefert ETag und `Last-Modified`, aber von sich
aus keinen `Cache-Control` - ohne den wenden Browser heuristisches Caching an
und halten eine Datei ohne jede Rueckfrage fuer frisch. Beim Responsive-Update
kam auf dem Handy des Nutzers deshalb das neue HTML mit der ALTEN `style.css`
an: der Menue-Knopf war im Markup da, hatte aber keine Regeln, die
Ladevorgangs-Karten waren voellig ungestylt. Das sah nach einem Fehler im
neuen CSS aus, war aber reine Auslieferung. `main.py::_no_cache_html` setzt
jetzt zusaetzlich `no-cache` auf alles unter `/static/` (mit ETag praktisch
immer ein leeres 304), und `base.html`/`login.html`/`register.html` haengen
`?v={{ version }}` an `style.css` und `filter.js`. **Bei jeder Aenderung an
einer statischen Datei also die Version in `changelog.py` mitziehen** - sonst
bleibt die Adresse gleich und ein Proxy-Cache dazwischen kann weiter die alte
Datei liefern.

Messbar: Einstellungen auf 375 px von 4322 px auf 2568 px Seitenhoehe, keine
horizontale Ueberlaeufe mehr auf irgendeiner Seite in beiden Sprachen.

## Web-UI: Seitenaufbau und Navigation (ab 2026-09-08, v0.13.0)

**Hauptleiste: Dashboard, Ladevorgaenge, Einstellungen** (seit v0.20.0
zusaetzlich **Karte**, seit v0.26.0 **Reifen** - beide mit eigenem Abschnitt
weiter unten). Der Import ist
von dort verschwunden - er wird einmal beim Umstieg von Spritmonitor gebraucht
und belegte dauerhaft einen von vier Plaetzen.

**Die Einstellungen sind eine Uebersichtsseite**, kein Fliesstext mehr. Jeder
Bereich ist ein `details.panel`, das **Liste UND Anlege-Formular** enthaelt
(vorher klappte nur das Formular, die Tabelle stand immer sichtbar darueber -
allein die drei Tabellen fuellten die halbe Seite, auch wenn man nur die
Sprache umstellen wollte). Innen liegt das Formular als zweites, geschachteltes
`details.panel.plain`. Jede `startEdit*()`-Funktion muss deshalb **beide**
Ebenen oeffnen (`openForEdit()`), sonst scrollt das Bearbeiten ins Leere. Der
Zaehler im `<summary>` (`.count`) zeigt zugeklappt, wie viele Eintraege
drinstehen. Messbar: Seitenhoehe von 2136 px auf 604 px (Desktop) bzw. von
2774 px auf 783 px (375 px breit).

**Drei Unterseiten** statt weiterer Klappabschnitte, weil jede fuer sich schon
eine Seite ist (Vorschau-Tabelle, drei Formulare, Debug-Protokoll):
`import` (Spritmonitor), `backup` (Daten-Backup + Backup-Import +
WebDAV-Backup, `settings_backup.html`) und `api-debug`
(MyŠkoda-Konfiguration + Debug-Protokoll, `settings_api.html`). **Seit v0.43.0**
traegt `api-debug` alle vier automatischen Quellen und zeigt per Umschalter
oben nur eine davon (per `#source=` verlinkbar; seit v0.43.3 merkt sich der
Server die Auswahl je Nutzer in `User.api_debug_source`, ohne Auswahl oeffnet
die erste Quelle mit eingeschaltetem Abruf - Wunsch des Nutzers 19.10.2026);
jedes Protokoll laesst sich dort komplett als ZIP laden (`log_export.py`).
**Seit v0.43.1** schaltet der Server den automatischen Abruf selbst ein,
sobald eine Quelle in einem Speichern vollstaendig wird oder neue Zugangsdaten
bekommt (`auto_enable.py`, BMW nach dem Verbinden) - Wunsch des Nutzers
19.10.2026, der Schalter wurde sonst vergessen. Nicht bei einer anderen
aktiven Quelle fuer das Fahrzeug (dann still aus statt 422). Einstieg ueber
`.subpage`-Kacheln in den Einstellungen, Rueckweg ueber einen `.backlink` oben
auf jeder Unterseite.

**Die Pfade liegen bewusst auf oberster Ebene und NICHT unter `/settings/...`**
- alle Links und `fetch()`-Aufrufe sind relativ (siehe Ingress-Abschnitt oben),
das loest nur richtig auf, solange jede Seite genau EINE Ebene unter der Basis
liegt. `/backup` kollidiert nicht mit dem Backup-Router, der unter
`/api/backup` haengt.

**Aktionsspalten sind Icon-Knoepfe** (`static/ui.js`: `editDeleteButtons()`,
`iconButton()`), Beschriftung nur noch als `title`/`aria-label`. Grund: die
beschrifteten Knoepfe "Bearbeiten"/"Löschen" waren mit ~200 px die breiteste
Spalte der zwoelfspaltigen Ladevorgangs-Tabelle; die lief dadurch bei JEDER
Fensterbreite um ~130 px aus dem Container heraus, weil `.container` fest auf
1100 px begrenzt ist. Zweiter Teil der Loesung: die Ladevorgangs-Seite darf
ueber den neuen `container_class`-Block in `base.html` bis 1500 px breit werden
(`.container.wide`) - nur diese eine Seite, auf Dashboard und Einstellungen
liest sich schmaler besser. Seitdem ab 1100 px Fensterbreite kein horizontaler
Ueberlauf mehr. Inline-SVG statt Emoji, weil Emoji je nach Plattform in Groesse
und Farbe auseinanderlaufen; `currentColor` laesst die Icons der Textfarbe des
Knopfes folgen.

## Kartenansicht (`templates/map.html`, ab 2026-09-15, v0.20.0)

Vierter Punkt der Hauptleiste, Gegenstueck zum Karten-Tab der iOS-App
(`Views/MapOverviewView.swift` im Repo `iDomi94/Lademonitor-App`). Die Seite
ist bewusst eine **Nachbildung** dieser Ansicht, nicht eine eigene Idee -
Marker-Rollen, Cluster-Schwelle und das Verhalten beim Antippen sind aus dem
Swift-Code uebernommen, damit App und Web sich gleich anfuehlen.

**Leaflet liegt lokal** unter `static/vendor/leaflet/` (Version 1.9.4, JS +
CSS + `images/`), NICHT an einem CDN: der Rest der Oberflaeche kommt seit der
Chart.js-Entfernung ohne externe Skriptquellen aus (ein Client hatte keinen
CDN-Zugriff), und eine Karte ohne Bedienlogik waere derselbe Fehlerfall. Nur
die **Kacheln** muessen naturgemaess von `tile.openstreetmap.org` kommen -
damit ist die Karte die zweite Ausnahme von der "kein Cloud-Dienst"-Linie
neben der Nominatim-Adresssuche, allerdings eine, die nur der Browser macht
(der Server ruft nichts auf). Dafuer ein Hinweis unter der Karte und ein
eigener Punkt in der Datenschutzerklaerung: OpenStreetMap erfaehrt IP und
Kartenausschnitt, also mittelbar, wo geladen wird.

**Was gezeigt wird:** Ladeorte als blauer Pin plus ihr `radius_m` als Kreis
(macht sichtbar, wie nah ein Vorgang liegen muss, damit `match_location()`
greift), Ladevorgaenge mit Koordinaten als graue Punkte bzw. Zahlen-Cluster,
`needs_review` orange. Der Zeitraumfilter (`filter.js`) wirkt nur auf die
Ladevorgaenge - Ladeorte sind Stammdaten. Die Sessions werden mit
`limit=1000` geladen statt der 200 der Listenansicht: eine Karte mit Luecken
waere schwer als solche zu erkennen.

**Clustering** ist dieselbe Single-Linkage-Rechnung wie in der App (Schwelle
= 6 % der sichtbaren Kantenlaenge, neu gebildet bei jedem `moveend`) - keine
Clustering-Bibliothek, das waere die schwerere Loesung fuer dasselbe
Ergebnis. Klick auf ein Cluster zoomt hinein, solange sich die Punkte
auftrennen lassen, sonst oeffnet eine Liste.

**Ob sich etwas auftrennen laesst, entscheidet sich in BILDSCHIRMPIXELN bei
maximalem Zoom** (`handleClusterClick`), nicht an einer festen Entfernung:
die iOS-Vorlage nimmt dafuer ~11 m (`sameSpotEpsilon = 0.0001`), und genau
das war im Web unbrauchbar - die GPS-Punkte mehrerer Ladevorgaenge an
derselben Wallbox streuen um einige zehn Meter, liegen also fast immer
DARUEBER. Folge: es kam praktisch nie eine Liste, man zoomte bis zum Anschlag
und stand dann vor einem Cluster, das sich nicht mehr aufloeste. Jetzt:
Liste, sobald die aeussersten Punkte auch bei `map.getMaxZoom()` naeher als
60 px beieinanderlaegen (zwei Marker sind je ~30 px breit) ODER der Zoom
bereits am Anschlag ist.

**Zwei Fallen, beide im Browser aufgefallen und behoben:**

1. `.modal` hatte `z-index: 100`, Leaflet vergibt seinen Ebenen und
   Bedienelementen bis 1000 - jeder Dialog lag unsichtbar HINTER den
   Kartenkacheln. Der Wert steht jetzt auf 1100 (gilt auch fuer das
   Changelog-Modal, dort folgenlos).
2. Ladeort-Marker und Session-Cluster liegen an einem bekannten Ladeort
   zwangslaeufig auf derselben Koordinate, der obere verdeckte den unteren
   komplett (inkl. Klickflaeche). Deshalb haengt der Ladeort als Pin mit
   Spitze UEBER dem Punkt (`iconAnchor: [13, 34]` plus CSS-Spitze in
   `.pin-location::after`), die Ladevorgaenge sitzen mittig darauf.

**Ein Klick auf einen Ladeort zeigt zuerst dessen Ladevorgaenge**
(`openLocationSessions`), das Bearbeiten liegt als Knopf unter der Liste.
Anders herum (direkt ins Formular, wie die iOS-Vorlage es macht) war der
haeufigere Fall - nachsehen, was man dort geladen hat - ueberhaupt nicht
erreichbar. `sessionsAtLocation()` nimmt neben `location_id` auch Vorgaenge
mit, die im Radius liegen und noch KEINEM Ort zugeordnet sind (genau die, die
das Geo-Matching vergeben wuerde); wer schon an einem ANDEREN Ort haengt,
bleibt aussen vor, sonst taucht derselbe Vorgang an zwei Orten auf. Dieselbe
Liste (`openSessionList`) dient dem nicht auftrennbaren Cluster.

**Bearbeitet wird nicht doppelt:** das Ladeort-Formular steht auf der Karte
selbst (dieselben Felder wie in den Einstellungen), ein
Ladevorgang dagegen fuehrt ueber die Vorschau nach `sessions#edit=<id>` - die
Ladevorgaenge-Seite hat das vollstaendige Formular bereits, eine zweite Kopie
davon wuerde frueher oder spaeter auseinanderlaufen. `openFromHash()` dort
laedt notfalls mit `limit=1000` nach, falls der Eintrag ausserhalb der ersten
200 liegt. Die Vorschau bietet ausserdem "Bestaetigen" (`needs_review` weg,
ohne das Formular zu oeffnen) - wie die Detailansicht in der App.

## E-Mail (`mailer.py`, `notifications.py`, `routers/email.py`, ab 2026-09-08, v0.14.0)

### SMTP-Konfiguration ist GLOBAL, nicht pro Nutzer

Bewusste Abweichung vom WebDAV-Muster: dort sichert jeder Nutzer seine eigenen
Daten auf sein eigenes Ziel, hier verschickt der Server Mails im Namen der
Anwendung. Entscheidend ist der Passwort-vergessen-Fall - **in dem Moment ist
niemand angemeldet**, eine am Nutzer haengende Konfiguration waere also gar
nicht erreichbar. Genau eine Zeile in `smtp_configs`, nur fuer Admins
(`require_admin` pro Endpunkt in `routers/email.py`).

Versand ueber die **Standardbibliothek** (`smtplib` + `email.message`), keine
neue Abhaengigkeit. Synchron wie alles hier, Scheduler-Aufrufe ueber
`asyncio.to_thread`.

### `base_url` wird konfiguriert und NIEMALS aus dem Request abgeleitet

Ein Reset-Link braucht eine absolute Adresse, die App kennt ihre eigene aber
nicht (Unraid-IP, eigener Nginx, HA-Ingress - deshalb ist die ganze UI auf
relative Pfade gebaut). Der naheliegende Weg, den `Host`-Header zu nehmen, ist
ein Sicherheitsloch: der Header kommt vom Client, wer ihn beim
Passwort-vergessen-POST faelscht, laesst dem Opfer eine Mail mit einem Link auf
die eigene Domain zustellen (Host-Header-Poisoning). Ausserdem gibt es bei
geplanten Mails ueberhaupt keinen Request. Ist `base_url` leer, sind alle
Funktionen mit Link (Reset, Bestaetigung, Einladung) aus - sichtbar in den
Einstellungen und am fehlenden "Passwort vergessen"-Link auf der Login-Seite.

### Warum das SMTP-Passwort im Klartext liegt

Es geht nicht anders: SMTP-AUTH **uebertraegt** das Passwort, aus einem Hash
liesse es sich nicht zurueckgewinnen (beim Nutzer-Login wird dagegen nur
verglichen - deshalb dort bcrypt). Gleiches gilt fuer das WebDAV-Passwort und
den MyŠkoda-API-Key. Der wirksame Schutz ist nicht Verstecken, sondern den Wert
begrenzen: die Einstellungen empfehlen ein app-spezifisches Passwort bzw. ein
eigenes Absender-Konto (einzeln widerrufbar, kein Zugriff aufs Postfach).
Zusaetzlich: nie ueber die API zurueckgeben (`has_password`), nicht in die
Backup-ZIP.

Eine Verschluesselung at rest waere nur mit einem Schluessel AUSSERHALB von
`/config` sinnvoll (Env-Variable), weil `PGDATA` unter `/config/postgres` liegt
und das CA-Template die Nutzer ausdruecklich auffordert, `/config` ins Backup
zu nehmen - Schluessel und DB wuerden sonst immer gemeinsam abfliessen.

**Update 2026-09-09: umgesetzt.** Genau dieser Mechanismus
(`FIELD_ENCRYPTION_KEY`, siehe Abschnitt "Verschluesselung personenbezogener
Daten") deckt inzwischen auch SMTP-/WebDAV-Passwort und MyŠkoda-API-Key ab -
optional, wie der Rest der Feld-Verschluesselung. Am Grund, warum das
Passwort ueberhaupt im Klartext VORLIEGEN muss (bevor es ggf. verschluesselt
gespeichert wird), aendert das nichts: SMTP-AUTH braucht das Passwort selbst,
nicht nur einen Hash-Vergleich.

### Wo Hashing sehr wohl richtig ist

`auth_tokens.token` lag bis v0.14.0 im **Klartext** - ein Auth-Token IST eine
fertige Anmeldung, wer die Tabelle lesen konnte, war sofort jeder Nutzer (und
das wiegt schwerer als das SMTP-Passwort, das nur Mailversand erlaubt). Jetzt
`token_hash` mit SHA-256. Bewusst **nicht bcrypt**: der Lookup geht ueber
Gleichheit, ein gesalzener, absichtlich langsamer Hash liesse sich gar nicht
nachschlagen - und noetig ist er nicht, weil `secrets.token_urlsafe(32)` bereits
256 Bit Zufall sind. bcrypt schuetzt Passwoerter davor, kurz und
menschengemacht zu sein; dieses Problem existiert hier nicht. Dieselbe
Behandlung fuer `user_tokens` (Reset/Bestaetigung/Einladung).

Die Migration hasht Bestandszeilen und entfernt danach die Klartextspalte -
**niemand wird ausgeloggt**, Cookie, iOS-App und HA-Header gelten weiter
(empirisch gegen echtes Postgres verifiziert).

### Passwort-Reset

`POST /api/auth/password-reset/request` antwortet **immer** 204 - auch bei
unbekanntem Konto, fehlender/unbestaetigter Adresse, ausgeschaltetem SMTP oder
Rate-Limit. Jede Unterscheidung waere ein Verzeichnis aller Nutzernamen und
Adressen. Was wirklich passiert ist, steht im Versandprotokoll (nur fuer
Admins). Rate-Limit: 3 Anfragen pro Konto und Stunde plus eine globale
Obergrenze, ueber vorhandene Tabellen gezaehlt statt mit `slowapi` o.ae. Das
offene Limit auf `/login` und `/register` bleibt davon unberuehrt.

Nur eine **bestaetigte** Adresse darf zuruecksetzen - sonst haette ein
Tippfehler einem Fremden einen gueltigen Token fuer ein fremdes Konto in die
Hand gegeben.

**Beim Einloesen werden ALLE `auth_tokens` des Nutzers geloescht** (ebenso beim
eigenen Passwortwechsel). Waere das Konto uebernommen worden, liefe die fremde
Sitzung sonst weiter. Konsequenz in genau dieser App: der
HA-`rest_command`-Token stirbt mit - darauf weisen Mail, Bestaetigungsseite und
Einstellungen ausdruecklich hin.

**Seit 0.14.1 gibt `PUT /api/auth/password` den neuen Token zurueck** (200 mit
`{token, user}` statt 204). Die frische Sitzung wurde vorher nur als Cookie
ausgestellt, was allein der Web-Oberflaeche half; ein Bearer-Client hatte seinen
Token gerade selbst entwertet, bekam keinen neuen und musste sich mit dem neuen
Passwort ein zweites Mal anmelden, obwohl die Sitzung serverseitig schon
existierte. Beim ZURUECKSETZEN bleibt es bewusst bei 204 ohne Token: dort ist
der Aufrufer per Definition nicht angemeldet, ein Token in der Antwort wuerde
den Reset-Link zu einem vollwertigen Anmeldeweg machen. Die saubere Alternative
waeren typisierte, benannte API-Tokens (`kind: session | api`), die einen Reset
ueberleben - eine eigene Baustelle, bewusst nicht hier mit reingezogen.

Reset- und Bestaetigungsseite loesen **nichts per GET aus**: der Link oeffnet
eine Seite, gesetzt wird per POST. Mail-Scanner rufen Links beim Vorschauen
automatisch ab und wuerden den Token sonst verbrauchen (deshalb unterscheidet
`check_user_token` auch "bereits verwendet" von "ungueltig" - das ist der
haeufigste Supportfall).

### Anmeldung mit Nutzername ODER E-Mail

`_find_user_by_login()`: Nutzername exakt zuerst (das ist die Identitaet), dann
die Adresse ueber `lower()` - der Unique-Index laeuft ebenfalls ueber
`lower(email)`, sonst scheitert die Anmeldung an einem grossgeschriebenen
Anfangsbuchstaben aus der Autovervollstaendigung. Das API-Feld heisst weiterhin
`username`, damit iOS-App und HA-Login unveraendert funktionieren.

### Mail-Vorlagen: EINE statt neun

`templates/emails/layout.html` + `.txt`; jede Mail liefert nur ein kleines
Modell (`mailer.Mail`: Ueberschrift, Absaetze, optionaler Knopf, Wertetabelle,
Schlusshinweis). Neun eigene Vorlagen mit je HTML- und Textfassung waeren
achtzehn Dateien, die auseinanderlaufen. Immer **beide** Fassungen
(`multipart/alternative`) - reiner HTML-Versand erhoeht die Spam-Bewertung
deutlich.

**Autoescaping nur fuer `.html`** (`select_autoescape(enabled_extensions=("html",))`):
global eingeschaltet landen in der Textfassung HTML-Entities, aus einem
Anfuehrungszeichen wird `&#34;`. Genau das ist im Test aufgefallen.

Mails gehen in der Sprache des **Empfaengers** raus, nicht des Ausloesers -
dafuer `i18n.language_context()`, ein Kontextmanager, der die ContextVar
danach zurueckstellt (ohne das wuerde ein Versand mitten in einem Request die
Sprache fuer den Rest der Antwort umstellen).

### Benachrichtigungen (`notifications.py`)

Zwei Ausloeserarten:

* **Ereignisgetrieben** aus `webdav_backup.py` und `myskoda_poller.py` - beide
  merken sich `previous_status` VOR dem Ueberschreiben und melden nur den
  **Uebergang** nach "kaputt". Sonst kaeme bei einem dauerhaft falschen
  Passwort taeglich dieselbe Mail. Beim MyŠkoda-Poller ausserdem nur
  `auth_error`: ein einzelner Netzwerkfehler heilt beim naechsten Abruf von
  selbst, `rate_limited` ist normal - beides waere reines Rauschen.
* **Zeitgesteuert** ueber `run_due_notifications()` im Scheduler (Takt 15 min,
  wie das WebDAV-Backup): Ablaufwarnung des API-Keys (14/7/1 Tage),
  Prüf-Sammelmeldung (pro Nutzer aus/taeglich/woechentlich), Monatsbericht.

**Anhaltende Abruffehler (seit v0.56.3):** `_run_stalled_sources()` im selben
Takt meldet eine eingeschaltete automatische Quelle (MyŠkoda, BMW, VW-Datenportal,
Renault), die seit `STALLED_AFTER` (24 h) auf `error` oder `rate_limited`
steht - einmal je Stoerung, Merker `stalled_since`/`stalled_notified_at`
(`models.SourceHealthMixin`), geleert bei jedem anderen Status. Anlass: der
Umzug des VW-Datenportals (16.11.2026) lief eine Woche als stiller `error`
("kein JSON"), gemeldet wurde erst der Anmeldefehler danach. Gemessen ab dem
ersten Scheduler-Lauf, der den Fehler sieht; die Poller selbst bleiben
unberuehrt. Status mit eigener Sofort-Mail sind bewusst ausgenommen.

Die Merkerspalten (`last_failure_notified_at`, `api_key_expiry_notified_days`,
`last_review_digest_at`, `last_monthly_report_at`) sind nicht optional: ohne sie
ginge dieselbe Mail viertelstuendlich erneut raus. Auch wenn nichts zu melden
ist, wird der Zeitstempel fortgeschrieben.

Der Monatsbericht ruft `routers/stats.py::stats_summary()` als gewoehnliche
Funktion auf (Depends-Parameter explizit uebergeben), damit Mail und Dashboard
nicht unterschiedliche Zahlen zeigen koennen.

### Web-UI

Neue Unterseite `/email` (Admin: SMTP, Testmail, Protokoll) als vierte Kachel.
Neue Klappabschnitte "Mein Konto" (Adresse, Bestaetigungsstatus, **eigenes
Passwort aendern** - gab es vorher gar nicht) und "Benachrichtigungen" in den
Einstellungen. Benutzerverwaltung um E-Mail-Spalte, Bearbeiten und Einladen
erweitert. Oeffentliche Seiten `/forgot-password`, `/reset-password`,
`/verify-email` - wie alle Seiten genau eine Ebene unter der Basis (Ingress).

## Verschluesselung personenbezogener Daten (`crypto.py`, ab 2026-09-09)

Ausloeser: der Nutzer will den Server oeffentlich (Nginx-Reverse-Proxy statt
nur Heimnetz) erreichbar machen und wollte dafuer DSGVO-konform absichern,
idealerweise so, dass er selbst als Betreiber keinen Zugriff auf die
personenbezogenen Daten anderer/eigener Nutzer hat. Echtes Zero-Knowledge
(clientseitige Verschluesselung, Schluessel verlaesst nie das Nutzergeraet)
wurde bewusst VERWORFEN, weil es die Kern-Architektur der App sprengen wuerde:
Geo-Matching (`match_location`), die komplette Statistik-Aggregation
(`stats.py`, `consumption.py`), das server-seitige Offline-Reverse-Geocoding
und vor allem der Home-Assistant-Push sowie der MyŠkoda-Poller (beide senden
rohes JSON direkt an die API, ohne verschluesselnden Client dazwischen)
brauchen Klartext-Zugriff auf dem Server. Umgesetzt ist stattdessen
**Verschluesselung at rest gegen Diebstahl von DB-Dump/Backup/Datentraeger**
(z.B. wenn der Hoster/VPS-Anbieter oder wer auch immer ein Backup abgreift) -
**ausdruecklich NICHT** ein Schutz davor, dass der Betreiber (wer den
laufenden Server-Prozess kontrolliert) die Daten technisch einsehen koennte,
denn der Schluessel liegt im Server-Environment und der Server entschluesselt
noch waehrend jedes Requests transparent. Diese Grenze steht auch als
Docstring in `crypto.py`, damit sie nicht in Vergessenheit geraet.

**Umfang (bewusst NICHT alles auf einmal):** verschluesselt sind die
GPS-Koordinaten (`ChargingSession.latitude/longitude`,
`ChargingLocation.latitude/longitude` - der schaerfste Fall ist ein Ladeort
namens "Zuhause"), `ChargingSession.notes` und `.geocoded_place`,
`ChargingLocation.name` und `Vehicle.name` (reine Anzeigelabels), sowie die
drei bisher als Klartext-Secrets dokumentierten Zugangsdaten
`SmtpConfig.password`, `WebdavBackupConfig.password` und
`MySkodaConfig.api_key` (**Update 2026-09-09, spaeter am selben Tag:**
urspruenglich als eigener, spaeterer Schritt vorgesehen - inzwischen erledigt,
da keine SQL-Filterung/Unique-Constraint auf diesen Feldern liegt, also
keinen Blind-Index braucht, genau wie die GPS-Spalten).

**NICHT verschluesselt, bewusst, wegen SQL-Gleichheitsvergleich/
Unique-Constraint:** `Vehicle.external_id` (HA-Push in `routers/sessions.py`
UND Dublettencheck in `routers/vehicles.py` fragen exakt per SQL danach ab,
zusaetzlich eindeutig pro Nutzer), `Provider.name` (Dublettencheck in
`routers/providers.py::create_provider` sowie eindeutig pro Nutzer, siehe
Abschnitt "Pro-Nutzer-Datentrennung" weiter oben), `User.email` (haengt am
funktionalen `lower(email)`-Unique-Index fuer den Login/Reset-Lookup, siehe
Abschnitt "Authentifizierung") und `User.username` (Login-Lookup, global
eindeutig). Fernet ist NICHT deterministisch (Zufalls-IV) - zwei
Verschluesselungen desselben Klartexts ergeben unterschiedlichen Ciphertext,
also wuerden sowohl ein `WHERE spalte = :wert`-Vergleich als auch ein
DB-Unique-Constraint auf der verschluesselten Spalte einfach aufhoeren zu
funktionieren (der Login wuerde bei jedem Versuch fehlschlagen bzw. der
HA-Push jedes Fahrzeug mit 404 quittieren). Eine Loesung dafuer waere ein
zusaetzlicher, DETERMINISTISCHER Blind-Index (z.B. HMAC-SHA256 mit einem aus
`FIELD_ENCRYPTION_KEY` abgeleiteten Schluessel, in einer eigenen Spalte
`*_lookup_hash`, Unique-Constraint/WHERE-Abfragen laufen dann ueber diese
Hash-Spalte statt ueber den Klartext) - eigenstaendige, groessere
Baustelle, noch nicht umgesetzt.

**`ChargingLocation.name`/`Provider.name` und SQL `ORDER BY`:** beide Listen
waren vorher per SQL `ORDER BY name` sortiert - Ciphertext sortiert sich
nicht alphabetisch. `Provider.name` bleibt unverschluesselt (siehe oben),
`routers/providers.py::list_providers` sortiert also weiterhin per SQL.
`ChargingLocation.name` ist jetzt verschluesselt, `routers/locations.py::
list_locations` sortiert deshalb seither in Python nach dem Laden
(`sorted(locations, key=lambda loc: loc.name)`) - bei der ueblichen
Groessenordnung (Ladeorte eines einzelnen Nutzers) unkritisch.

**Update 2026-09-09, DSGVO-Vollpruefung (dritte Runde am selben Tag):** Auf
Nutzeranfrage alle verbliebenen Klartextfelder systematisch durchgegangen -
zwei Kategorien gefunden, die beim zweiten Schritt (Secrets) uebersehen
wurden, plus eine bewusst wieder verworfene dritte:

- **Uebersehen, jetzt nachgezogen:** `Provider.notes` (Freitext, gleiches
  Risiko wie `ChargingSession.notes`), `WebdavBackupConfig.url`/`.username`
  (Cloud-Adressen wie Nextcloud enthalten oft den eigenen Kontonamen im Pfad,
  z.B. `.../files/<username>/...`), `MySkodaConfig.vin` (die
  Fahrzeug-Identifizierungsnummer - ein weltweit eindeutiger, ueber
  Zulassungs-/Versicherungsdaten auf eine Person rueckfuehrbarer
  Identifikator), `MySkodaConfig.open_latitude/open_longitude` (dieselbe
  GPS-Position wie `ChargingSession.latitude/longitude`, nur als
  Zwischenspeicher fuer den noch laufenden Vorgang - eine Inkonsistenz: der
  fertige Datensatz war geschuetzt, die Kopie im Zwischenzustand nicht) und
  `MySkodaLogEntry.payload` (komplette Rohantwort der MyŠkoda-API inkl. GPS/
  VIN/SoC, Standard `log_raw_payload=True`, bis zu `LOG_MAX_ENTRIES` Zeilen
  pro Fahrzeug - der mit Abstand groesste zusammenhaengende Bestand an
  Rohdaten in der App und vermutlich die groesste Einzel-Angriffsflaeche vor
  dieser Aenderung).

  **Versteckte Nebenwirkung beim VIN gefunden und mitkorrigiert:**
  `myskoda_poller.py::_create_session()` (seit v0.39.0
  `charge_detection.create_session()`, Praefix je Quelle) baute die
  `external_session_id` als `f"myskoda-{config.vin}-{start_time}"` - waere
  die VIN trotz verschluesselter `vin`-Spalte ueber dieses zweite, fuer den
  Dublettencheck zwingend unverschluesselte Feld wieder im Klartext gelandet
  (dieselbe Kategorie wie `Vehicle.external_id`/`Provider.name` oben - ein
  exakter SQL-Gleichheitsvergleich braucht Klartext bzw. deterministischen
  Wert). Umgestellt auf `f"myskoda-{vehicle.id}-{start_time}"` -
  `Vehicle.id` ist ebenso pro Fahrzeug eindeutig, aber die interne UUID ist
  kein personenbezogenes Datum. Format vorher `myskoda-<FIN>-<Startzeit>`,
  siehe Abschnitt "MyŠkoda Public API" weiter oben. Rein additive Aenderung
  fuer neu angelegte Sessions - Bestandszeilen mit dem alten Format bleiben
  unangetastet und kollidieren nicht mit dem neuen Schema.

- **Bewusst NICHT verschluesselt, obwohl technisch moeglich gewesen waere:**
  `UserToken.email` (bei `EMAIL_VERIFY`) und `EmailLogEntry.to_address` -
  beide sind zum Zeitpunkt des Schreibens IMMER eine exakte Kopie eines
  bereits existierenden `User.email`-Werts (verifiziert im Code:
  `routers/auth.py` setzt `user.email = payload.email` bzw. legt den
  `User`-Datensatz mit `email=payload.email` an, JEWEILS bevor der
  zugehoerige Token/die Mail erzeugt wird - `UserToken.email`/
  `EmailLogEntry.to_address` sind also nie ein GEGENUEBER `User.email`
  unabhaengiger Wert). Da `User.email` selbst aus den oben genannten
  Login-/Reset-Lookup-Gruenden zwingend Klartext bleiben muss, wuerde das
  Verschluesseln der beiden Kopien keinen zusaetzlichen Schutz bringen - die
  Adresse waere ueber `users.email` ohnehin trivial einsehbar. Reiner
  Mehraufwand ohne Sicherheitsgewinn, deshalb bewusst ausgelassen.

**Mechanik:** `crypto.py` haelt Fernet (`cryptography`-Paket, AES-128-CBC +
HMAC, inkl. Zeitstempel und Authentifizierung) als `EncryptedString`/
`EncryptedFloat` (`TypeDecorator`, impl `Text`) - Router/Schemas/ORM-Code
sehen weiterhin normale Python-`str`/`float`, in der DB liegt nur Ciphertext.
Dadurch war praktisch **kein Code ausserhalb von `models.py` zu aendern**:
`match_location()` (Haversine) rechnet schon in Python nach dem ORM-Load,
`backup.py` liest/schreibt ausschliesslich ueber die ORM-Objekte - beides
transparent weiter funktionsfaehig.

**Schluessel:** `FIELD_ENCRYPTION_KEY`, ausschliesslich Umgebungsvariable,
NIEMALS in der DB oder unter `/config` - genau das waere sonst im selben
Backup wie die verschluesselten Daten und der Schutz waere wirkungslos.

**Update 2026-09-09 (kippt einen Teil der urspruenglichen Entscheidung, noch
am selben Tag): Verschluesselung ist bewusst OPT-IN, keine Pflicht.**
Urspruenglich verweigerte die App den Start komplett ohne gesetzten
Schluessel (`crypto.require_key()`) - das wurde noch am selben Tag revidiert,
weil ein grosser Teil der Nutzer den Server rein im eigenen Heimnetz betreibt
und dort weder das DSGVO-Thema noch den Aufwand (Schluessel generieren,
sicher verwahren, bei Verlust sind die Felder futsch) braucht. Jetzt: fehlt
`FIELD_ENCRYPTION_KEY` komplett, verhalten sich `EncryptedString`/
`EncryptedFloat` (`crypto.py`) wie ganz normale String/Float-Spalten -
`crypto.is_enabled()` haelt diesen Zustand fest, `encrypt_str()`/
`decrypt_str()` verzweigen intern darauf (No-Op-Passthrough ohne Schluessel).
`main.py` ruft dafuer nur noch `crypto.check_configured()` auf - validiert
das FORMAT eines GESETZTEN Schluessels (verweigert den Start bei einem
kaputten Wert), verlangt aber keine Anwesenheit mehr.

**Einmal aktiviert, bleibt es aktiviert** - genau das ist der Haken am
Opt-in: wird der Schluessel NACH bereits erfolgter Verschluesselung wieder
entfernt, waeren die betroffenen Werte ohne ihn nicht mehr lesbar. Dagegen
prueft `database.py::_check_no_orphaned_ciphertext()` bei JEDEM
Migrationslauf (nicht nur beim ersten): findet sich in einer der sechs
betroffenen Spalten ein Wert mit dem Fernet-Praefix `gAAAAA` (siehe
`crypto.FERNET_PREFIX`, rein String-basiert per `LIKE`, damit der Check auch
OHNE Schluessel funktioniert) WAEHREND kein Schluessel gesetzt ist, verweigert
die App den Start mit einer klaren Fehlermeldung, statt kaputte/falsche Werte
durch API oder Web-UI auszuliefern. Web-UI zeigt den aktuellen Zustand als
Badge unten in den Einstellungen (🔒/🔓, `encryption_enabled` im
Template-Kontext von `main.py::_page()`), `/health` liefert ihn zusaetzlich
als `field_encryption` im JSON.

**Migration Bestandsdaten** (`database.py::run_light_migrations()`): laeuft
wie alle anderen leichten Migrationen bei jedem Container-Start und ist
idempotent, in zwei getrennten Schritten. **Schritt 1** (immer, unabhaengig
vom Schluessel): fuer die GPS-Spalten (bisher `DOUBLE PRECISION`) wird der
Spaltentyp per Umbenennungs-Trick (neue VARCHAR-Spalte, Python-seitig pro
Zeile befuellen ueber `crypto.encrypt_str()` - verschluesselt NUR, wenn
`is_enabled()`, sonst reiner Passthrough -, alte Spalte droppen, neue
umbenennen - gleiches Muster wie schon bei der
`auth_tokens.token`->`token_hash`-Migration) auf Text umgestellt, WEIL das
Modell (`models.py`) so oder so eine Text-Spalte erwartet, ob verschluesselt
oder nicht; `not_null=True` bei `ChargingLocation.latitude/longitude` haelt
die urspruengliche NOT-NULL-Eigenschaft ueber den Umbau hinweg aufrecht.
**Schritt 2** (`_encrypt_pending_plaintext()`, No-Op ohne Schluessel): fuer
alle sechs Spalten (die vier GPS- plus `notes`/`geocoded_place`, die schon
vorher VARCHAR/TEXT waren) werden noch unverschluesselte Bestandswerte
nachtraeglich verschluesselt, erkannt ueber `crypto.is_encrypted()`
(Praefix-Check) statt Entschluesselungsversuch. Das deckt auch den Fall
"Schluessel wird ERST NACH einer Weile aktiviert" ab: bis dahin angesammelte
Klartextwerte (inkl. GPS, das laengst zu VARCHAR migriert war) werden beim
naechsten Start mit gesetztem Schluessel automatisch nachverschluesselt. Auf
einer komplett neuen Installation legt `create_all()` die GPS-Spalten direkt
als VARCHAR an, Schritt 1 ist dort ein No-Op. **Vor dem Einsatz auf der
echten Installation unbedingt gegen eine Kopie der Produktiv-DB testen** -
eine fehlgeschlagene Verschluesselung von Bestandsdaten ist nicht trivial
rueckgaengig zu machen.

**Bekannte Einschraenkung, unbedingt beachten:** Der eingebaute Export
(`routers/backup.py`) und das automatische WebDAV-Backup liefern weiterhin
**Klartext-CSV** - die ORM-Objekte werden beim Export ganz normal entschluesselt
gelesen (das ist fuer das dokumentierte Ziel "portables, menschenlesbares
Backup" auch richtig so). Landet dieses Backup auf fremder Infrastruktur
(z.B. WebDAV auf einer nicht selbst kontrollierten Nextcloud-Instanz), liegen
GPS-Koordinaten und Notizen dort wieder im Klartext - die
Feld-Verschluesselung schuetzt nur die laufende Datenbank/deren
Rohdatentraeger, nicht das CSV-Backup. Bewusst nicht in diesem ersten Schritt
geloest (wuerde das dokumentierte, restore-faehige CSV-Format aendern);
Kandidat fuer einen spaeteren Schritt waere ein optional verschluesseltes
ZIP (z.B. Passwort-geschuetzt) speziell fuer den WebDAV-Weg.

## Sync: Grabsteine fuer geloeschte Datensaetze (`sync.py`, `routers/sync.py`, ab 2026-09-20, v0.22.0)

Beide Apps spiegeln die vier Kern-Entitaeten lokal (SwiftData bzw. Room). Eine
Loeschung auf dem Server - ueber die Web-UI, ein zweites Geraet, einen anderen
Client - kam dort bis v0.22.0 **nie** an: die Apps hatten das Aufraeumen
ausdruecklich abgeschaltet (`removeVanishedMirrors()` war ein leerer Rumpf) und
lebten stattdessen mit "Geisterzeilen".

**Das war richtig so, und der Grund gilt weiter:** aus der ABWESENHEIT einer
Zeile in einer Pull-Antwort darf man nicht auf eine Loeschung schliessen. Ein
Serverfehler, eine unerwartet leere Antwort oder ein Fehler in der
ID-Aufloesung beim vorangegangenen Push sehen genauso aus - und haetten still
und unwiderruflich lokale Ladevorgaenge vernichtet.

Die Loesung ist deshalb nicht, jene Pruefung wieder einzuschalten, sondern ein
**positives** Signal: `models.DeletedRecord` haelt pro geloeschter Zeile einen
Grabstein (`entity_type`, `entity_id`, `deleted_at`, `user_id`), angelegt in
`sync.record_deletion()` direkt VOR dem `db.delete()` und im selben Commit -
sonst gaebe es den Zustand "Zeile weg, Grabstein fehlt", also genau die Luecke,
die der Mechanismus schliessen soll. `GET /api/sync/deletions?since=` liefert
sie.

**Bewusst ohne Ablauf/Aufraeum-Job.** Eine Zeile ist ein paar Dutzend Byte, und
ein zu frueh entfernter Grabstein bringt die Geisterzeile still zurueck (ein
Geraet, das laenger offline war als die Frist, saehe die Loeschung nie). Der
Bestand waechst mit der Anzahl LOESCHUNGEN, nicht mit der Datenmenge.

**Der Cursor ist ein roher String, kein Datum.** `server_time` wird von den Apps
unveraendert zurueckgeschickt. Grund: der Server schreibt naive UTC-Zeitstempel
(`datetime.utcnow()`), die Datums-Decoder beider Apps deuten einen Zeitstempel
ohne Zone aber als LOKALE Zeit (bewusst, siehe `APIClient.swift` - fuer
`start_time` ist das richtig). Einmal hin- und zurueckgewandelt waere der Cursor
um den Zeitzonen-Offset verschoben und wuerde Loeschungen ueberspringen. Als
unveraenderte Zeichenkette kann das nicht passieren. `server_time` wird
ausserdem VOR der Abfrage genommen: ein Grabstein, der waehrenddessen entsteht,
faellt dann ins naechste Fenster statt zwischen beide.

**Der Grabstein gewinnt, auch gegen `isDirty`.** Die Zeile existiert auf dem
Server nicht mehr, ein Push darauf liefe in ein 404, und sie stehenzulassen
braechte die Geisterzeile zurueck. Die Apps setzen ihren Cursor erst NACH dem
erfolgreichen Anwenden - eine bereits geloeschte Zeile erneut zu loeschen ist
folgenlos, eine verpasste Loeschung waere dauerhaft. Gegen einen Server aelter
als v0.22.0 (404 auf den Endpunkt) verhalten sich beide Apps wie bisher, statt
den ganzen Sync als fehlgeschlagen zu melden.

**Was bewusst NICHT umgesetzt ist: ein Delta-Pull fuer Aenderungen.** Naechster
Gedanke waere, auch die vier Listen nur noch inkrementell zu holen
(`?since=`, `updated_at` liegt auf `ChargingSession` schon vor). Bei den
Ladevorgaengen geht das aber nicht ohne Weiteres: `consumption.py` berechnet
den Verbrauch aus der KETTE (Vorgaenger, Vollladungs-Intervalle), eine
Aenderung an einem Vorgang aendert also die Werte seiner Nachbarn mit, ohne
deren `updated_at` anzufassen. Ein Delta-Pull wuerde dort veraltete
Verbrauchswerte stehen lassen. Die Volluebertragung bleibt deshalb - sie ist
seit dem Limit-Fix (siehe unten) ohnehin erst vollstaendig.

**Nutzer loeschen:** `_purge_owned_data()` in `routers/auth.py` raeumt die
Grabsteine mit weg - sie haengen per Fremdschluessel am Nutzer, eine
verbliebene Zeile liesse das Loeschen des Kontos an Postgres scheitern (genau
der Fehlertyp, der 2026-09-09 schon einmal in der Admin-Loeschfunktion steckte).

## Dublettenschutz beim Anlegen (`idempotency.py`, ab 2026-11-05, v0.51.0)

Die Apps speichern im Server-Modus zuerst lokal und laden beim Sync hoch
(Offline-Puffer, siehe `AppRepository`). Geht die Antwort auf ein POST verloren,
bleibt die lokale Zeile "dirty" ohne `serverId` und wird beim naechsten Sync
erneut angelegt - vorher eine echte Dublettenquelle. Jetzt schicken die Apps
ihre lokale UUID als Header `Idempotency-Key`; die zehn Anlage-Endpunkte
(Fahrzeuge, Anbieter, Gebuehren, Ladeorte, Ladevorgaenge, Fahrzeugkosten,
Erinnerungen, Erstattungssaetze, Reifensaetze, Profilmessungen) liefern zu einem
bekannten Schluessel die schon angelegte Zeile zurueck (201, gleiche Antwort).
Tabelle `idempotency_keys` (`user_id`, `entity_type` = `__tablename__`, `key`,
`entity_id`), angelegt per `create_all()`, im selben Commit wie die Zeile,
ohne Ablauf; `_purge_owned_data()` loescht sie mit. Ist die Zeile inzwischen
geloescht, wird neu angelegt. Ohne Header unveraendert (Web, HA). **Keine
Versionssperre in den Apps:** ein aelterer Server ignoriert den Header, der
Schutz fehlt dann nur. Tests: `tests/test_idempotency.py`.

**Reifen offline (iOS 1.18.0, Android 1.11):** Reifensaetze und Profilmessungen
sind nicht Teil des lokalen Spiegels (siehe "Reifensaetze"). Statt sie dort
aufzunehmen, haben beide Apps eine kleine Warteschlange (`TireOutbox`) fuer
Anlegen/Aendern/Loeschen, die ohne Netz greift, als "wartet auf Upload"
angezeigt und beim naechsten Sync abgearbeitet wird - mit demselben Header.

## Paginierung von `GET /api/sessions` (Fix 2026-09-20, v0.22.0)

Der Endpunkt hatte `limit: int = Query(default=200, le=1000)` - und **kein
einziger Client** hat je einen Wert mitgeschickt: Web-UI (`sessions.html`),
iOS (`APIClient.swift`), Android (`ApiClient.kt`). Wer mehr als 200
Ladevorgaenge hatte (nach einem Spritmonitor-Import schnell der Fall), sah
ueberall nur die neuesten 200, ohne Hinweis und ohne Weg zu den aelteren; die
Apps spiegelten sie entsprechend nie. Dass die Statistik trotzdem die
vollstaendigen Zahlen zeigte (`routers/stats.py` aggregiert serverseitig ueber
alle Vorgaenge), machte die Luecke besonders schwer zu bemerken. Betraf auch
die Kartenansicht, die ihre Punkte aus demselben Endpunkt zieht.

Jetzt: **ohne Angabe die vollstaendige Ergebnismenge**, `limit` (1..5000) und
`offset` optional fuer seitenweises Laden. Unbegrenzt ist hier vertretbar, weil
`attach_consumption()` ohnehin die KOMPLETTE Fahrzeughistorie laedt (die
Verbrauchskette braucht sie) - ein Limit auf der Ergebnismenge hat die
eigentliche Arbeit also noch nie gespart. Die Clients mussten dafuer nicht
angefasst werden: sie schickten ja nie einen Wert.

## Logo (`design/logo/`, ab 2026-11-13, v0.53.0)

Seit 0.53.0 ist das Logo „Saeule laedt Auto“ (Entwurf aus Lademonitor-App PR
#53, Quell-SVGs in `design/logo/saeule-auto/`). `design/logo/icons.py` ist die
EINZIGE Stelle, aus der Icons entstehen - auch fuer die anderen vier Repos
(`--ios`, `--android`, `--ha`, `--addon`; Android ruft es ueber
`tools/generate_icons.py` auf). Die alten Entwuerfe (`build.py`, `parts.py`,
`out/`, Variante 17) bleiben nur als Archiv. Markenfarbe `--brand` = Tuerkis
`#5EEAD4` (vorher Gruen `#3bf07c`). Das PWA-Manifest hat seitdem ein eigenes
maskierbares Icon (`icon-maskable-512.png`), die gerundete Kachel wurde von der
Maske angeschnitten.

## PWA: installierbare Web-Oberflaeche (ab 2026-09-20, v0.22.0)

`icon-192.png`/`icon-512.png` lagen seit dem Logo-Wechsel (v0.18.0) im Repo und
der Changelog sprach von "PWA-Installation" - es gab aber **weder ein Manifest
noch einen Service Worker**, die Oberflaeche war also nirgends installierbar.

Beide liegen bewusst auf OBERSTER Ebene (`main.py::web_app_manifest()`,
`service_worker()`), nicht unter `/static/`:

- Beim Manifest werden `start_url`/`scope` relativ zur Adresse DES MANIFESTS
  aufgeloest - unter `/static/manifest.webmanifest` waere der Geltungsbereich
  der App `/static/`, ein Start landete im Dateiverzeichnis.
- Der Service Worker gilt standardmaessig nur fuer sein eigenes Verzeichnis;
  aus `/static/` heraus deckte er die App gar nicht ab.

Inhalte ausschliesslich relativ (`.`, `static/...`), damit beides am
Domain-Root UND unter dem HA-Ingress-Unterpfad aufgeht. Beide Routen sind ohne
Anmeldung erreichbar: der Browser holt das Manifest teils ohne die Cookies der
Seite, und die Login-Seite soll installierbar sein.

**Der Service Worker cacht bewusst NICHTS** (`static/sw.js`) - er existiert
allein, weil Browser eine Installierbarkeit ohne ihn nicht anerkennen. Die App
ist auf "nichts Veraltetes ausliefern" gebaut (`no-store` auf HTML, `no-cache`
plus `?v=` auf statischen Dateien); ein cachender Worker waere eine dritte
Cache-Ebene und die einzige, die ein Nutzer nicht mit einem Neuladen loswird -
genau der Fehler, der 2026-09-06 schon einmal teuer war. Offline-Faehigkeit ist
ohnehin kein Ziel: die Seiten werden serverseitig gerendert. Dafuer gibt es die
beiden Apps mit lokalem Speicher.

## Tests (`backend/tests/`, ab 2026-09-20, v0.22.0)

Bis dahin gab es in KEINEM der fuenf Repos einen einzigen automatisierten Test.
Jetzt pytest gegen ein SQLite-in-memory, ohne Container, plus
`.github/workflows/tests.yml`. Abgedeckt sind bewusst die Stellen, an denen
dieses Projekt real gestolpert ist:

- `test_consumption.py` - die fuenfstufige Fallback-Kette, je Methode ein Fall,
  der sie ausloesen MUSS, plus die Faelle, in denen es `unavailable` bleiben
  muss (kein Vorgaenger, fallender Kilometerstand, fehlende Energie).
- `test_backdating.py` - `_backdated_start()` samt beider Waechter, nachgebaut
  an den echten DC-Vorgaengen vom 05./06.09.2026.
- `test_backup_roundtrip.py` - Export/Import inkl. der beiden Fehler von
  2026-08-31 (Import in ein zweites Konto; Idempotenz des Fixes dafuer).
- `test_sessions_api.py` - die 200er-Grenze als Regressionstest.
- `test_sync_deletions.py` - Grabsteine je Entitaet, `since`-Fenster (auch mit
  zeitzonenbehaftetem Cursor), Trennung pro Nutzer.
- `test_web_pages.py` - Manifest/Service Worker/Karten- und Reifenseite, inkl.
  der Pruefung auf ausschliesslich relative Pfade (Ingress).
- `test_battery.py` - scheinbare Kapazitaet/Verlust, Ausschluss geschaetzter
  Energie, Akku-Index unabhaengig vom AC/DC-Mix.
- `test_tires.py` - Zuordnung von Fahrten zu Reifensaetzen (inkl. der Fahrt
  ueber einen Wechsel hinweg) und die temperaturbereinigte Rechnung: aus
  synthetischen Daten mit bekanntem Aufschlag muss genau dieser wieder
  herauskommen, aus Daten ohne Aufschlag trotz getrennter Temperaturbaender
  keiner.
- `test_tire_dot_tread.py` - DOT-Parsing/-Alter, Profilmessungen inkl.
  Messung beider Saetze beim Wechsel und Minimum aus den Einzelwerten.
- `test_bmw_cardata.py` - BMW CarData gegen einen nachgebauten BMW-Dienst:
  PKCE und Geraetecode, Auswertung der Ladehistorie, Dubletten, Fenster und
  Kontingent, Trennung pro Nutzer.
- `test_vw_data_act.py` - VW-Datenportal gegen ein nachgebautes Portal:
  Login-Varianten, Auswertung der Datensaetze (Enum-Index, Berichtskopien,
  flaches Format), ZIP-Cursor, Ladevorgang mit gemessener Energie, Fehler.
- `test_renault.py` - Renault gegen einen nachgebauten Gigya-/Kamereon-Dienst:
  Auswertung der Antworten, Anmeldung inkl. Zwei-Faktor-Code und
  abgelaufenem Token, Ladevorgang samt Zusatzabrufen, Kontingent, nicht
  unterstuetzte Endpunkte, API-Ablauf, Trennung pro Nutzer.
- `test_charge_detection.py` - gemeinsame Ladeerkennung mit Energiezaehler
  (Gesamt- und Je-Vorgang-Zaehler ergeben dasselbe) und Nacherkennung eines
  kurzen Vorgangs ueber den Zaehler.
- `test_review.py` - Jahres-/Monatsrueckblick nach dem Vertrag (km mit Anker,
  Kosten inkl. Gebuehren, Vorperiode, Ersparnis, jeder Rekord samt Schwellen
  und Gleichstand), Vergleichsfahrzeug und Jahresmail inkl. Merker.
- `test_home_solar.py` - gemessene Kosten/Netzanteil im HA-Push (Vorrang vor
  dem Anbieterpreis, Preis-Gedaechtnis unangetastet, Kappung, Sensorwerte,
  Rundlauf ueber die API, `solar_kwh`).
- `test_session_merge.py` - mehrere Quellen je Fahrzeug: HA und Poller in
  beiden Reihenfolgen, wiederholter Push, bestaetigter Vorgang, zwei getrennte
  Ladungen, gemessene kWh (BMW) vor geschaetzten, VW-Zaehler als Schaetzung,
  einmalige Umstellung der Bestandsvorgaenge.
- `test_myskoda_trips.py` - Fahrtenstatistik: Summe km / Summe Fahrzeit,
  anteilige Fahrt ueber einen Ladestopp, km-Stand aus der letzten Fahrt (nicht
  bei laufender Fahrt, nach Dateiende oder ohne Uhrzeit), Abdeckungs-Hinweis.
- `test_myskoda_import.py` - MySkoda-Abgleich an nachgebauten echten Faellen
  (Start-SoC 20, Sammeleintrag mit gemessenen und mit geschaetzten kWh, um 2 h
  verschobener Vorgang, verpasster Ladebeginn, neue Ladung, Hinweis statt
  Duplikat, zweiter Lauf, nur angehakte Aenderungen, Trennung pro Nutzer).

**Was bewusst NICHT getestet wird - und deshalb weiterhin von Hand gegen eine
Kopie der Produktiv-DB geprueft werden MUSS:**
`database.py::run_light_migrations()`. Das ist rohes, Postgres-eigenes SQL
(`information_schema`, `pg_constraint`, `ADD COLUMN IF NOT EXISTS`) und
scheitert auf SQLite schon an der Syntax; `conftest.py` ersetzt die Funktion
deshalb durch einen No-Op und baut die Tabellen direkt aus den Modellen. Die
Tests pruefen also das ZIEL-Schema, nicht den Weg dorthin - gerade bei der
Verschluesselungs-Migration ist das der gefaehrliche Teil. Ebenfalls offen: die
Kartenansicht hat ausser dem Ausliefern der Seite keine Tests (Leaflet-Logik im
Browser), und die vier uebrigen Repos haben weiterhin gar keine.

Zwei Dinge, die `conftest.py` bewusst tut und die man beim Erweitern kennen
sollte: SQLite prueft Fremdschluessel standardmaessig NICHT (ein `PRAGMA
foreign_keys=ON` schaltet das ein - ohne das waere der FK-Fehler in der
Loeschfunktion von 2026-09-09 gruen durchgelaufen), und der TestClient laeuft
ohne `with`, damit der `lifespan` und mit ihm die drei Hintergrund-Scheduler
nicht anspringen und nebenher auf derselben DB arbeiten.

## Verbrauch nach Aussentemperatur (`temperature.py`, ab 2026-09-21, v0.23.0)

Beantwortet fuer das eigene Fahrzeug, was sonst als Faustformel kursiert: wie
viel mehr braucht es im Winter. Drei Entscheidungen tragen den Rest.

**1. Wann die Temperatur gemessen wird: BEIM LADEBEGINN.** Das ist der Kern,
nicht ein Detail. `consumption.py` rechnet den Verbrauch eines Vorgangs N aus
der Strecke zwischen N-1 und N - der Wert beschreibt also eine FAHRT. Die endet
im Moment des Einsteckens; eine beim Ladeende gemessene Temperatur waere nach
Stunden an der Wallbox eine voellig andere. Deshalb merkt sich auch Home
Assistant den Wert beim `begin_charging_session` (wie SoC-Start und Lade-Art)
und der MyŠkoda-Poller in `MySkodaConfig.open_outside_temp_c`.

**2. Welche Temperatur zu welcher Fahrt gehoert: das Mittel beider Enden.**
`temp(N-1)` liegt ungefaehr am Anfang der Fahrt, `temp(N)` an ihrem Ende - also
das Mittel, wenn beide bekannt sind, sonst `temp(N)` allein. Fehlt `temp(N)`,
wird der Punkt verworfen statt auf `temp(N-1)` auszuweichen: zwischen dem
Einstecken davor und dieser Fahrt koennen Tage liegen. **Ausnahme seit
v0.24.1:** ein Wert vom Wetterdienst (`weather_daily`) ist bereits das Mittel
ueber genau diesen Zeitraum und wird unveraendert genommen - siehe
`temperature.py::_covers_the_whole_drive()` und den Abschnitt "Zeitraummittel
statt Punktwert".

**3. Gewichtet wird mit Kilometern**, wie beim Monatsdurchschnitt in
`routers/stats.py` - sonst zieht eine 5-km-Kurzstrecke mit unplausiblem Wert
eine ganze Temperaturklasse schief.

**Wo die Werte herkommen** (alle drei optional, alle drei gleichwertig):
Home-Assistant-Push (`schemas.AutoSessionPush.outside_temp_c`, ab
Lademonitor-HA 0.5.0), MyŠkoda-Poller (`myskoda.VehicleSnapshot.outside_temp_c`
- **unverifiziert**, ob die Public API sie ueberhaupt liefert; die Auswertung
klopft mehrere plausible Stellen ab und faellt sonst auf None zurueck, das
Debug-Protokoll zeigt das Ergebnis), oder von Hand im
Ladevorgangs-Formular.

**Nicht verschluesselt** (siehe crypto.py): eine Temperatur ist kein
personenbezogenes Datum, und die Auswertung filtert/sortiert per SQL danach.

**Wann bewusst NICHTS ausgewiesen wird.** Eine Ausgleichskurve erscheint erst
ab `MIN_POINTS_FOR_TREND` (5) Fahrten UND `MIN_TEMP_SPAN_FOR_TREND_C` (8 Grad)
Spannweite. Vier Punkte zwischen 18 und 20 Grad ergeben rechnerisch auch eine
Steigung - nur sagt die nichts ueber den Winter, und einer Zahl sieht man das
nicht an. Zusaetzlich steht `r2` dabei (wieviel der Streuung die Temperatur
ueberhaupt erklaert). Vorgaenge ohne Temperatur werden gezaehlt und unter dem
Diagramm genannt, statt sie stillschweigend wegzulassen - Bestandsdaten haben
naturgemaess keine.

**Jahreszeiten** sind meteorologisch (Monatsgrenzen, Nordhalbkugel) - eine
bewusste Vereinfachung; die Temperaturklassen daneben sind davon unabhaengig
und bleiben ueberall richtig.

**Regression von Hand** (fuenf Summen fuer eine Gerade) statt numpy/scipy:
scipy haengt zwar ueber `reverse_geocoder` ohnehin im Image, ist aber genau
das Paket, das beim Bauen fuer fremde Architekturen schon Aerger gemacht hat.

### Knickmodell statt einer Geraden (2026-09-22, v0.25.0)

Der Verbrauch ueber der Temperatur ist eine **Wanne, kein Hang**: unterhalb der
Komfortgrenze HEIZT das Fahrzeug, oberhalb KUEHLT es. Das sind zwei
verschiedene Verbraucher, nicht eine gemeinsame lineare Ursache. Eine einzelne
Gerade presst beide Aeste in eine Steigung und mittelt sie gegeneinander weg -
bei einem Datensatz mit viel Sommer und wenig Winter kommt dabei sogar das
falsche Vorzeichen heraus (an den echten Daten des Nutzers: +0,07 kWh/100 km je
Kelvin, also "je waermer desto durstiger").

**Warum zwei Geraden und keine Parabel:** die Parabel erzwingt symmetrische
Kruemmung um ihren Scheitel und biegt ausserhalb der Daten schnell ins
Unsinnige ab. Heiz- und Kuehlleistung wachsen dagegen jeweils ungefaehr linear
mit dem Abstand zur Komforttemperatur, und beide Aeste duerfen unterschiedlich
steil sein (Heizen kostet deutlich mehr als Kuehlen). Zwei Geraden bilden das
ab und bleiben erklaerbar: "je Grad kaelter X, je Grad waermer Y".

**Rechnung:** `y = a + s_kalt * min(x-b, 0) + s_warm * max(x-b, 0)`. Bei festem
Knickpunkt `b` ist das in den drei Unbekannten LINEAR, und weil die beiden
Basisfunktionen nie gleichzeitig ungleich null sind, faellt der Kreuzterm weg -
das 3x3-System loest sich von Hand auf (`_fit_at_breakpoint()`). `b` wird
deshalb aussen in 0,5-K-Schritten abgesucht (`_best_breakpoint()`) statt mit
einem Optimierer: genau das ist der Grund, warum hier weiterhin kein scipy
noetig ist.

**Das Wichtigere sind die Huerden**, nicht der Fit. Zwei zusaetzliche Parameter
passen IMMER besser; ohne sie waere das Ergebnis nie wieder eine Gerade.
Verlangt werden:

* `MIN_POINTS_PER_BRANCH` (4) Fahrten je Ast,
* `MIN_BRANCH_SPAN_C` (8 K) Spreizung je Ast - dieselbe Schwelle wie fuer die
  Kurve als Ganzes,
* die physikalisch erwartete Wannenform (kalter Ast faellt, warmer steigt) -
  kommt etwas anderes heraus, sagen die Daten gerade nicht das, was das Modell
  behauptet,
* `MIN_R2_GAIN_FOR_BREAKPOINT` (0,10) besseres r2 als die Gerade.

**Die letzten beiden Werte stammen aus einem Fehlschlag an echten Daten** und
standen zuerst auf 5 K und 0,05: der Datensatz des Nutzers (ab Maerz gemessen,
kaeltester Wert 5,7 Grad, dazu zwei sehr heisse Urlaubsfahrten) bekam damit
einen Knick bei 23 Grad - der gesamte Bereich 5,7-23 Grad wurde zum praktisch
waagerechten "kalten" Ast, die zwei heissesten Fahrten zum steilen "warmen".
Formal besser (r2 0,08 statt 0,03), inhaltlich zwei Ausreisser mit einer
Geschichte drumherum. `tests/test_temperature.py::
test_a_year_without_winter_does_not_get_a_breakpoint` haelt genau diese Fahrten
fest.

**Was die API liefert:** `slope`/`intercept` beschreiben IMMER die einfache
Ausgleichsgerade, auch wenn `model == "breakpoint"` - aeltere iOS-/Android-
Builds zeichnen damit weiter eine plausible Linie, statt gar keine. Wer die
Kurve kennt, zeichnet `curve` als Streckenzug (zwei Eckpunkte bei der Geraden,
drei beim Knickmodell). Dazu `breakpoint_c` (Temperatur des geringsten
Verbrauchs), `slope_cold`/`slope_warm` und `at_0c_is_extrapolated`.

**Beide Apps ziehen das inzwischen nach** (`DashboardView.swift::trendLine()`
bzw. `DashboardScreen.kt`): sie zeichnen den Streckenzug aus `curve`, benennen
im Kennzahl-Text das benutzte Modell (samt Knicktemperatur) und zeigen den
Hochrechnungs-Hinweis. Wichtig war dabei ein Detail auf Android: `Charts.kt`
zog den Trend als EINE Linie vom ersten zum letzten Punkt - ein dritter
Stuetzpunkt waere stillschweigend uebersprungen worden und die Linie genau
durch den Knick hindurchgegangen. Jetzt abschnittsweise ueber `zipWithNext()`,
wie die Klassenmittel-Linie darunter es ohnehin schon macht. In SwiftUI Charts
ergab sich der Knick dagegen von selbst, weil `trendLine()` ohnehin ein Array
von `LineMark`s liefert. Ohne diese Anpassung waere nichts kaputtgegangen
(beide Apps ignorieren unbekannte JSON-Felder), aber die gezeichnete Gerade
haette nicht mehr zu r2 und dem 0-Grad-Wert daneben gepasst - die gehoeren zu
dem Modell, das der Server tatsaechlich benutzt hat.

**Gezeichnet wird nur ueber den GEMESSENEN Bereich.** Die Kurve darueber hinaus
zu verlaengern liesse eine Hochrechnung wie eine Messung aussehen. Die Kennzahl
"Mehrverbrauch bei 0 statt 20 Grad" wird trotzdem ausgewiesen - aber mit
`at_0c_is_extrapolated` markiert, sobald 0 Grad unter der kaeltesten gemessenen
Fahrt liegt, und die Oberflaeche haengt den Hinweis direkt an die Zahl statt in
eine Fussnote. Wer im Fruehjahr angefangen hat zu messen, liest sonst eine
Hochrechnung auf einen Winter, den es in den Daten gar nicht gibt.

### Darstellung (`templates/index.html`)

Drei Marken in einem Bild, weil erst sie zusammen die Frage beantworten: ein
Punkt je Fahrt (die Streuung - ohne sie wirkt jede Trendlinie ueberzeugender
als die Daten hergeben), das Mittel je 5-Grad-Klasse (das, was man ablesen
soll) und die Ausgleichsgerade (die Zusammenfassung). Darueber die eine Zahl
als Kennzahl: Mehrverbrauch bei 0 statt 20 Grad.

**Farben:** dieselben drei Farbtoene wie im Rest der Oberflaeche, aber je eine
Stufe dunkler (`#3d8ee0`/`#2ea87f`/`#bd8a26` statt `#5aa9ff`/`#4fd1a5`/
`#f2b84b`). Die hellen Toene sind fuer einzelne Balken und Badges gedacht; als
Feld aus ueber hundert Punkten auf dem dunklen Kartenhintergrund blenden sie.
Die drei Werte sind gegen den Kartenhintergrund auf Helligkeitsband,
Farbabstand bei Farbfehlsichtigkeit (Delta E >= 8) und Kontrast geprueft.

**Kein punktgenaues Zeigen:** der Tooltip sucht den naechstgelegenen Punkt im
Umkreis von ~24 px, ein 8-px-Ziel mittig zu treffen ist keine Bedienung. Die
Tabellenansicht unter dem Diagramm ist der barrierefreie Zwilling - jeder Wert
ist auch ohne Zeigegeraet erreichbar.

**Seitenverhaeltnis haengt an der Breite:** das SVG skaliert mit fester
Proportion, 720x320 wird auf 360 px Breite zu einem 160 px hohen Streifen. Unter
520 px bekommt es deshalb ein fast quadratisches Feld - und damit groessere
Schrift, weil die Einheiten mitskalieren.

**Jahreszeiten als liegende Balken**, nullbasiert. Der Unterschied zwischen
15,4 und 17,9 sieht auf einer Nullachse klein aus - das ist er auch; die Achse
abzuschneiden wuerde ihn kuenstlich vergroessern. Die Zahlen stehen direkt an
den Balken. (Die Balken stehen wie alle Diagramme dieser Art mittig in der
Karte statt sie auszufuellen - das haengt am gemeinsamen `renderBarChart` und
betrifft auch die Monatsdiagramme; bewusst nicht hier mitgeaendert.)

## Aussentemperatur vom Wetterdienst (`weather.py`, ab 2026-09-21, v0.24.0)

Die Auswertung aus dem vorigen Abschnitt lebt davon, dass ueberhaupt Werte da
sind. Sie kamen bis dahin nur aus dem Fahrzeug (HA-Push, MyŠkoda-Poller) oder
von Hand - **Bestandsdaten haben also keine, und wer weder HA noch einen
Fahrzeugsensor hat, bekommt nie welche**. Dieses Modul schlaegt sie stattdessen
am Ladeort nach.

**Das ist die DRITTE Ausnahme von der "kein Cloud-Dienst"-Linie - und die
erste, die der Server von sich aus macht.** Nominatim (`geocode.py`) laeuft nur
auf Nutzeraktion, die Kartenkacheln holt der Browser. Hier geht eine Koordinate
an einen fremden Server, moeglicherweise die des eigenen Zuhauses - also genau
die Sorte Datum, die seit 2026-09-09 verschluesselt in der DB liegt. Vier
Konsequenzen daraus:

1. **Opt-in pro NUTZER, Standard aus** (`User.weather_autofill_enabled`, nicht
   global wie SMTP): es sind die Daten des einzelnen Nutzers, also ist es auch
   seine Entscheidung. Ohne Schalter macht der Server keinen einzigen Abruf -
   `autofill_new_sessions()` filtert die Nutzer schon in der SQL-Abfrage.
2. **Koordinaten werden auf `COORD_PRECISION` (2) Nachkommastellen gerundet**,
   rund 1,1 km. Das kostet nichts: ERA5 rastert in 9-25 km, feinere Angaben
   landen im selben Gitterpunkt. Uebrig bleibt am fremden Server ein Ortsteil,
   keine Hausnummer.
3. **Was rausgeht, steht ueber dem Schalter**, nicht in einer Fussnote - plus
   ein eigener Punkt in der Datenschutzerklaerung (beide Sprachen).
4. **`weather_api_url`** kann auf eine selbst gehostete Open-Meteo-Instanz
   zeigen; dann verlaesst wieder nichts das eigene Netz.

### Zwei Endpunkte, weil keiner allein reicht

`/v1/forecast` liefert die juengste Vergangenheit ohne Verzug (bis 92 Tage
zurueck), das Archiv `/v1/archive` (ERA5) reicht bis 1940 zurueck, hinkt aber
rund fuenf Tage hinterher. `ARCHIVE_SWITCH_DAYS` (30) liegt bewusst INNERHALB
beider Fenster, damit kein Vorgang zwischen die Endpunkte faellt. Beim
oeffentlichen Dienst liegen sie auf zwei Hosts (`api.`/`archive-api.`), eine
eigene Instanz beantwortet beide Pfade - das entscheidet `archive_url_for()`.

### Gebuendelt wird nach Ort, nicht je Ladevorgang

Eine Anfrage deckt einen Ort und einen ganzen Datumsbereich ab. `CLUSTER_GAP_DAYS`
trennt nur echte Ausreisser ab (ein einzelner Vorgang aus einem lange
zurueckliegenden Urlaub), damit dafuer nicht Jahre an Stundenwerten uebertragen
werden. **Der Wert stand zuerst auf 7 Tagen und das war falsch herum gedacht:**
wer alle acht bis zehn Tage zuhause laedt - der Normalfall - bekam damit eine
Anfrage PRO Ladevorgang, also genau den Anfragensturm, den die Buendelung
verhindern soll. Im Live-Test gegen den echten Dienst sichtbar geworden (sechs
Anfragen fuer sechs Vorgaenge am selben Ort), seitdem 60 Tage: teuer ist die
ANZAHL der Anfragen (Rate-Limit), nicht die Antwortgroesse - ein Jahr
Stundenwerte sind rund 70 KB. `tests/test_weather.py` haelt genau diesen Fall
fest.

### Zeitzone

`start_time` liegt naiv als LOKALE Zeit in der DB, die API rechnet in UTC.
`_to_utc()` macht die Umrechnung genau einmal; die Anfrage laeuft immer mit
`timezone=UTC`. Ohne das liegen die Fenster (siehe Abschnitt "Zeitraummittel
statt Punktwert") um ein bis zwei Stunden verschoben - fuer den frueheren
Punktwert waren das direkt 2-3 K, also die Groessenordnung, die die Auswertung
ueberhaupt messen will.

### Woher die Koordinate kommt

`coordinates_for()`: eigenes GPS des Vorgangs zuerst, sonst die Position des
zugeordneten Ladeorts, sonst gar nichts. Spritmonitor-Importe haben nie
eigenes GPS - ueber den Ladeort bekommen sie trotzdem einen Wert. Vorgaenge
ohne beides werden gezaehlt und im Probelauf ausgewiesen, nicht geraten.

### Herkunft mitschreiben (`ChargingSession.outside_temp_source`)

`vehicle | manual | weather | weather_daily` (siehe Abschnitt darunter). Nicht Buchhaltung, sondern notwendig: ein
Wetterdienstwert ist nicht dasselbe wie der Fahrzeugsensor (Restwaerme, Sonne,
Standort - gern 1-2 K hoeher). Ohne die Spalte wuerde ein Sammel-Nachtrag beide
Arten unbemerkt vermischen und der Trend bekaeme einen Knick an genau dem Tag,
an dem jemand den Knopf gedrueckt hat. **Bestandszeilen bleiben NULL** - sie
sind alle `vehicle` oder `manual`, nur nicht mehr unterscheidbar, und ein
geratener Wert waere schlimmer als keiner.

Kein Client muss das Feld kennen: wer eine Temperatur schickt, ohne die
Herkunft zu nennen, hat sie von Hand eingetragen (`MANUAL`). Dabei gilt
dieselbe Vorsicht wie beim `energy_is_estimated`-Flag - Web-UI und Apps
schicken `outside_temp_c` bei JEDEM Speichern mit, deshalb zaehlt nur eine
tatsaechliche WERTAENDERUNG als Handeintrag. Sonst waere ein geholter Wert nach
einmal Oeffnen-und-Speichern als "von Hand" etikettiert.

### Zeitraummittel statt Punktwert (2026-09-21, v0.24.1)

**Jeder vom Wetterdienst geholte Wert ist seitdem das Mittel der Tagstunden
(6-20 Uhr LOKALZEIT) ueber den gesamten Zeitraum seit dem vorherigen
Ladevorgang** - `_interval_windows()` baut dafuer je Tag zwischen N-1 und N ein
Fenster, an den Raendern auf den tatsaechlichen Zeitraum beschnitten. Der
Punktwert zum Ladebeginn und die Interpolation auf die Stunde
(`_interpolate()`) sind ersatzlos entfallen.

Begruendung: der Verbrauch eines Vorgangs N stammt aus der Strecke zwischen
N-1 und N, beschreibt also ALLE Fahrten dieses Zeitraums (siehe Abschnitt
"Verbrauch nach Aussentemperatur", Punkt 1). Hier liegen zwischen zwei
Ladevorgaengen leicht zwei Wochen und zwanzig Fahrten - ein Messpunkt beim
Einstecken ist dafuer nur eine Tendenz. Der Wetterdienst KANN ueber den
Zeitraum mitteln, also tut er es.

Drei Sonderfaelle:

* **Zwei Ladungen am selben Tag** ergeben genau ein Fenster zwischen den beiden
  Uhrzeiten - dazwischen liegt ja auch nur diese eine Fahrt. Den ganzen Tag zu
  mitteln waere hier schlechter, nicht besser.
* **Kein Vorgaenger** (erster Vorgang eines Fahrzeugs) oder **gar keine
  Tagstunde im Zeitraum** (beide Ladungen nachts am selben Tag): zurueck auf
  die Tagstunden des Ladetages. Ein grober Wert ist besser als keiner.
  Dieselbe Ruecknahme greift in `_evaluate()`, wenn der Zeitraum zwar
  Tagstunden enthaelt, aber keine volle STUNDE trifft - zwei Ladevorgaenge
  wenige Minuten auseinander (07:36 -> 07:41, echter Fall aus den Daten des
  Nutzers) haetten sonst gar keinen Wert bekommen und waeren still auf ihrem
  alten stehengeblieben.
* **Abstand groesser als `MAX_INTERVAL_DAYS` (60)**: gekappt. Ein groesserer
  Abstand ist keine Fahrt mehr, sondern eine Luecke (Urlaub ohne Auto,
  unvollstaendiger Import) - ueber Jahre zu mitteln ergaebe einen
  Jahresdurchschnitt, der ueber nichts mehr etwas aussagt.

**Werte aus dem Fahrzeug bleiben unberuehrt** (HA-Push, MyŠkoda-Poller): ein
Sensor misst zwangslaeufig punktuell. Genau deshalb schreibt der Wetterdienst
seitdem `TemperatureSource.WEATHER_DAILY` (`weather.WRITTEN_SOURCE`) statt
`WEATHER` - sonst laegen zwei verschiedene Messgroessen in derselben Spalte.
`WEATHER` steht seitdem nur noch fuer Bestandszeilen.

**`temperature.py` nutzt den Unterschied** (`_covers_the_whole_drive()`): ein
`weather_daily`-Wert wird unveraendert genommen statt wie bisher mit
`temp(N-1)` gemittelt - er deckt die Fahrt bereits ab, eine zweite Mittelung
wuerde die NACHBARfahrt hineinmischen und die bessere Angabe verwaessern. Fuer
Fahrzeug- und Handwerte bleibt es bei der Paarung beider Intervallenden.

**Der schaerfste Fall waren die Spritmonitor-Importe:** die tragen keine
Uhrzeit, `importer.py` setzt 00:00. Beim Wort genommen traf der alte Punktwert
dort das TAGESMINIMUM - an echten Stundendaten (Raum Stuttgart, 60 Tage) im
Mittel 3,9 K unter dem 6-20-Mittel, in der Spitze 8,8 K. Ein einseitiger Fehler
auf genau der Haelfte der Daten, also genau die Sorte, die eine Trendlinie
kippt, ohne dass man es der Zahl ansieht. Eine **`start_time` zu erfinden**,
die plausibler aussieht, waere der naheliegende, aber falsche Weg gewesen - das
Fehlen der Angabe bliebe dann nicht mehr erkennbar.

Warum 6-20 und nicht 24 h: nachts wird kaum gefahren. Das 24-h-Mittel laege
nochmal rund 1,6 K darunter. Gerechnet wird durchweg in LOKALER Zeit und erst
zum Schluss nach UTC geschoben (`_to_local_naive()`, `_to_utc()`); lokal 00:00
liegt in Mitteleuropa schon im UTC-Vortag, ein Umweg ueber die UTC-Datumsangabe
haette den falschen Tag erwischt.

**Die Koordinate ist die von Vorgang N, auch fuer die Tage davor** - wo das
Fahrzeug zwischendurch war, weiss niemand. Im Alltag ist das die Gegend, in der
auch gefahren wurde.

**Gebuendelt wird jetzt anders:** `fetch_temperatures()` sammelt erst alle
benoetigten Tage je Koordinate, holt sie (Vorhersage- und Archiv-Endpunkt
getrennt, `_cluster_dates()` wie bisher) und legt die Stundenwerte einer
Koordinate zu EINER Reihe zusammen; ausgewertet wird erst danach
(`_evaluate()`). Vorher entschied sich der Endpunkt je Vorgang - ein Intervall
kann aber laenger sein als ein Abfragebereich und sogar die Grenze zwischen
beiden Endpunkten ueberschreiten.

Die Migration in `database.py` ergaenzt den Enum-Wert per
`ALTER TYPE ... ADD VALUE IF NOT EXISTS` (idempotent; der neue Wert darf nur
nicht in DERSELBEN Transaktion schon benutzt werden, hier wird er
ausschliesslich angelegt).

**Korrekturlauf `refresh=true`**: wer den Nachtrag vor dieser Aenderung hat
laufen lassen, hat Punktwerte in der DB. `refresh` holt Werte neu, deren
Herkunft `weather`/`weather_daily` ist (`weather.WEATHER_SOURCES`), und laesst
`vehicle`/`manual` in Ruhe - das ist der Unterschied zu `overwrite`, das alles
ersetzt. Die Vorschau zeigt dann zusaetzlich `previous_temp_c`, sonst sieht man
dem Probelauf nicht an, ob sich ueberhaupt etwas aendert.

### Nachtrag und Automatik

- **Nachtrag** (`POST /api/weather/backfill?dry_run=`): Vorgabe ist der
  Probelauf, und der **fragt wirklich ab** und schreibt nur nichts. Eine
  Vorschau, die bloss zaehlt, wieviele Vorgaenge in Frage kaemen, saehe auch
  dann gut aus, wenn der Dienst gar keine Werte liefert. Vorhandene Werte
  bleiben unangetastet (`overwrite=false`). Bewusst unabhaengig vom Schalter:
  der Aufruf selbst ist die Einwilligung.
- **Automatik** laeuft im Scheduler (`main.py::_weather_scheduler_loop`, Takt
  wie WebDAV-Backup) und **nicht im Request-Pfad** von
  `POST /api/sessions/auto` - sonst haenge die Antwortzeit des HA-Pushes an
  einem fremden Server und ein langsamer Wetterdienst liesse die Automation des
  Nutzers ins Timeout laufen. Sie nimmt nur Vorgaenge der letzten
  `AUTOFILL_MAX_AGE_DAYS` (14): ohne Altersgrenze wuerde fuer einen Vorgang,
  zu dem es dauerhaft keinen Wert gibt, alle 15 Minuten bis in alle Ewigkeit
  erneut angefragt.

Fehler (Netz, Rate-Limit, unbekannter Ort) werfen NIE weiter - eine fehlende
Temperatur ist ein fehlendes Detail, kein Grund, einen Ladevorgang oder einen
ganzen Nachtrag scheitern zu lassen.

### Getestet ohne Netz, verifiziert mit Netz

`tests/test_weather.py` (35 Faelle) ersetzt den HTTP-Client durch einen
Transport, der die Anfragen mitschreibt: geprueft wird, was den Server
verlaesst (gerundete Koordinaten), welche Stunden in den Mittelwert eingehen
(Intervall ueber mehrere Tage, zwei Ladungen am selben Tag, Kappung, inkl.
umgestellter Prozess-Zeitzone fuer den naiven Fall), dass ein Fahrzeugwert
niemals durch einen Wetterdienstwert ersetzt wird, dass der Probelauf nichts
schreibt und dass ohne Opt-in keine einzige Anfrage entsteht. Die dafuer
gebauten Stundenreihen geben jedem Tag seine eigene Temperatur - am Ergebnis
laesst sich damit ablesen, WELCHE Tage eingegangen sind. Der echte Dienst
wurde daneben einmal von Hand gegen eine Test-Datenbank verifiziert (Werte
kamen ueber den Vorhersage-Endpunkt an, Bedienung im Browser durchgespielt).
**Bekannte Stolperstelle:** das freie Kontingent gilt pro IP - hinter CGNAT
oder auf einem geteilten VPS kann das Archiv mit 429 antworten, obwohl mit dem
eigenen Server alles stimmt.

## Reifensaetze (`tires.py`, `routers/tires.py`, `templates/tires.html`, ab 2026-09-22, v0.26.0)

Beantwortet "brauchen meine Winterreifen mehr?" - und zwar so, dass die
Antwort ueber Reifen spricht und nicht ueber die Jahreszeit.

**Eine Zeile ist eine MONTAGE, kein physischer Satz.** `TireSet` hat
`installed_on`, aber bewusst kein Enddatum: der naechste Wechsel beendet den
vorigen, ein zweites Datum waere ein Wert, der mit dem Nachbareintrag
auseinanderlaufen kann. Vor dem ersten eingetragenen Wechsel gilt bewusst KEIN
Satz (`set_at()` gibt `None`) - was damals montiert war, weiss niemand, und
der aelteste Eintrag war es gerade nicht. Derselbe Satz im naechsten Winter
faellt in der Auswertung ueber `_signature()` (Art + Marke + Modell + Groesse)
mit seiner frueheren Montage zusammen, sonst waeren es zwei halb so grosse
Gruppen.

**Der erste Eintrag ist der Satz, der gerade drauf ist** - mit seinem
tatsaechlichen, ggf. weit zurueckliegenden Montagedatum. Das ist die einzige
Stelle, an der die Oberflaeche aktiv erklaert, was zu tun ist (Hilfetext plus
ein Einstiegshinweis, der nur erscheint, solange kein Wechsel eingetragen
ist): ohne ihn tippt man das heutige Datum ein, und die gesamte bisherige
Historie faellt unter "ohne Satz". Beim Raten gilt bewusst **lieber zu spaet
als zu frueh** - ein zu frueh gesetztes Datum schreibt diesem Satz Fahrten zu,
die auf einem anderen liefen (falsche Zahlen), ein zu spaetes laesst nur ein
paar Fahrten weg (weniger Zahlen).

**Mischbereifung: zwei Groessenfelder** (`size`, `size_rear`, ab v0.26.1). Ohne
`size_rear` gilt `size` fuer alle vier Raeder, mit ihr fuer die Vorderachse -
ein Pflichtfeld "hinten" waere bei den allermeisten Fahrzeugen eine Dopplung.
Bewusst zwei Spalten statt eines Freitexts ("vorne X, hinten Y"): sonst haette
jeder seine eigene Schreibweise und ein spaeterer Vergleich ueber die Groesse
scheiterte daran. `size_label()` baut daraus "vorne / hinten" bzw. die eine
Groesse; die Web-UI hat dieselbe Regel nochmal in JS, damit Liste und Formular
nicht auseinanderlaufen. `_signature()` nimmt `size_rear` mit auf - derselbe
Reifen einmal rundum gleich und einmal gestaffelt sind zwei verschiedene
Saetze und duerfen nicht zu einer Gruppe verschmelzen.

**Was zu welchem Satz zaehlt:** der Verbrauch eines Vorgangs N beschreibt die
Strecke zwischen N-1 und N (siehe `consumption.py`). `sets_for_drives()` ordnet
eine Fahrt deshalb nur zu, wenn an BEIDEN Enden derselbe Satz montiert war;
faellt der Wechsel mitten hinein, lief sie auf beiden und gehoert zu keinem.
Solche Fahrten werden verworfen UND gezaehlt
(`drives_spanning_change`/`drives_without_set` stehen unter der Tabelle) - bei
zwei Wechseln im Jahr kostet das hoechstens zwei Fahrten.

**Der Kern: gegen die Kurve rechnen, nicht gegen den Saison-Durchschnitt.**
Winterreifen werden im Winter gefahren; ein roher Vergleich der beiden
Durchschnitte schriebe Heizung, kalten Akku und Kaelte-Rollwiderstand
vollstaendig den Reifen zu. Stattdessen liefert `temperature.build_trend()` zu
jeder Fahrt einen bei ihrer Temperatur erwarteten Verbrauch; verglichen wird
die km-gewichtete RELATIVE Abweichung davon (relativ, weil "5 % ueber der
Kurve" bei jeder Temperatur dasselbe bedeutet, ein absoluter Abstand nicht).
`_expected()` interpoliert dafuer entlang `trend.curve` und braucht deshalb
keine Fallunterscheidung zwischen Geraden- und Knickmodell.

**Die Kurve muss selbst erst reifenneutral werden** (`_neutral_trend()`). Sie
einmal ueber alle verglichenen Fahrten zu fitten, reicht nicht: die Saetze
werden in verschiedenen Temperaturbaendern gefahren, also zieht ein durchweg
durstigerer Satz die Kurve in SEINEM Band mit hoch - die Kurve enthaelt dann
genau den Effekt, den sie herausrechnen soll. An synthetischen Daten mit 10 %
Aufschlag kamen so nur 5,2 % heraus; der Fehler geht also direkt in die
Kennzahl. Deshalb wechselseitig (`NEUTRALISATION_ROUNDS` = 5): Kurve fitten,
je Satz einen Niveaufaktor schaetzen, die Fahrten damit auf ein gemeinsames
Niveau bringen, neu fitten. Die Faktoren werden nach jeder Runde km-gewichtet
auf 1 normiert - sonst ist nur ihr VERHAELTNIS bestimmt und das Niveau der
Kurve triebe weg.

**Die Grenze steht in der Antwort, nicht in einer Fussnote.** Reifen- und
Temperatureffekt sind nur dort trennbar, wo die Temperaturbaender beider
Saetze einander UEBERLAPPEN; ohne Ueberlappung ist jede Aufteilung zwischen
beiden gleich gut und die Rechnung waehlt willkuerlich. `_overlap()` liefert
die Spanne (sie darf negativ werden - dann klafft eine echte Luecke zwischen
den Baendern, und genau dann ist der Wert am aussagekraeftigsten),
`MIN_OVERLAP_SPAN_C` (5 K) entscheidet ueber `overlap_ok`, und die Web-UI setzt
den Hinweis UEBER die Tabelle: wer die Zahlen liest, muss vorher wissen, ob es
Messung oder Hochrechnung ist. Die Ueberlappung liefern die Uebergangsmonate
(Wechsel meist Maerz/Oktober bei 5-15 Grad); wer punktgenau zum ersten Frost
wechselt, bekommt sie nie.

**Kein Grabstein, kein Sync.** `TireSet` steht bewusst NICHT in
`SyncEntityType` - die Apps kennen Reifen noch gar nicht, ein Grabstein fuer
eine Entitaet, die kein Client spiegelt, waere totes Gewicht. Dafuer raeumt
`_purge_owned_data()` sie beim Loeschen eines Nutzers mit weg: sie haengen per
Fremdschluessel an Nutzer UND Fahrzeug, eine verbliebene Zeile liesse das
Loeschen des Kontos an Postgres scheitern (derselbe Fehlertyp wie 2026-09-09).

**Der Kilometerstand beim Wechsel ist die bessere Quelle fuer die
Laufleistung** (`TireSet.odometer_km`, optional). Ueber die Fahrten gezaehlt
fehlt zwangslaeufig genau die Strecke, die ueber den Wechsel hinweg lief - und
das ist die einzige, die der Zuordnung entgeht. Die Differenz der
Kilometerstaende enthaelt sie. Deshalb: sind beide Enden einer Montage bekannt
(der eigene Stand und der des naechsten Wechsels, beim noch montierten Satz der
hoechste bekannte Stand der Ladevorgaenge), ist die Laufleistung die Differenz,
sonst die Summe der Fahrten. `km_source` haelt fest, welcher Weg es war - die
Web-UI markiert die ungenaue Variante mit einem Sternchen statt beide Zahlen
gleich aussehen zu lassen. Ein fehlender oder rueckwaerts laufender Stand
(Zahlendreher) faellt still auf die Fahrten zurueck; eine negative Laufleistung
darf nicht entstehen.

**Zwei Endpunkte, zwei Fragen.** `/api/tires/overview` beantwortet "wie alt
ist der Satz und wieviel liegt drauf" (Montagen, Zeitraum, Tage, Fahrten, km,
kWh - je Montage UND je Satz ueber alle Wiedermontagen hinweg), der Vergleich
beantwortet "verbraucht er mehr". Zusammengelegt braeuchte eine Antwort
beides, obwohl die Uebersicht schon nach dem ersten Wechsel etwas zeigt,
waehrend der Vergleich Fahrten mit Temperatur ueber zwei Saetze braucht.
Gezaehlt wird in beiden nach derselben Regel (nur Fahrten ganz auf einem
Satz), damit die Zahlen auf einer Seite nicht auseinanderlaufen. Das Ende
einer Montage ist abgeleitet (der naechste Wechsel an DIESEM Fahrzeug, sonst
"heute") - es steht bewusst nicht am Datensatz, siehe oben. Das Alter steht
neben den Tagen, die der Satz wirklich drauf war: Gummi altert auch im
Keller, die Laufleistung tut es nicht.

**`/api/tires/comparison` hat bewusst KEINEN Datumsfilter** - ein Reifensatz
IST bereits ein Zeitraum, ihn zusaetzlich zu beschneiden verkleinert nur die
Gruppen. Gruppen unter `MIN_DRIVES_PER_GROUP` (3) Fahrten werden gar nicht
erst ausgewiesen; aus zwei Fahrten liest man Streuung, keinen Reifeneffekt.

**`notes` ist verschluesselt** (wie `Provider.notes`), die uebrigen Felder
nicht: Groesse, Marke und Modell sind Produktbezeichnungen, kein
personenbezogenes Datum, und `kind`/`installed_on` steuern die Auswertung per
SQL bzw. Vergleich.

### DOT-Alter und Profiltiefe (ab 2026-09-29, v0.30.0)

**DOT** (`TireSet.dot`, `dot_rear`): nur der vierstellige Datumscode (Woche +
Jahr), `tires.parse_dot()` normalisiert Eingaben wie "23/23" oder die ganze
DOT-Nummer und lehnt unmoegliche Wochen/Zukunft mit 422 ab. Zwei Felder wie bei
der Groesse, weil die Achsen oft aus verschiedenen Chargen stammen; es zaehlt
das AELTERE Datum. **Nicht Teil von `_signature()`** - sonst erzeugte das
Nachtragen der DOT an einer spaeteren Montage einen "neuen" Satz. Die Uebersicht
nimmt die DOT deshalb von irgendeiner Montage des Satzes. Schwellen
(`TIRE_AGE_CHECK_YEARS` 6, `TIRE_AGE_REPLACE_YEARS` 10) liegen in `tires.py`,
die Antwort liefert fertig `age_status` - die Apps rechnen nichts nach.

**Profiltiefe** (`TireTreadMeasurement`, eigene Tabelle): haengt an der
MONTAGE, nicht an einem physischen Satz (den gibt es als Zeile nicht). `depth_mm`
ist immer die GERINGSTE Tiefe (das ist der Wert fuer Mindestprofil/Austausch);
die vier Einzelwerte sind optional und bestimmen, wenn angegeben, das Minimum
mit (`schemas.TreadInput.minimum()`, auch beim PATCH). Beim Anlegen eines
Wechsels nehmen `tread`/`removed_tread` gleich beide Saetze mit - der
abgenommene ist die letzte Montage VOR dem neuen Datum an diesem Fahrzeug
(gleiche Regel wie `set_at()`), ohne eine solche 422. Schwellen: 1,6 mm
gesetzlich, empfohlen 3 mm Sommer / 4 mm Winter+Ganzjahr (`tread_status`).
Geloescht wird per ORM-Kaskade mit dem Satz; `_purge_owned_data()` loescht sie
vor den Saetzen (Bulk-Delete kaskadiert nicht). Kein Sync, kein Backup - wie die
Reifensaetze selbst. **Bewusst noch nicht umgesetzt:** eine Verschleissrate
(mm je 1000 km) - dafuer muessten die km zwischen zwei Messungen nur auf DIESEM
Satz gezaehlt werden, ueber Wiedermontagen hinweg, nicht die Differenz der
Kilometerstaende.


## Grundgebuehren (`fees.py`, `routers/provider_fees.py`, ab 2026-09-22, v0.27.0)

Beantwortet "was kostet mich eine kWh WIRKLICH, wenn ich ein Abo habe" -
Beispiel Ionity Powerpass, 15 EUR im Monat ab dem 03.05.: die Periode
03.05.-02.06. wird auf alle Ionity-Ladevorgaenge dieses Zeitraums umgelegt.

**Entscheidungen des Nutzers (22.09.2026):** umgelegt wird **nach kWh**, nicht
gleichmaessig pro Vorgang (sonst traegt ein 5-kWh-Zwischenstopp so viel wie
eine 60-kWh-Ladung), und die Gebuehren zaehlen in **allen** Kostenkennzahlen
mit - Gesamtkosten, Preis je kWh, Kosten je 100 km, Anbieter- und
Monatsaufteilung.

**Haengt am Anbieter, nicht am Ladevorgang.** "Anbieter" ist hier, wer
abrechnet (Karte/Vertrag) - genau daran haengt ein Abo. Eine wiederkehrende
Gebuehr ist EINE Zeile (`amount` je Periode, `interval` monthly/yearly/once,
`start_date`, optional `end_date` als Kuendigung). Eine Preisaenderung ist eine
zweite Zeile ab dem neuen Datum, wie bei den Reifensaetzen.

**Der Anteil wird bei jedem Abruf frisch gerechnet und nie gespeichert** -
dieselbe Ueberlegung wie beim Verbrauch: kommt ein Vorgang in die Periode dazu,
verschieben sich alle Anteile mit. In `price_total` geschrieben waere ausserdem
der echte Saeulenpreis weg, und das Preis-Gedaechtnis des Anbieters wuerde den
Mischpreis lernen. `SessionOut.fee_share` ist deshalb nur Antwort, und die
Oberflaechen zeigen Saeulenpreis und Anteil getrennt ("+ 1,20 EUR Grundgebuehr",
in der Detailansicht zusaetzlich "effektiv gesamt/pro kWh").

**Regeln** (`fees.py`; `tests/test_fees.py` haelt sie fest):

- Perioden sind halboffen `[Beginn, naechster Beginn)` und werden immer vom
  URSPRUENGLICHEN Ankertag aus gerechnet, aufs Monatsende gekuerzt
  (31.01. -> 28.02. -> 31.03., nicht 28.03.).
- Es zaehlen nur Perioden, die bis heute begonnen haben - dann aber voll (ein
  Abo wird im Voraus bezahlt).
- `end_date` ist inklusive: die Periode, in die es faellt, zaehlt voll, ihre
  Ladevorgaenge aber nur bis zu diesem Tag. `once` ist genau eine Periode
  `[start, end+1)` und verlangt ein Enddatum (422).
- Zugeordnet wird ueber den lokalen Kalendertag von `start_time`.
- Auf den Cent gerundet (Python `round`, also half-even), der Rundungsrest
  landet beim ersten Vorgang mit der groessten kWh - Reihenfolge fest nach
  (`start_time`, `id`), damit er nicht zwischen zwei Abrufen springt. Haben
  alle Vorgaenge keine Energie, gleichmaessig.
- **Eine Periode ganz ohne Ladevorgang ist trotzdem bezahlt** ("unallocated"):
  sie steht an keinem Vorgang, zaehlt aber in der Statistik - in Gesamtkosten,
  unter dem Anbieternamen (mit 0 kWh) und im Monat, in dem die Periode beginnt.

**Gutschriften (seit v0.56.0, Wunsch des Nutzers 21.11.2026):** ein Rabatt
oder Gutschein ("5 EUR EnBW-Gutschein") ist eine `ProviderFee` mit NEGATIVEM
`amount` - bewusst ein Vorzeichen statt eines eigenen Typs, damit aeltere Apps
sie ohne Anpassung richtig mitrechnen (nur die Beschriftung stimmt dort
nicht). Fuer `once` zwei neue Felder: `single_session` (ganzer Betrag auf die
ERSTE Ladung des Anbieters ab `start_date`, kein Enddatum; ohne Ladung zaehlt
er als nicht umgelegt an seinem Tag) und `spread_months` (x Monate ab dem
Startdatum - der Server setzt daraus `end_date` = Monatstag x Monate spaeter
minus 1, aeltere Apps sehen also einen normalen Zeitraum). PATCH: fehlen die
Felder, bleiben sie; ein mitgeschicktes `end_date` OHNE `spread_months`
(aeltere App) loescht die Monatsangabe; nicht `once` setzt beide zurueck.
Ein Anteil am Vorgang kann dadurch negativ sein. Die Apps sperren das
Eintragen gegen einen aelteren Server (`ServerCapabilities`, 0.56.0).

**Statistik (`routers/stats.py`):** die Umlage laeuft ueber ALLE Vorgaenge des
Nutzers, Filter greifen erst danach - sonst bekaeme der letzte Vorgang vor der
Filtergrenze die ganze Gebuehr. Nicht umgelegte Perioden zaehlen nur OHNE
Fahrzeugfilter (sie gehoeren zu keinem Fahrzeug), der Datumsfilter wirkt auf
ihren Beginn. `price_per_100km` nimmt wie die kWh die Vorgaenge ab dem zweiten
mit Kilometerstand, dazu die nicht umgelegten Perioden, die in diesem Zeitraum
beginnen. Neu in der Antwort: `total_fees`, `unallocated_fees`, je Anbieter und
Monat `total_fees`.

**Beide Apps rechnen das lokal nach** (`LocalFeeAllocator.swift`/`.kt`), weil
ihr Dashboard immer lokal entsteht - auch im Server-Modus. Regelaenderungen in
`fees.py` MUESSEN dort mitgezogen werden. Die Apps vereinheitlichen vorher die
Anbieter-Referenzen (lokale ID vs. Server-ID), sonst fielen Gebuehr und
Vorgaenge desselben Anbieters auseinander. Rundungsgleichheit: Swift
`.toNearestOrEven`, Kotlin `Math.rint` - bei exakt halben Cents kann die
Binaerdarstellung trotzdem selten anders kippen als in Python; die Summe bleibt
durch den Rundungsrest immer exakt.

**Sync:** eigene Entitaet zwischen Anbietern und Ladeorten (Push und Pull in
FK-Reihenfolge Fahrzeuge -> Anbieter -> Gebuehren -> Ladeorte -> Ladevorgaenge),
Grabstein-Typ `provider_fee` (`ALTER TYPE syncentitytype ADD VALUE`). Gegen
einen Server vor 0.27.0 (404 auf `/api/provider-fees`) ueberspringen die Apps
die Gebuehren und lassen sie dirty, statt den Sync scheitern zu lassen. Der
Payload schickt ALLE Felder inkl. `null` - sonst liesse sich eine Kuendigung
per PATCH nie wieder entfernen. Android brauchte dafuer die Room-Migration 3->4.

**Loeschen eines Anbieters** nimmt seine Gebuehren mit (inkl. Grabsteinen);
ebenso `_purge_owned_data()` beim Loeschen eines Nutzers. **Backup:**
`fees.csv` in der ZIP, beim Import optional (aeltere ZIPs haben sie nicht).
**Verschluesselt** sind `label` und `notes` (Freitext wie `Provider.notes`),
`amount` und die Daten nicht - kein personenbezogenes Datum, und die Statistik
rechnet damit.

## Tarifrechner "Lohnt sich der Tarif?" (nur Apps, ab 2026-09-23)

Rechnet VORAUS, was eine kWh mit Grundgebuehr effektiv kostet und ob das
guenstiger ist als ohne Tarif - das Gegenstueck zum Rueckblick, den die
Grundgebuehren-Umlage (Abschnitt oben) schon liefert. Konzept:
`konzept-tarifrechner.md` im Projektordner.

**Bewusst nur in den Apps, dieser Server ist nicht beteiligt** - kein Endpunkt,
kein Modell, keine Migration. Es ist eine Vorausrechnung ueber Schieberegler
(Dreisatz plus ein gewichteter Durchschnitt), alle Vorschlagswerte liegen in
beiden Apps lokal vor, und so funktioniert der Rechner auch im
Local-Only-Modus. Das Muster "Auswertung nur im Server-Modus" (Temperatur,
Reifen) gilt fuer Rechnungen mit Modellen und Schwellwerten; hier gibt es
nichts, was zwischen App und Web auseinanderlaufen koennte, und die Web-UI hat
ihn (noch) nicht.

Wo: neuer fuenfter Reiter **Tools** in beiden Apps - eine LISTE von Tools, der
Tarifrechner ist der erste Eintrag. Weitere Tools kommen dort als Zeilen dazu,
nicht als weitere Reiter (iOS versteckt ab dem sechsten Reiter alles hinter
"Mehr"). Rechnung und Vorschlaege in `TariffCalculator.swift` bzw.
`TariffCalculator.kt`, beide Apps gleich - Aenderungen immer in beiden.

Die Entscheidungen des Nutzers (23.09.2026):

- **Spielwiese zuerst**: kein bekannter Anbieter noetig, "Werte uebernehmen
  von" fuellt Preis, Grundgebuehr und Anteil nur vor.
- Tarifpreis, Grundgebuehr, km im Monat und **Anteil beim Tarif** sind
  Schieberegler (eigener Regler mit Markierung fuer den Vorschlagswert),
  **live** gerechnet; ein Tipp auf den Wert erlaubt die genaue Eingabe.
- Ergebnis oben, **nur die Ergebnisbox** gruen/rot getoent (plus Symbol und
  Wort, nicht allein die Farbe) - nicht der ganze Hintergrund, der wuerde beim
  Ziehen um den Break-even flackern. Die Spur des km-Reglers ist links vom
  Break-even rot, rechts gruen.
- **Preis ohne Tarif**: "Automatik" oder "selbst eintragen". Automatik = nach
  kWh gewichteter Preis (Saeulenpreis plus `fee_share`) der letzten 12 Monate
  an **oeffentlichen** Anbietern, nur dieselbe Lade-Art, ohne den gerade
  betrachteten Anbieter. Welche Anbieter oeffentlich sind (die eigene Wallbox
  abwaehlen), steht **lokal auf dem Geraet**, nicht synchronisiert -
  bewusst, Entscheidung per Karte. **Ueberholt seit v0.31.0:** an die Stelle
  der lokalen Liste tritt das synchronisierte Feld `Provider.charging_place`
  (siehe Abschnitt "Zuhause, Arbeit, unterwegs") - die Automatik nimmt nur
  Anbieter "Unterwegs". Beim ersten Start nach dem Update setzen die Apps die
  frueher abgewaehlten Anbieter einmalig auf "Zuhause".

Vorschlagswerte: km/Monat je Fahrzeug aus dem Kilometerstand der letzten 90
Tage (mit dem Vorgang davor als Anker, mindestens 14 Tage Spanne, sonst die
ganze Historie; nur Fahrzeuge mit Ladung im letzten Jahr), Verbrauch wie das
Dashboard aus den geladenen kWh des letzten Jahres (also inkl. Ladeverlusten -
genau die bezahlte Energie), Anteil als kWh-Anteil der letzten 90 Tage,
Grundgebuehr aus den aktiven `ProviderFee`s auf den Monat gerechnet.

**Offen:** beide Apps sind in dieser Umgebung nicht kompilierbar (kein Xcode,
kein Android-SDK), der Code ist ungebaut.

## Akku und Ladeverluste (`battery.py`, `GET /api/stats/battery`, ab 2026-09-29, v0.28.0)

Beide Fragen haengen an EINER Zahl: der **scheinbaren Kapazitaet** eines
Vorgangs, `energy_kwh / (soc_end - soc_start) * 100` - was eine Ladung von 0
auf 100 % am Zaehler kosten wuerde. Darin stecken nutzbare Kapazitaet UND
Ladeverluste, aus einer Zahl nicht trennbar. Deshalb zwei Auswertungen, die je
nur behaupten, was sie zeigen koennen:

- **Ladeverluste** = scheinbare Kapazitaet gegen `Vehicle.battery_capacity_kwh`,
  nach Energie gewichtet (Summe kWh / Summe SoC-Punkte, nicht Mittel der
  Einzelquoten), je Lade-Art und je Anbieter. Bei gealtertem Akku faellt der
  Wert etwas zu KLEIN aus; belastbar ist vor allem der Unterschied AC/DC.
  Ohne Nennkapazitaet keine Prozentangabe.
- **Akku-Index** = scheinbare Kapazitaet ueber die Zeit, **je Lade-Art auf
  ihren eigenen Anfang normiert** (Median der ersten `BASELINE_SESSIONS` = 5),
  als Quartalsmedian, dazu ein Trend in %/Jahr. Getrennt, weil AC mehr verliert
  als DC - gemischt saehe ein Wechsel der Ladegewohnheiten wie Alterung aus
  (`tests/test_battery.py` haelt genau das fest). Bewusst **kein absoluter
  SoH**: dafuer muesste man die Verluste kennen, die in derselben Zahl stecken.

**Was herausfaellt, wird gezaehlt** (`excluded`), nicht still verworfen: vor
allem **geschaetzte Energie** - die ist selbst aus SoC-Hub x Nennkapazitaet
gerechnet und ergaebe immer exakt die Nennkapazitaet, also einen verlustfreien
neuen Akku. Damit fallen HA-Push und MyŠkoda-Poller fast komplett heraus; die
Auswertung lebt von echten kWh (Rechnung, Wallbox, Spritmonitor-Import).
Ausserdem SoC-Hub unter `MIN_SOC_DELTA` (20, der SoC ist ganzzahlig) und
Unplausibles ausserhalb `PLAUSIBLE_RANGE` (0,70-1,40 x Nennkapazitaet bzw.
Median). Trend erst ab `MIN_POINTS_FOR_TREND` (8) Punkten ueber
`MIN_DAYS_FOR_TREND` (180) Tage, Quartal erst ab 2 Vorgaengen.

Anzeige: Dashboard-Abschnitt "Akku und Ladeverluste" (`index.html`,
`loadBattery()`), in beiden Apps als Tool - **nur im Server-Modus**, aus
demselben Grund wie Temperatur und Reifen (Schwellwerte und Normierung liegen
allein hier; lokal nachgebaut liefen die Zahlen auseinander). Die Anbieter
kommen in der Antwort als NAME, nicht als ID, damit die Apps nichts aufloesen
muessen.

### Messort der kWh (ab 2026-09-29, v0.29.0)

Wer an der eigenen Wallbox ohne Zaehler laedt, liest die kWh im FAHRZEUG ab -
dort fehlen die Ladeverluste bereits. In der Verlustrechnung zoegen solche
Vorgaenge den Wert Richtung 0 %. Deshalb `Provider.energy_meter`
(`charger`|`vehicle`, nie NULL, Standard `charger`) und
`ChargingSession.energy_meter` als **Ausnahme** (NULL = wie der Anbieter).

**Entscheidung des Nutzers (29.09.2026):** Anbieter UND Vorgang; im Vorgang
nur die zwei Werte Ladesaeule/Fahrzeug, vorbefuellt vom Anbieter. Daraus
folgt die Normalisierung in `routers/sessions.py::normalize_energy_meter()`:
eine Angabe, die dem Anbieter entspricht, wird als NULL gespeichert - sonst
wuerde jedes Oeffnen-und-Speichern den vorbefuellten Wert festschreiben und
eine spaetere Aenderung am Anbieter ("Privat: immer Fahrzeug") erreichte die
Bestandsvorgaenge nicht mehr. Laeuft auch bei einem Anbieterwechsel ohne
mitgeschickten Messort. Der geltende Wert steht als
`SessionOut.energy_meter_effective` in der Antwort (`battery.effective_meter()`).

Auswertung: Vorgaenge mit Fahrzeugmessung fehlen in `build_losses` (gezaehlt
als `excluded.vehicle_measured`), im Akku-Index bilden sie eine eigene Gruppe
(`AC/vehicle`) mit eigenem Anfangswert - aus demselben Grund, aus dem AC und
DC getrennt sind. String statt Postgres-Enum, damit ein dritter Wert keine
`ALTER TYPE`-Migration braucht; Werte prueft `schemas.EnergyMeter`.

**Offen:** nur an synthetischen Daten verifiziert. Ob die echten Daten des
Nutzers genug Vorgaenge mit gemessener Energie haben, ist nicht geprueft.

### Wallbox-Zaehler aus Home Assistant (ab 2026-10-10, v0.31.0)

Bis dahin waren ALLE automatisch erfassten Vorgaenge geschaetzt und fielen
damit aus Akku-Index und Verlusten komplett heraus - die Auswertung lebte nur
von Hand eingetragenen kWh. Lademonitor-HA 0.6.0 nimmt deshalb optional einen
Energiesensor (`energy_sensor`, im Blueprint "Energiezaehler der Wallbox") an,
liest ihn beim `begin_charging_session` und beim `end_charging_session` selbst
aus (inkl. Umrechnung Wh/MWh ueber `unit_of_measurement`) und schickt die
Differenz als `energy_kwh` plus `energy_meter="charger"`. Unplausibles (<= 0,
z.B. nach einem Zaehlerreset, oder > 200 kWh) laesst die Integration weg, dann
schaetzt der Server wie bisher. Bewusst ein Gesamtzaehler und kein
"Energie dieser Ladung"-Sensor: der setzt sich je nach Wallbox zu
unterschiedlichen Zeitpunkten zurueck, ein stetig steigender Zaehler ist bei
jeder Wallbox gleich auszuwerten.

Der Server speichert `energy_meter` aus dem Push nur zusammen mit echter
`energy_kwh` und normalisiert ihn gegen den Anbieter, NACHDEM
`apply_provider_price()` den Anbieter ueber den Ladeort gesetzt hat. Der
Messort muss mitkommen, weil der typische Heim-Anbieter gerade auf "Fahrzeug"
steht (Wallbox ohne Abrechnungszaehler) - ohne Angabe fiele die echte
Wallbox-Messung genau dort aus der Verlustrechnung.

### Heimladung mit PV/Hausakku: gemessene Kosten (ab 2026-10-15, v0.41.0)

Wer mit PV-Anlage/Hausakku zuhause laedt, bekam bisher "letzter AC-Preis des
Anbieters x kWh" - als kaeme jede kWh aus dem Netz zum selben Preis. Home
Assistant misst das besser und schickt beim Push optional
`grid_energy_kwh` (davon aus dem Netz, Rest Sonne/Hausakku) und
`price_total` (gemessene Kosten, auch bei zeitabhaengigem Tarif). **Feldnamen
sind Vertrag** mit Lademonitor-HA und den Apps - nicht umbenennen.

- `price_total` aus dem Push gewinnt gegen `apply_provider_price()`; die
  Funktion laeuft trotzdem, weil sie den Anbieter ueber den Ladeort setzt
  (Messort, Zuhause/Arbeit, Grundgebuehren haengen daran). `price_per_kwh`
  = `price_total / energy_kwh` (auch gegen geschaetzte kWh), ohne kWh NULL.
  Nur `grid_energy_kwh` ohne Preis: Preisfindung wie bisher.
- **Preis-Gedaechtnis bleibt unangetastet:** `sync_provider_last_price()`
  ueberspringt Vorgaenge mit Sonnenanteil (`grid_energy_kwh < energy_kwh`) -
  der Preis je kWh ist dort ein Mischwert (z.B. 0,08 EUR/kWh bei 75 % Sonne)
  und wuerde jede Ladung ohne Messung viel zu billig vorschlagen. Wichtig ist
  das vor allem in `update_session()`: der Push selbst ruft die Funktion nie
  auf, aber das Pruefen/Speichern in Web-UI und Apps schon. 100 % Netz zaehlt
  als echter Netzpreis und darf ins Gedaechtnis. Kommt `price_total` OHNE
  `grid_energy_kwh`, ist ein Mischpreis nicht erkennbar - dann landet er beim
  Speichern im Gedaechtnis (bewusst nicht weiter abgefangen).
- `clamp_grid_energy()` kappt den Netzbezug auf `energy_kwh` (Zaehlerdrift) -
  in Push, Anlegen und Aendern, aber nur gegen ECHTE kWh: eine SoC-Schaetzung
  liegt ohne Ladeverluste unter dem Netzbezug und darf die Messung nicht
  verbiegen.
- NULL heisst "unbekannt", nicht "alles Netz": Sonnenanteil in der Liste und
  `StatsSummary.solar_kwh` nur ueber Vorgaenge mit gemessenem Netzbezug.
- Unbrauchbare Sensorwerte (`unknown`, leer, negativ) lassen das Feld weg,
  statt den Push per 422 abzulehnen (wie bei Lade-Art und Temperatur).
- Migration: `ADD COLUMN IF NOT EXISTS grid_energy_kwh`, kein Backfill.
  Backup: Spalte hinten an `sessions.csv`. Tests: `tests/test_home_solar.py`.
- **Apps (seit 2026-10-29, Android 1.6, iOS 1.13.0):** beide fuehren das Feld
  im lokalen Modell (Android Room 10 -> 11, iOS leichte SwiftData-Migration)
  und im Sync, bearbeitbar als "Davon aus dem Netz" (0 <= Netz <= Energie),
  Anteil in Detail, Liste ("☀ 78 %") und Dashboard unter "Gesamt kWh" - lokal
  gerechnet nur ueber Vorgaenge mit bekanntem Netzbezug, wie `solar_kwh`.
  Wie die uebrigen optionalen Felder laesst sich ein einmal gesetzter Wert
  aus den Apps nicht wieder leeren (`null` = unveraendert). Beide Apps sind
  hier ungebaut.
- **Offen:** die Verlust-/Akku-Auswertung nutzt den Netzbezug bisher nicht.

## Zuhause, Arbeit, unterwegs (`Provider.charging_place`, ab 2026-10-10, v0.31.0)

**Entscheidung des Nutzers (10.10.2026):** ein Feld am ANBIETER, nicht am
Ladeort oder Vorgang - "Anbieter" ist hier ohnehin, wer abrechnet, und die
eigene Wallbox ist praktisch immer ein eigener Anbieter. Drei Werte `home`/
`work`/`public`, Standard `public` (Bestandsanbieter ebenso, per Migration).
String statt Postgres-Enum wie `energy_meter`.

Das Dashboard zeigt kWh, Kosten (inkl. Grundgebuehren) und Preis je kWh je
Ladeort (`StatsSummary.by_place`, `routers/stats.py::build_by_place()`), folgt
Zeitraum- und Fahrzeugfilter - und **erscheint nur, wenn im gefilterten
Zeitraum mindestens ein Vorgang "Zuhause" oder "Arbeit" ist** (sonst ist die
Liste leer; ausdruecklicher Wunsch des Nutzers, eine Aufteilung "100 %
unterwegs" sagt nichts). Vorgaenge ohne Anbieter zaehlen als unterwegs, nicht
umgelegte Gebuehrenperioden beim Ort ihres Anbieters. Beide Apps rechnen
dieselbe Aufteilung lokal nach (ihr Dashboard entsteht immer lokal) -
Regelaenderungen hier dort mitziehen.

In den Apps ersetzt das Feld ausserdem die lokale Liste "oeffentliche
Anbieter" des Tarifrechners (siehe dort). Voraussetzung fuer den spaeteren
Erstattungsbericht fuer den Dienstwagen (Heimladungen).

## Fahrzeugkosten, Wertverlust und Leasing (`vehicle_costs.py`, `routers/vehicle_costs.py`, `templates/vehicle.html`, ab 2026-10-10, v0.32.0)

Beantwortet "was kostet mich das Auto insgesamt je km" - Laden ist dabei nur
ein Posten. Plan und Entscheidungen des Nutzers (10.10.2026):
`/mnt/project-files/ideen/plan-schritt-3-4.md` (Runde A).

**Sonstige Kosten** (`VehicleCost`, je Fahrzeug): feste Kategorienliste
(`vehicle_costs.CATEGORIES`, "other" faengt den Rest), Wiederholung
`once`/`monthly`/`yearly` mit optionalem inklusivem Enddatum - dieselbe
Ankertag-Logik wie bei den Grundgebuehren (`fees.add_months`). **Ein
Jahresbetrag zaehlt in dem Monat, in dem er faellig ist**, nicht auf zwoelf
Monate verteilt (wie auf dem Konto). Eine Beitragsaenderung ist eine zweite
Zeile. **Seit v0.49.0** (Wunsch des Nutzers 02.11.2026: "Kosten wie Reifen auf
laengere Zeitraeume aufteilen") kann jeder Eintrag optional `spread_months`
tragen: jede Zahlung wird dann gleichmaessig auf so viele Monate ab dem Zahltag
verteilt (`vehicle_costs.spread_shares`, Ankertag-Logik wie oben, Cent-Rundung,
Rundungsrest im LETZTEN Anteil), und es zaehlen wie bei Wertverlust/Leasing nur
begonnene Monate - Reifen fuer 800 EUR auf 48 Monate stehen also nach drei
Monaten mit 50 EUR in den Kosten. Gilt auch fuer wiederkehrende Zahlungen (jede
fuer sich, z. B. Jahresversicherung auf 12 Monate). Basis ist bewusst die Zeit,
nicht die km: die kuenftige Fahrleistung ist unbekannt. 1 Monat wird als NULL
gespeichert. `paid_to_date` bleibt der gezahlte Betrag, `spread_to_date`/
`spread_monthly` (nur Antwort) zeigen den verteilten Stand. Ein Server vor
0.49.0 kennt das Feld nicht - die Apps setzen es dann beim Pull zurueck.

**THG-Quote (seit v0.50.0, Wunsch des Nutzers 04.11.2026)** ist keine eigene
Tabelle, sondern die Kategorie `thg` an `VehicleCost`
(`vehicle_costs.CREDIT_CATEGORIES`): `amount` bleibt positiv, gezaehlt wird er
NEGATIV in allen Summen (Gesamtkosten, Kosten je km, Jahresuebersicht,
Kategoriebalken). Verteilt wird immer ueber das Kalenderjahr des Datums
(`thg_shares`, Anteile am 1. jedes Monats), nur begonnene Monate zaehlen - auch
die vor dem Datum (Quote im Mai eingetragen, Januar-April zaehlen schon).
Liegt Kaufdatum bzw. Leasingbeginn (`ownership_start`) in DIESEM Jahr, verteilt
sich der VOLLE Betrag auf die Monate ab dann (Kauf im Juli: 6 x 50 EUR statt
12 x 25) - die Praemie wird auch bei Kauf unter dem Jahr voll ausgezahlt.
`spread_months` wird fuer `thg` immer NULL. `yearly` wiederholt sie je Jahr.
`spread_to_date` ist dann negativ, `spread_monthly` der positive Anteil.
Die Apps sperren die Kategorie gegen einen aelteren Server (der lehnt `thg`
mit 422 ab) ueber ihren neuen `ServerCapabilities`-Mechanismus (Version aus
`/health` bei jedem Sync, Mindestversion je Funktion, Hinweis "Benoetigt
Server X.Y.Z oder neuer", im Local-Only-Modus nie gesperrt). Ein Verkaufs-
oder Leasingende kuerzt die Quote bisher nicht. Strings statt Postgres-Enums (wie `energy_meter`), `label`/`notes`
verschluesselt. Grabstein-Typ `vehicle_cost`; das Loeschen eines Fahrzeugs
legt auch fuer seine Kosten Grabsteine an (ORM-Kaskade), `_purge_owned_data()`
loescht sie vor den Fahrzeugen.

**Kauf/Leasing** sind Felder am `Vehicle` (`ownership` none/purchase/leasing,
PATCH mit `null` laesst es stehen). Leasing: Rate + Sonderzahlung / Laufzeit in
Monaten; ohne Enddatum zaehlt die Sonderzahlung im ersten Monat. Kauf:
Restwertkurve (1. Jahr linear auf 75 %, danach x0,87 je Jahr), ausgewertet
ueber ein **wirksames Alter** = max(Kalenderalter seit Erstzulassung,
km / 15.000). Der Kaufpreis gilt als Wert BEIM KAUF, gerechnet wird mit dem
Verhaeltnis der Kurve zwischen Kaufzeitpunkt und Stichtag - so geht auch ein
Gebrauchter ohne Neupreis. Die km kommen aus den Ladevorgaengen, zwischen zwei
Staenden interpoliert, danach mit der Fahrleistung der letzten 365 Tage
fortgeschrieben (sonst stuende der Wertverlust bei Ladepausen still).
Monatsbetraege laufen in Perioden ab dem Kaufdatum und zaehlen voll, sobald sie
begonnen haben; `depreciation_monthly_override` ersetzt die Kurve komplett.
Alles wird bei jedem Abruf frisch gerechnet, nichts gespeichert.

**Auswertung:** `StatsSummary.vehicle_costs` (Dashboard "Gesamtkosten") folgt
Zeitraum- und Fahrzeugfilter, ist `None` ohne Kosten- und Kauf/Leasing-Angabe;
`charging_cost` ist `total_cost` der Zusammenfassung (inkl. Grundgebuehren),
`cost_per_km` teilt durch `total_km_driven`. Die uebrigen Kennzahlen bleiben
bewusst reine Ladekosten - sonst verzerrte die Versicherung den Preis je kWh.
`GET /api/vehicle-costs/summary` liefert dieselben Bausteine je Kalenderjahr
(km je Jahr: letzter Stand des Jahres minus letzter Stand davor). Kategorie-
Balken in `static/ui.js::renderCostBars` (Dashboard und Seite "Fahrzeug"),
Namen ueber `cost_category_labels` im Template-Kontext.

**Beide Apps rechnen das lokal nach** (`LocalVehicleCostCalculator`), weil ihr
Dashboard lokal entsteht - Regelaenderungen hier dort mitziehen;
`tests/test_vehicle_costs.py` haelt die Faelle fest. Backup: Kauf/Leasing-
Spalten in `vehicles.csv`, `costs.csv` (beides beim Import optional).

**Offen:** echte Kosten im Verbrenner-Vergleich bewusst spaeter.

## Erinnerungen (`reminders.py`, `routers/reminders.py`, ab 2026-10-10, v0.33.0)

Runde B aus `ideen/plan-schritt-3-4.md`. Je Fahrzeug eine Zeile
`models.Reminder`: Art (Vorlage, String statt Enum), optionale Bezeichnung und
Notiz (verschluesselt), faellig am Datum und/oder bei km, Wiederholung in
Monaten und/oder km, Vorlauf (Standard 30 Tage / 1.000 km). **Gespeichert wird
nur die naechste Faelligkeit**; Status, km-Prognose und "naechstes Datum"
rechnet jede Antwort frisch (`reminders.evaluate()`).

**Regeln** (`tests/test_reminders.py` haelt sie fest, die Apps rechnen sie in
`LocalReminderCalculator` nach - Aenderungen dort mitziehen):

- Status `overdue`, sobald das Datum VERSTRICHEN ist (der Tag selbst ist noch
  `due_soon`) oder der km-Stand erreicht ist; `due_soon` im Vorlauf; ohne
  jede Faelligkeit `done` (schon erledigt) bzw. `ok`. Sind Datum und km
  gesetzt, zaehlt, was zuerst erreicht ist.
- km-Stand = juengster der Ladevorgaenge, Fahrleistung aus 90 Tagen mit dem
  letzten Stand VOR dem Fenster als Anker, mindestens 14 Tage Spanne, sonst
  die ganze Historie (dieselbe Regel wie der Tarifrechner).
- "Erledigt" (`POST /api/reminders/{id}/complete`, Standard heute bzw.
  juengster km-Stand): naechstes Datum ab Erledigungsdatum, ausser bei
  `FIXED_DATE_KINDS` (Reifenwechsel, Versicherung, Steuer, THG) - dort laeuft
  der ALTE Faelligkeitstag in Wiederholungsschritten weiter, bis er nach dem
  Erledigen liegt (Reifenwechsel am 20.10. -> naechster wieder am 15.10.).
  km ab dem km-Stand beim Erledigen. Ohne Wiederholung bleibt die Erinnerung
  als `done` stehen.
- Ein neuer Reifensatz (`routers/tires.py::create_tire_set`) hakt
  `tire_winter`/`tire_summer` ab, wenn er hoechstens 90 Tage VOR deren
  Faelligkeit liegt - ein nachgetragener alter Wechsel soll nichts abhaken.
- "Erledigt" schlaegt eine Kostenkategorie vor (`cost_category`); THG ist eine
  Einnahme und bekommt keinen Vorschlag.

**Mail** (`notifications.py::_run_reminders`, im 15-min-Takt): je Erinnerung
eine Mail beim Eintritt in den Vorlauf und eine beim Ueberfaelligwerden,
mehrere eines Nutzers in EINER Mail. Merker `Reminder.notified_stage`, geleert
bei jeder Aenderung der Faelligkeit (PATCH, Erledigt); nur Serverzustand, nicht
im Sync. Schalter `User.notify_reminders` (Standard an) - in
`NotificationSettingsUpdate` bewusst optional, damit aeltere Clients ihn nicht
zuruecksetzen.

Web: Bereich "Erinnerungen" auf der Seite "Fahrzeug" (`#reminders`) mit
Erledigt-Dialog, der danach das Kostenformular vorbelegt; Banner oben im
Dashboard nur bei bald faelligen/ueberfaelligen, bewusst ohne Zeitraumfilter.
Sync mit Grabstein-Typ `reminder`, Backup `reminders.csv` (optional).

## Reale Reichweite je Temperatur (`range_estimate.py`, ab 2026-10-11, v0.34.0)

Schritt 5 aus `ideen/plan-schritt-5.md`. `GET /api/stats/temperature` liefert
zusaetzlich `range`: Reichweite 100 -> 0 % = Nennkapazitaet / Verbrauch AB AKKU,
in 5-Grad-Schritten ueber den gemessenen Bereich plus immer 0 und 20 Grad
(`extrapolated` ausserhalb), dazu `curve` je ganzem Grad -20..40 fuer den
Reichweitenrechner der Apps (die interpolieren nur, kennen das Kurvenmodell
nicht). Nur bei genau EINEM Fahrzeug mit Akkukapazitaet.

**Entscheidungen des Nutzers (11.10.2026):** Ladeverlust herausrechnen, wenn
bekannt; Akku-Index NICHT einrechnen (kein echter SoH); der Rechner nur in den
Apps (Tools-Reiter), im Web nur die Kachel.

**Ab Akku je Fahrt, nicht pauschal:** die Verbrauchswerte sind aus GELADENEN kWh
gerechnet. Geteilt durch (1 + Verlust) werden nur Fahrten, deren Vorgang an der
Ladesaeule gemessen wurde - geschaetzte Energie und Fahrzeugmessung sind schon
ab Akku. Dann wird eine eigene Kurve (`build_trend`) durch die korrigierten
Punkte gelegt; sie kann ein anderes Modell haben als die angezeigte. Verlust =
energiegewichteter Gesamtwert aus `battery.collect_points` (AC und DC gemischt,
wie die Fahrten), ab `MIN_LOSS_SESSIONS` (3), nie negativ; sonst `loss_pct`
None und die Oberflaeche sagt, dass die Reichweite eher zu niedrig ist. Werte
unter 8 kWh/100 km (ein hochgerechneter Ast gegen null) werden weggelassen.

**Nebenbei behoben:** `trend` in derselben Antwort lieferte `model`, `curve`,
`breakpoint_c` usw. seit v0.25.0 nie aus - der Router reichte nur die
Gerade durch; Web und Apps fielen deshalb immer auf die Gerade zurueck.

## Erstattungsbericht Dienstwagen (`reimbursement.py`, `routers/reimbursement.py`, `templates/reimbursement.html`, ab 2026-10-11, v0.35.0)

Schritt 8 aus `ideen/plan-schritt-8.md`. Seit 2026 erstattet der Arbeitgeber
den Strom fuer Heimladungen je kWh statt ueber Monatspauschalen; der Bericht
ist der Nachweis. **Entscheidungen des Nutzers (11.10.2026):** beide
Erstattungsarten je Fahrzeug waehlbar (pauschal je kWh mit "gueltig ab",
Vorschlag 0,34 EUR, oder tatsaechliche Kosten optional inkl. Grundgebuehr),
geschaetzte kWh zaehlen mit und sind markiert, PDF im Web nur ueber die
Druckansicht (keine PDF-Bibliothek), optionale Monatsmail mit CSV (Standard
aus), nur Heimladungen - kein Abschnitt fuer privat bezahlte oeffentliche
Ladungen.

**Daten:** Felder am `Vehicle` (`is_company_car`, `reimbursement_mode`
flat/actual als String, `reimbursement_include_fees`, `employee_name`/
`employee_number`/`license_plate` verschluesselt, `reimbursement_monthly_mail`,
Merker `reimbursement_last_mailed` "YYYY-MM" nur Serverzustand). PATCH mit
`null` laesst Schalter und Art stehen (`routers/vehicles.py::_KEEP_ON_NULL`).
Saetze als eigene Tabelle `ReimbursementRate` (`valid_from`, `rate_per_kwh`),
synchronisiert wie die Fahrzeugkosten, Grabstein-Typ `reimbursement_rate`,
Kaskade mit dem Fahrzeug, `_purge_owned_data()`, Backup
`reimbursement_rates.csv` (optional).

**Regeln** (Docstring in `reimbursement.py`, `tests/test_reimbursement.py`; die
Apps rechnen sie in `LocalReimbursementCalculator` nach - Aenderungen dort
mitziehen): nur Vorgaenge des Fahrzeugs mit Anbieter `charging_place == home`;
Zeitraum ueber den lokalen Kalendertag, beide Enden inklusive; pauschal gilt
der Satz mit juengstem `valid_from` <= Ladetag, davor keiner (Betrag `null`,
gezaehlt); tatsaechlich `price_total`, sonst `price_per_kwh` x kWh, sonst
letzter Anbieterpreis der Lade-Art, plus optional `fee_share`; kWh-Herkunft
`estimated` vor dem effektiven Messort. Summen sind Summen der gerundeten
Einzelbetraege.

**Formate:** JSON und CSV aus demselben Endpunkt; CSV in Nutzersprache, auf
Deutsch mit Semikolon und Dezimalkomma plus BOM (so oeffnet Excel sie direkt).
Die Druckansicht blendet per `@media print` (style.css) alles ausser
`#rb-report` aus. Die Monatsmail (`notifications.py::_run_reimbursement_reports`)
schreibt den Merker auch bei fehlgeschlagenem Versand fort, wie der
Monatsbericht. `mailer.send(attachments=...)` macht daraus multipart/mixed.

## Jahres- und Monatsrueckblick (`review.py`, ab 2026-10-11, v0.36.0)

Schritt 11 aus `ideen/plan-schritt-11.md`, verbindlich fuer alle drei Repos ist
`ideen/schritt-11-vertrag.md`. Eine Seite je Kalenderjahr oder -monat, alles
aus vorhandenen Daten: die grossen Zahlen mit Vergleich zur Vorperiode, die
Ersparnis gegenueber einem Verbrenner, Rekorde, Verteilung und (beim Jahr) kWh
je Monat. `GET /api/stats/review?period=year|month&year=&month=&vehicle_id=`
liefert alles in einer Antwort (`schemas.ReviewOut`).

**Entscheidungen des Nutzers (11.10.2026):** die Apps rechnen den Rueckblick
LOKAL als Ansicht nach (Tools -> "Rueckblick", auch im Local-Only-Modus) - die
Regeln liegen damit wie beim Dashboard zweimal, Aenderungen in `review.py`
MUESSEN dort mitgezogen werden (`tests/test_review.py` haelt sie fest); das
**Vergleichsfahrzeug ist global** je Nutzer, auf dem Server gespeichert und mit
den Apps synchronisiert; der **Jahresrueckblick per Mail ist Standard an**, die
Monatszusammenfassung (= der bestehende Monatsbericht) Standard aus; **beide
Schalter in Web und Apps**. Zusaetzliche Rekorde: laengste Strecke zwischen
zwei Ladungen, sparsamster/durstigster Monat (nur im Jahr, ab zwei Monaten mit
Wert).

**Regeln, die nicht offensichtlich sind:**

- Zugeordnet wird ueber den lokalen Kalendertag von `start_time`, beide Enden
  inklusive. Gerechnet wird aber immer ueber die GANZE Historie und erst danach
  gefiltert: Verbrauch (Kette, `consumption.py`), km (Anker = letzter Stand
  desselben Fahrzeugs VOR dem Zeitraum, ohne den der erste im Zeitraum;
  negativ wird 0) und Grundgebuehren (Umlage ueber alle Vorgaenge, `fees.py`).
  Seit 0.49.1 rechnet `StatsSummary.total_km_driven` genauso (vorher ohne
  Anker).
- `cost` enthaelt den Gebuehrenanteil und die nicht umgelegten Perioden, die im
  Zeitraum beginnen - letztere nur ohne Fahrzeugfilter (wie im Dashboard).
- `previous` ist null, wenn die Vorperiode keinen Vorgang hat; `savings` null
  ohne gefahrene km. `saved_eur` darf negativ sein.
- Rekorde je kWh nehmen den Saeulenpreis OHNE Grundgebuehr (der Anteil ist kein
  Merkmal des Vorgangs) und nur Vorgaenge ab 1 kWh mit Preis; Minimum/Maximum
  und Temperaturrekorde erst ab zwei Kandidaten. Gleichstand: der fruehere
  Vorgang (start_time, dann id); bei Ladeort/Anbieter mehr kWh, dann
  alphabetisch.
- **Gerundet wird erst in der Anzeige** - die Antwort traegt rohe Werte (anders
  als `/summary`), damit Summen in Web, Mail und Apps nicht durch
  Zwischenrundung auseinanderlaufen. Ausnahme: `split.by_place` kommt aus
  `routers/stats.py::build_by_place()` und ist dort schon gerundet.

**Vergleichsfahrzeug** (`routers/combustion_vehicle.py`): Spalten
`combustion_*` am `User`, `GET`/`PUT /api/combustion-vehicle`. Ohne gespeicherte
Werte liefert GET die Standardwerte (`review.COMBUSTION_DEFAULTS`: Benzin 7,0 l
zu 1,75 EUR, Diesel 5,8 l zu 1,65 EUR, Strommix 0,36 kg/kWh) mit
`configured=false` - die Apps erkennen daran, dass sie ihre lokalen Werte nicht
ueberschreiben muessen. PUT verlangt alle vier Felder. CO2 nur Tank-to-Wheel
(2,37/2,65 kg/l) wie das App-Tool "Vergleich mit Verbrenner" im Modus Betrieb.
Nicht im Backup - Nutzer-Spalten stehen dort generell nicht drin.

**Mails** bauen auf derselben Funktion `build_review()` auf wie der Endpunkt
(`notifications.py::_review_rows`). Jahresrueckblick
(`_run_yearly_reviews`, 15-min-Scheduler): ab dem 1. Januar einmal fuers
Vorjahr, nur mit mindestens einem Vorgang; Merker `last_yearly_review_year`
auch ohne Versand. Bewusst OHNE Zeitfenster: wer das Update mitten im Jahr
einspielt oder den Schalter spaeter einschaltet, bekommt den Rueckblick aufs
Vorjahr einmal nachgereicht - so gewollt (Entscheidung des Nutzers
11.10.2026: beim Einspielen von v0.36.0 im Oktober darf der Rueckblick auf
2025 einmalig rausgehen). Der Monatsbericht bekommt Vormonatsvergleich, Ersparnis und Rekorde
dazu, sein Knopf fuehrt auf `review#period=month&...`. `notify_yearly_review`
ist in `NotificationSettingsUpdate` optional (aeltere Clients).

**Web:** Seite `review` (oberste Ebene, Zustand im Hash, damit Kachel und Mail
direkt verlinken koennen), Druckansicht ueber dieselbe `@media print`-Regel wie
der Erstattungsbericht (`#rv-report.print-area`), Kachel im Dashboard (ab 1.
Dezember das laufende Jahr, sonst das Vorjahr; bleibt auch ohne Vorgaenge als
Einstieg stehen), Abschnitt "Vergleichsfahrzeug" und Schalter "Jahresrueckblick
per Mail" in den Einstellungen. Zeilen ohne Daten fallen weg statt "–".
`renderVerticalBarChart` ist dafuer aus `index.html` nach `static/ui.js`
gewandert.

## BMW CarData (`bmw_cardata.py`, `bmw_cardata_poller.py`, `routers/bmw_cardata.py`, ab 2026-10-11, v0.37.0)

Dritte automatische Quelle neben HA-Push und MyŠkoda-Poller, fuer BMW/MINI.
Anlass: Recherche, wie die App EEVEE an Fahrzeugdaten kommt (offizielle
Hersteller-Schnittstellen, bei BMW CarData) - Entscheidung des Nutzers
11.10.2026: "bmw cardata bauen". Nur Server und Web-UI, Apps und HA
unveraendert. **Nicht gegen die echte BMW-API getestet** (kein Konto in der
Umgebung) - gebaut nach der oeffentlichen Doku und der Swagger-Beschreibung.

**Warum die Ladehistorie und kein Streaming:** BMW bietet zusaetzlich einen
MQTT-Stream. Der braeuchte einen dauerhaft offenen Client im Server und eine
Zustandsmaschine wie beim MyŠkoda-Poller. `GET /customers/vehicles/{vin}/
chargingHistory` liefert dagegen fertige Vorgaenge (Start, Ende, SoC,
km-Stand, Position, `energyConsumedFromPowerGridKwh`) - also keine
Zustandsmaschine, keine Rueckdatierung, keine Nacherkennung. Scope bewusst nur
`authenticate_user openid cardata:api:read`.

**Anmeldung:** Device Code Flow mit PKCE gegen `customer.bmwgroup.com/gcdm`.
`POST .../auth/start` legt `pending_*` an (Device-Code und Verifier
verschluesselt), die Web-UI fragt `POST .../auth/poll` im von BMW genannten
Intervall, bis `connected`/`expired`. Danach EIN Abruf der
Fahrzeugzuordnungen: BMW liefert nur fuer PRIMARY-Zuordnungen Daten; ist genau
eine da und keine FIN eingetragen, wird sie uebernommen. Access-Token 1 h,
Refresh-Token 2 Wochen, jede Erneuerung liefert einen neuen - der Abruf alle
4 h haelt ihn also am Leben. Abgelehnte Erneuerung -> `auth_error`, Mail beim
Uebergang (Schalter `notify_myskoda_error`, "automatische Erfassung steht
still").

**Kontingent:** 50 Anfragen je 24 h und KONTO (CU-429), geteilt mit allen
Clients, z.B. der HA-Integration `bmw-cardata`. Der Poller zaehlt seine eigenen
je UTC-Tag (`requests_today`) und laesst `RESERVE_REQUESTS` (10) uebrig; die
Token-Erneuerung zaehlt nicht (Anmeldedienst, nicht Kunden-API).

**Fenster und Cursor:** gelesen wird ab `history_cursor` (erstmals
`initial_history_days`, Standard 30) in Fenstern von hoechstens 30 Tagen; liegt
das Fenster noch in der Vergangenheit, geht es nach 2 min weiter. In der
Gegenwart angekommen bleibt der Cursor 3 Tage zurueck, weil BMW Vorgaenge
verspaetet nachreicht - die `external_session_id`
(`bmw-<Vehicle.id>-<Epoch-Start>`, wie beim MyŠkoda-Poller ohne FIN) macht das
zweite Lesen folgenlos. Mehr als `MAX_PAGES` Seiten: Cursor auf den juengsten
gelesenen Vorgang.

**Was aus einem Eintrag wird** (`HistorySession.parse`, Tests in
`tests/test_bmw_cardata.py`):
- Epoch-Sekunden -> naive LOKALZEIT (wie `start_time` ueberall).
- `energyConsumedFromPowerGridKwh` ist netzseitig gemessen, also wie ein
  Wallbox-Zaehler: `energy_is_estimated=false`, `energy_meter="charger"`. Das
  Normalisieren gegen den Anbieter laeuft danach wie beim HA-Push - steht der
  Anbieter auf "Fahrzeug", bleibt "charger" als Ausnahme stehen.
- AC/DC liefert die API nicht: ueber 23 kW (Block-Leistung oder kWh/Dauer) ist
  DC, ein BMW laedt AC mit hoechstens 22 kW.
- Meilen werden umgerechnet; 0/0-Koordinaten verworfen; Energie ausserhalb
  0-250 kWh verworfen (dann Schaetzung aus dem SoC).
- Anbieter: erst Ladeort wie ueberall, sonst der von BMW erkannte
  Ladepunkt-Betreiber, wenn ein eigener Anbieter genau so heisst. Es wird nie
  ein Anbieter angelegt (sonst fuellte sich die Liste mit BMW-Schreibweisen).
- Eintraege ohne Energie UND ohne SoC-Zuwachs (Vorklimatisierung am Kabel)
  werden nur protokolliert.

**Aufraeumen:** Config und Protokoll haengen per FK am Fahrzeug, kein Sync,
kein Grabstein, nicht im Backup (wie der MyŠkoda-Key). `delete_vehicle` und
`_purge_owned_data()` loeschen sie vorher mit.

**Offen:** Praxistest mit einem echten BMW-Konto - insbesondere Form der
Mappings-Antwort, ob BMW den `from`/`to`-Bereich begrenzt, und ob
`averagePowerGridKw` fuer die AC/DC-Ableitung taugt.

## VW-Datenportal nach EU Data Act (`vw_data_act.py`, `vw_data_act_poller.py`, `routers/vw_data_act.py`, ab 2026-10-14, v0.39.0)

Vierte automatische Quelle, fuer alle Konzernmarken ausser Porsche (VW, VW
Nutzfahrzeuge, Audi, Škoda, SEAT, Cupra, Bentley). Anlass: Cupra Tavascan -
der markeneigene Cupra-Weg steckt seit 2026 hinter Geraete-Attestierung und
ist vom Server aus nicht nutzbar. Plan und Recherche:
`/mnt/project-files/ideen/plan-vw-eu-data-act.md`. Entscheidung des Nutzers
14.10.2026: "so wie geplant" umsetzen, universell fuer den Konzern. Nur Server
und Web-UI, Apps und HA unveraendert.

**Uebernommen statt eingebunden:** Login und Auswertung sind aus den
MIT-lizenzierten Projekten HA_VAG-EU-Data-Act (`api.py`) und
carconnectivity-connector-vw-eu-data-act (`client.py`, `dataset.py`,
`brands.py`) auf synchrones httpx portiert, mit Lizenzhinweis im
Modul-Docstring. Eine Abhaengigkeit haette `requests` plus das
CarConnectivity-Framework mitgebracht, und der nachgebaute Login muss bei
Aenderungen durch VW ohnehin selbst geflickt werden.

**Login:** OIDC gegen `identity.vwgroup.io` mit E-Mail und PASSWORT (je Marke
eine `client_id`, `state = land__sprache__MARKE`), Formularfelder aus HTML und
JS-`templateModel`. Nach VWs Bitte an Community-Clients (Oktober 2026):
Produkt-User-Agent `lademonitor-server/<Version>`, kein Abruf der
Portal-Startseite, hoechstens 10 Weiterleitungen nur auf Identity-/Portal-Host,
Halt beim `/services/callbacklogin` (setzt das Cookie `access_token`), die
optionale Marketing-Frage wird ueber ihren `callback` uebersprungen. Eine
AGB-Zwischenseite oder andere Zustimmungsfrage wird **nie** beantwortet
(anders als carconnectivity mit `accept_terms_on_login`) - das ist ein
`auth_error` mit Hinweis, sich einmal im Browser anzumelden. Der angemeldete
Client lebt im Prozess weiter (`vw_data_act_poller._clients`, je Config, ueber
einen Fingerabdruck der Zugangsdaten verworfen), bei 401/403 genau einmal neu
anmelden.

**Ladeerkennung geteilt:** die Zustandsmaschine aus dem MyŠkoda-Poller liegt
seitdem in `charge_detection.py` (`DetectionSource` liefert Bezeichnung,
`external_session_id`-Praefix `vwda`, Protokollfunktion, Rueckdatierungsfenster),
die Zustandsspalten als `models.ChargeDetectionStateMixin` - Spaltennamen in
`myskoda_configs` unveraendert, neu nur die drei Energie-Spalten (Migration).

**Ein Bericht je ZIP:** ein ZIP enthaelt mehrere Berichte ohne Reihenfolge;
`Dataset.by_field()` nimmt je Feld den frischesten Wert (`timestampUtc`, sonst
stabil der kleinste Schluessel), bekannte Ladeauftrags-Kopien nur als Notbehelf
und beim SoC nie (die bedeuten "SoC bei Ladebeginn"). `captured_at` ist das
juengste `car_captured_time`, im flachen Format das juengste `timestampUtc`.
ZIPs werden nach `createdOn` aufsteigend verarbeitet, der Cursor
(`last_dataset_created`/`_name`) rueckt NACH jedem ZIP vor und wird committet.
Der erste Abruf liest nur das juengste ZIP (Ausgangszustand) - die rollierende
Liste nachzuspielen wuerde alte Vorgaenge anlegen, die es vielleicht schon von
Hand gibt. `_no_content_found.zip` wird nie geladen. Leere Liste: Kennung der
Datenanfrage einmal neu holen (der Nutzer hat sie evtl. neu angelegt).

**Kabel steckt?** Zuerst `plug_states.*.plug_connection_state` (bzw.
`charging_plug1_connectionstate`), sonst aus dem Ladezustand (READY/CHARGING/
PURPOSE_REACHED/CONSERVATION = steckt, NOT_READY/OFF/DISCHARGING = steckt
nicht). Laesst sich beides nicht sagen, ist `charging_state` None und die
Zustandsmaschine entscheidet nichts. Enum-Werte kommen manchmal als Index
(`ENUM_MEMBERS`).

**Gemessene Energie:** `battery_state_report.charge_energy` (flach
`charged_energy` in 0,1 kWh). Ob er je Vorgang oder insgesamt zaehlt, ist
nicht dokumentiert - `charge_detection._add_energy()` summiert nur Zuwaechse
(faellt der Wert, hat er neu begonnen), Ausgangswert ist der letzte Stand VOR
dem Einstecken, ohne einen solchen null (bis 250 kWh, sonst Gesamtzaehler).
`tests/test_charge_detection.py` haelt beide Varianten fest. **Der Enyaq
zaehlt je Vorgang** (echte Daten 18./19.10.2026: 13 kWh im ersten Ladebericht
bei SoC 10 -> 25 %, nach dem Ausstecken bleibt der Wert bis zum naechsten
Einstecken stehen). Dort ausserdem gesehen: zwischen Einstecken und erstem
Ladebericht kamen fast zwei Stunden lang nur Teilberichte ohne Ladezustand -
Startzeit und Start-SoC des Vorgangs sind dann zu spaet bzw. zu hoch, weil die
Rueckdatierung am Alter des letzten SoC-Berichts scheitert. Offen.
Messort `vehicle`, also ohne Ladeverluste: faellt aus der Verlustrechnung,
zaehlt im Akku-Index in der eigenen Gruppe. Die Rueckdatierung aendert bei
gemessener Energie nur SoC-Start und Startzeit.

**Start-SoC aus der Energie (v0.44.1, v0.44.2):** traegt der Bericht beim
Einstecken keinen SoC, ist `open_soc_start` der letzte bekannte Wert - nach
einer Fahrt zu hoch (ID.3 20.10.2026: 77 % aus einem Bericht 99 km vorher,
gemessen 23 kWh bis 90 %, bei 52 kWh netto echt ~46 %).
`charge_detection.energy_based_start()` rechnet bei gemessener Energie und
Akkukapazitaet `soc_end - kWh/Kapazitaet` und nimmt das, wenn es niedriger
liegt - nur nach unten, nicht unter 0 %. Wie viel niedriger, haengt am
Kilometerstand (Wunsch des Nutzers 21.10.2026): der Kilometerstand aus
DEMSELBEN Bericht wie der SoC (`last_soc_odometer_km` ->
`open_soc_start_odometer_km`) gegen den beim Stecken. Gefahren: ab 2 Punkten;
nicht gefahren: nie (frischer Wert); unbekannt: ab 5 Punkten. Haengt an einer
korrekt eingetragenen NETTO-Kapazitaet; die Startzeit bleibt.

**Zaehler je Vorgang, Ruecksprung zwischen zwei Berichten (v0.51.1):** beim
ID.3 (07./09.11.2026) kamen waehrend der Ladung fast nur Berichte ohne
Ladezustand; der Server zog den Zaehlerstand der vorigen Ladung ab (16 statt 31,
12 statt 43 kWh), und am 09.11. kam der erste Ladezustand erst nach Ladeende
(Vorgang 100 % -> 100 %, 0 kWh statt 22 -> 100 %). Seitdem merkt sich
`energy_counter_per_session` (Mixin, faellt der Zaehler einmal um mehr als
0,5 kWh), dass er je Vorgang zaehlt - die erste Aenderung nach dem Einstecken
zaehlt dann ab null. `open_energy_first_kwh` (Zaehler beim ersten Bericht mit
Kabel) bzw. ein schon gestiegener SoC beim ersten Bericht zeigen, dass die
Ladung schon lief: `energy_based_start` rechnet den Start-SoC dann auch aus
einem frischen Wert nach, nie unter den SoC vor dem Einstecken (der Zaehler
zaehlt Standby am Kabel mit), und zieht die Startzeit mit
(`_energy_backdated_time`, ohne Leistung bis zum Bericht davor). Die
Nacherkennung (`missed_energy`) bleibt bewusst bei der Differenz - ein spaeter
Nachlauf desselben Vorgangs saehe sonst wie eine neue Ladung aus.
`battery_level_HV.value` (kommt teils allein, ohne Ladezustand) wird weiterhin
nicht ausgewertet.

**Keine Position** - Geo-Matching greift nicht, Ort und Anbieter traegt man
beim Pruefen nach. Temperatur: `outside_temperature` (dK), sonst die
`outdoor_temperature*`-Varianten, plausibel -50..60 Grad.

**Fehler:** `auth_error` -> 60 min Pause und Mail beim Uebergang; 404 auf die
Metadaten -> `no_request` (Datenanfrage fehlt/abgelaufen, rund 12 Monate
Laufzeit) -> 60 min und Mail; 429 -> `Retry-After` bzw. 15 min; sonst 5/15/30
min (`error_streak`). Mails am Schalter `notify_myskoda_error`.

**Erste echte Datensaetze (Skoda Enyaq, 15.10.2026):** Format wie erwartet
(`{"vin", "user_id", "Data": [{key, dataFieldName, value}]}`), aber ohne
`timestampUtc`. Es gibt zwei Arten von Berichten: vollstaendige (rund 80
Felder: `battery_state_report.soc`, `battery_level_HV.value`, `mileage.value`,
`battery_state_report.charge_power`, Ladezustand, `car_captured_time`) und
Teilberichte (rund 20 Felder, nur Einstellungen und Ladezustand, KEIN SoC).
Deshalb laesst `apply_snapshot()` seit v0.40.1 `last_soc` stehen, wenn ein
Bericht keinen SoC hat. Nicht gesehen: `plug_states.*`, `charge_energy`,
Aussentemperatur (`min_/max_temperature` = 15,5/17,0 sind vermutlich Klima- oder Akkuwerte,
nicht aussen). Viele Felder kommen OHNE Praefix (`value`, `state`, `timestamp`,
`car_captured_time` mehrfach) - mehrdeutig, deshalb nicht ausgewertet. Ein
Ladevorgang war in den Daten noch nicht dabei.

**Kein Verlauf im ZIP (v0.41.1):** in den echten Daten kommt jeder Schluessel
(Datenelement-UUID aus dem Datenkatalog) genau einmal vor, die Reihenfolge ist
gemischt, und mehrere `car_captured_time` gehoeren zu verschiedenen
Berichtsarten (`message_id` RPT_2, RPT_3 ...). Ein ZIP ist also der letzte
Stand je Datenfeld, keine Zeitreihe - einzelne Berichte darin lassen sich
nicht sauber trennen und nacheinander auswerten (HA_VAG versucht es ueber die
Position im Array, Issue #45, und raeumt selbst ein, dass das nicht
zuverlaessig ist). Ein kurzer Vorgang komplett zwischen zwei Datensaetzen
bleibt deshalb unsichtbar fuer die Zustandsmaschine. Dagegen greift die
Nacherkennung seitdem auch ueber den Energiezaehler (Zuwachs ab
`MISSED_SESSION_MIN_ENERGY_KWH` = 1 kWh, gleiche Regel wie `_add_energy`),
nicht nur ueber den SoC-Sprung ab 5 Punkten - ein 10-min-AC-Vorgang (rund 2
kWh, 3 %) fiel vorher durch. Ohne Energiezaehler (der Skoda liefert bisher
keinen) bleibt es beim SoC-Sprung.

**Erste echte Daten vom ID.3 (18./19.10.2026, zweites Konto):** der ID.3
meldet den Energiezaehler je Vorgang (`charge_energy` 0 -> 16 kWh bei einer
Ladung auf 100 %), aber zwischen Einstecken und Ladeende kamen nur Berichte
ohne Ladezustand - der erste mit Zustand stand schon auf 100 % und "bereit".
Bis 0.42.1 wurde der Vorgang deshalb verworfen (Ausgangswert = 16 kWh, kein
SoC-Zuwachs); seitdem entsteht er, aber mit Start-SoC 100 % und der Startzeit
des ersten Berichts mit Zustand. Ausserdem kommen ZIPs nicht immer in
zeitlicher Reihenfolge des INHALTS: ein spaeteres ZIP trug den Stand von
05:24 (Kabel steckt), nachdem schon 06:02 (Kabel gezogen) verarbeitet war.
Seit v0.43.2 ueberspringt `vw_data_act_poller._apply()` ein ZIP, dessen
`captured_at` aelter ist als `last_captured_at`. Ausserdem entsteht seit v0.43.2 ein Vorgang
immer, wenn waehrend des Steckens einmal ein echter Ladezustand gemeldet wurde
(`DetectionSource.charging_states`, Merker `open_charging_seen`) - auch ganz
ohne SoC, Leistung und Zaehler, dann mit Luecken und `needs_review`.
Entscheidung des Nutzers 19.10.2026: lieber unvollstaendig als gar nicht. Ein ZIP kann ausserdem zwei
Ladezustaende tragen: den des Standardberichts und die Kopie aus einem
Ladeauftrag (`RbcStateReportForStopChargingJob`), siehe `REPORT_COPY_KEYS`.

**Umzug des Portals (v0.56.2):** Mitte November 2026 zog das Portal nach
`eu-data-act.vwgroup-datahub.com`; die alte Adresse leitet alles per 301 um,
API-Pfade auf `/euda-b2u/...` (404). `BASE_URL` ist die neue Adresse, die
OIDC-`redirect_uri` blieb zunaechst auf der alten (wie in hass-vw-eu-data-act
0.3.4); der Login folgt ueber beide Hosts und haelt erst am Callback an, der
nicht nur weiterleitet. Kommt bei einem Abruf eine Umleitung, meldet `_get()`
das statt "kein JSON". Gegen das echte Portal hier nicht pruefbar (Netz
gesperrt). **Seit v0.60.2 zeigt die `redirect_uri` auf die NEUE Adresse:** mit
der alten scheiterte jede Anmeldung mit "Cookie access_token fehlt" (Meldung
des Nutzers 17.12.2026, letzte Daten 16.11.) - der Code kam ueber die 301 zwar
am neuen Callback an, eine Sitzung entstand aber nicht. HA_VAG-EU-Data-Act ab
0.6.54, CarConnectivity-connector-vw-eu-data-act und evcc nehmen ebenfalls die
neue. Der Mechanismus (Code-Eintausch mit nicht passender redirect_uri) ist
gefolgert, nicht am echten Portal beobachtet; die Fehlermeldung nennt deshalb
jetzt Status und Ziel der Weiterleitung des Callbacks.

**Neuer Identity-Dienst (v0.60.3):** nach 0.60.2 klappte der Login beim
VW-Konto (ID.3), beim Škoda-Konto nicht (Callback leitete ohne Cookie nach
`/content/euda/de/de/login.html`). VW zieht die Marken nach und nach auf
`group.identity.vwgroup.io` um (Dezember 2026 laut HA_VAG-EU-Data-Act #98:
Audi, Škoda, Bentley); dort startet das Portal den Login mit einer Nonce
(Cookie `login_nonce`), die sein Callback prueft. Der Login beginnt deshalb
wie der Anmeldeknopf beim Servlet `/services/redirect/authentication?brand=
<MARKE>&method=login` (Referer `<BASE_URL>/<land>/<sprache>/login.html`,
sonst 500) und nimmt die Authorize-URL aus dessen `redirect.html?redirect=`
- nur https auf einem der beiden Identity-Hosts; sonst die selbst gebaute
klassische URL. Der neue Dienst meldet ueber Auth0 an (`/u/login`, E-Mail und
Passwort in EINEM POST an die Seitenadresse mit `?state=`); die neuere
Marketing-Frage (`/v2/login/ui/marketing-consent`) wird per POST auf
`.../skip` mit den Werten der Seite ohne Haken uebersprungen. Das Servlet ist
der Anmeldeknopf, keine CMS-Seite - VWs Bitte, keine Portalseiten zu laden,
bleibt eingehalten. Nachgebaut nach HA_VAG 0.7.0, nicht am echten Portal
geprueft.

**Sonstiges:** Einschalten wird mit 422 abgelehnt, wenn fuer das Fahrzeug
MyŠkoda oder BMW CarData aktiv ist. E-Mail, Passwort, FIN und Rohdaten
verschluesselt (`database.py`-Listen), Passwort nie in der Antwort
(`has_password`), nicht im Backup, kein Sync; `delete_vehicle` und
`_purge_owned_data()` loeschen Config und Protokoll mit. Tests:
`tests/test_vw_data_act.py` gegen ein nachgebautes Portal (Login inkl.
falschem Passwort, AGB, Marketing-Frage, abgelaufener Sitzung) und
`tests/test_charge_detection.py`.

## Renault (`renault.py`, `renault_poller.py`, `routers/renault.py`, ab 2026-10-16, v0.42.0)

Fuenfte automatische Quelle, fuer Renault und Dacia mit My-Renault-Konto.
Anlass: Dominique wollte die Home-Assistant-Integration `renault` (HA core,
Bibliothek `renault-api` von hacf-fr, MIT) im Server nachgebaut haben. Nur
Server und Web-UI, Apps und HA unveraendert. **Nicht gegen ein echtes Konto
getestet** (keins in der Umgebung).

**Uebernommen statt eingebunden**, wie beim VW-Datenportal: `renault-api`
bringt aiohttp, marshmallow-dataclass und PyJWT mit und ist async; portiert
ist nur der benoetigte Teil auf synchrones httpx, mit Lizenzhinweis im
Modul-Docstring. Die Schluessel (Gigya-API-Key je Region, Kamereon-`apikey`)
sind die oeffentlichen der My-Renault-App, wie in renault-api. `LOCALES`
haelt sie je Land; fr_LU, en_AU und es_MX haben eigene.

**Anmeldung:** Gigya `accounts.login` mit E-Mail und Passwort ergibt einen
`login_token` (lange gueltig), daraus je Abruf ein JWT (`getJWT`, 15 min,
gecacht) und einmal die `personId`; Kamereon liefert zur Person die Konten,
genommen wird das `MYRENAULT`-Konto. Login-Token, Geraete-Kennungen
(gmid/ucid aus `webSdkBootstrap`) und Konto-ID liegen verschluesselt in
`RenaultConfig`, damit ein Neustart nicht neu anmeldet - und vor allem nicht
erneut einen Code verlangt. Ein abgelaufener Login-Token (403005/403013) wird
einmal per Passwort erneuert.

**Zwei-Faktor:** antwortet Gigya mit 403101, verlangt Renault einen Code per
E-Mail (initTFA -> getEmails -> sendVerificationCode -> completeVerification ->
finalizeTFA, danach Login erneut; das Geraet ist dann vertraut). Den Code kann
nur der Nutzer eintragen, deshalb startet ausschliesslich der Knopf
"Anmelden" (`POST .../login`) diesen Weg und gibt `code_sent` zurueck;
`POST .../login/code` schliesst ihn ab. Die offene Abfrage liegt nur im
Prozess (`renault_poller._pending`, 15 min) - ein Neustart dazwischen heisst
"erneut anmelden", das ist hingenommen. Stoesst der HINTERGRUND-Abruf auf
403101, schickt er bewusst keinen Code (der Nutzer saehe ihn nie), sondern
setzt `tfa_required`, 60 min Pause und Mail beim Uebergang.

**Was abgefragt wird:** `battery-status` (v2) bei jedem Abruf - Kabel
(`plugStatus`), Ladezustand (`chargingStatus` als Float, 1.0 = laedt),
SoC, Leistung. `cockpit` (km), `location` und `hvac-status`
(Aussentemperatur) nur beim ersten Abruf, beim Ein-/Ausstecken und bei einem
SoC-Sprung fuer die Nacherkennung (`_needs_details()`) - Renault erlaubt rund
60 Anfragen je Stunde und Konto, geteilt mit App und HA. Endpunkte, die ein
Modell nicht kennt (`err.func.wired.notFound`, 404 usw.), werden
uebersprungen und protokolliert; nur ein fehlender Akkustatus ist ein Fehler.
`err.func.wired.overloaded`/429 -> `rate_limited`, 15 min.

**Kabel steckt?** Zuerst `plugStatus`, sonst aus dem Ladezustand
(`PLUGGED_STATES`). V2L/V2G (negative `chargingStatus`) zaehlt wie bei
MyŠkoda als nicht verbunden. Laesst sich beides nicht sagen, entscheidet die
Zustandsmaschine nichts. Zeitstempel (`lastUpdateTime`) werden naive UTC wie
ueberall in der Ladeerkennung.

**Leistung und AC/DC:** die Zoe der ersten Generation (`X101VE`) meldet Watt,
alle anderen kW; Werte ueber 400 gelten ebenfalls als Watt. Lade-Art DC ab
23 kW, der Vorgang wird nachtraeglich auf DC hochgestuft, sobald ein Abruf
waehrenddessen mehr zeigt. Energie gibt die API nicht je Vorgang - es bleibt
die Schaetzung aus dem SoC.

**Sonstiges wie bei VW:** `external_session_id` mit Praefix `renault`, ohne
FIN; Einschalten wird mit 422 abgelehnt, wenn MyŠkoda, BMW CarData oder das
VW-Datenportal fuer das Fahrzeug aktiv ist; E-Mail, Passwort, FIN,
Login-Token, Geraete-Kennungen, Konto-ID und Rohdaten verschluesselt
(`database.py`-Listen), Passwort nie in der Antwort (`has_password`), nicht
im Backup, kein Sync; `delete_vehicle` und `_purge_owned_data()` loeschen
Config und Protokoll mit. Aendert sich Land, E-Mail oder Passwort, werden
Login-Token und Konto-ID verworfen. Mails am Schalter `notify_myskoda_error`.

## Verbrenner-Vergleich und Homescreen-Widget (nur Apps, ab 2026-09-29)

Beides ohne Beteiligung dieses Servers, wie der Tarifrechner.

**Vergleich mit Verbrenner** (Tools, `CombustionComparison.swift`/`.kt`,
Regeln in beiden Apps gleich halten): Umschalter oben im Tool (Entscheidung des
Nutzers 29.09.2026) zwischen **Zeitraum** (Kosten/CO2 der gefahrenen km),
**Pro 100 km** und **Lebenszyklus**. Grundlage wie `price_per_100km`: km aus dem
Kilometerstand je Fahrzeug mit dem letzten Vorgang VOR dem Zeitraum als Anker,
Kosten inkl. `fee_share`. CO2 im Betrieb nur Tank-to-Wheel (Benzin 2,37 /
Diesel 2,65 kg/l) gegen den Strommix (0,36 kg/kWh, Regler) - faellt also eher
zugunsten des Verbrenners aus, weil beim Strom die Vorkette schon im Faktor
steckt. Im **Lebenszyklus** kommt die Kraftstoff-Vorkette dazu (0,52 / 0,60
kg/l) sowie die Herstellung: Fahrzeug ohne Akku fuer beide gleich 7 t, beim
E-Auto zusaetzlich Akku-kWh x 75 kg/kWh (Regler 40-150, Akkugroesse vorbelegt
aus `battery_capacity_kwh`), Laufleistung 200.000 km (Regler). Ausgewiesen
werden Gesamt-CO2, CO2 je 100 km inkl. Herstellung, Energiekosten ueber die
Laufleistung und der km-Stand, ab dem der Herstellungs-Rucksack eingeholt ist.

**Homescreen-Widget:** zeigt Kosten und kWh des laufenden Monats, mittelgross
zusaetzlich den letzten Ladevorgang. Das Widget rechnet nicht selbst, die App
schreibt einen Stand (iOS: JSON in der App Group
`group.com.dominiqueherbrigpersonalteam.Lademonitor`; Android:
SharedPreferences `widget_snapshot`) nach jedem Speichern/Loeschen eines
Vorgangs, beim Laden des Dashboards und beim Wechsel in den Hintergrund. Monat
ohne die Grundgebuehr-Perioden ohne Vorgang (wie das Dashboard mit
Monatsfilter). iOS braucht dafuer ein eigenes Widget-Target samt App Group
(automatisches Signieren).

**Offen:** beide Apps sind hier nicht kompilierbar; das iOS-Projekt
(`project.pbxproj`) wurde fuer das Widget-Target von Hand erweitert.

## MySkoda-Abgleich (`myskoda_import.py`, ab 2026-10-12, v0.40.0)

Gleicht den CSV-Export der Ladestatistik aus der MySkoda-App mit den
vorhandenen Vorgaengen ab. **Entscheidung des Nutzers (12.10.2026):** ein
Abgleich speziell fuer dieses Format, KEIN allgemeiner CSV-Importer mit
Spaltenzuordnung. Plan: `ideen/plan-myskoda-abgleich.md`, Analyse der echten
Daten: `analysen/soc-abgleich-myskoda-2026-10-11.md`.

Die Datei hat je Ladung Beginn/Ende (UTC mit "Z"), Start-/End-SoC und ganze
kWh, aber keinen Ort, Preis, km-Stand oder AC/DC. Ihr Wert liegt deshalb im
ABGLEICH - der SoC kommt direkt aus dem Fahrzeug und ist genauer als
Spritmonitor-Importe (die falschen Start-SoC 20 aus dem App-Formular) und
HA-Stundenmittel. Erkannt wird die Datei an ihren Spalten, nicht am Namen.

**Zuordnung** (Bewertung je zulaessigem Paar, vergeben gierig vom besten an):
Vorgaenge MIT Endzeit passen zu einer Ladung (Ueberschneidung oder Beginn
hoechstens 3 h entfernt - deckt die mit UTC gespeicherten Vorgaenge vom
12.-16.08. ab), Vorgaenge OHNE Endzeit zu bis zu 4 aufeinanderfolgenden
Ladungen, deren letzte spaetestens am Ladetag beginnt und hoechstens 3 Tage
davor endet. Bei gemessenen kWh muss die Summe passen (max(2,5 kWh, 6 %)),
bei geschaetzten nur der SoC - eine Folge dann an BEIDEN Enden (18.05.: sonst
haette die letzte Ladung allein den richtigen Start-SoC 21 auf 79
"korrigiert"). Der Start-SoC zaehlt in der Bewertung nur schwach, weil gerade
er oft falsch ist.

**Konservativ beim Anlegen:** neu wird eine Ladung nur, wenn im Bereich
-1/+3 Tage GAR KEIN Vorgang liegt. Eine Ladung neben einem Eintrag, der nur
nicht passte (29.06.: 42,8 kWh gegen 19+17), ist mit hoher Wahrscheinlichkeit
derselbe Vorgang mit anderen Zahlen - sie wird Hinweis, kein Duplikat. Neue
Vorgaenge: `source=import`, `needs_review`, `energy_meter="vehicle"` (die
App-kWh liegen 1-3 % unter dem Wallbox-Zaehler, so bleiben sie aus der
Verlustrechnung), `external_session_id=myskoda-app-<Session ID>`. Solche
Vorgaenge nehmen beim naechsten Lauf nicht am Abgleich teil.

**Geaendert wird:** SoC bei mehr als 2 Punkten Abweichung oder wenn leer;
Zeiten bei Importen ohne Uhrzeit bzw. mehr als 30 min Abweichung; Lade-Art
und kWh nur, wenn leer. Vorhandene kWh bleiben (App-Werte ganzzahlig),
`needs_review` wird nicht angefasst, jede Aenderung steht als Zeile in der
Notiz. Die Vorschau zeigt eine Zeile je VORGANG (alle Felder darin), nicht je
Feld - ein halb uebernommener Vorgang (SoC neu, Zeit alt) waere
widerspruechlich. Vorschau und Uebernahme rechnen denselben Plan aus
derselben Datei, `accept` ist die Liste der angehakten Schluessel; der Server
merkt sich zwischen beiden nichts.

**Bewusste Nebenwirkung:** eine korrigierte `start_time` verschiebt den
Dublettenschluessel des Spritmonitor-Imports (Datum + km). Ein erneuter
Import derselben Spritmonitor-Datei koennte den Vorgang dann doppelt anlegen,
wenn sich das Datum aendert (Sammeleintraege) - der Spritmonitor-Import ist
ein einmaliger Umstieg, das ist hingenommen.

Gegen die echten Daten des Nutzers geprueft (67 Ladungen, 55 Vorgaenge): 46
Vorgaenge mit Aenderungen, 7 stimmen schon, keine neuen, 5 Hinweise - die
Sammeleintraege 31.03., 02.04., 26.04., 18.05., 19.07. und 04.08. werden
erkannt. Nur im Web, die Apps haben auch den Spritmonitor-Import nicht.

### Fahrtenstatistik (`myskoda_trips.py`, ab 2026-10-27, v0.48.0)

Wunsch des Nutzers (27.10.2026) fuer die Aufteilung nach Tempo und Temperatur
(Abschnitt "Mehrverbrauch nach Tempo und Temperatur"): der Fahrten-Export der
App hat je Fahrt Beginn/Ende (LOKALE Zeit, anders als die Ladestatistik),
Strecke, km-Stand Anfang/Ende und Fahrzeit in Minuten. Derselbe Upload und
dieselben Endpunkte wie der Abgleich; `is_trip_export()` entscheidet an den
Spalten, die Antwort traegt `kind: "trips"` und je Zeile `trips` (Fahrten, km,
Minuten).

- `avg_speed_kmh` von Vorgang N = Summe km / Summe Fahrzeit aller Fahrten
  zwischen den km-Staenden von N-1 und N - zugeordnet ueber den km-Stand, nicht
  die Zeit (Spritmonitor-Importe ohne Uhrzeit). Eine Fahrt ueber einen
  Ladestopp zaehlt anteilig nach km auf beiden Seiten; 0-km-Fahrten mit ihrer
  Zeit. Nur bei mindestens 80 % Abdeckung der Strecke und innerhalb der Datei,
  sonst Hinweis `trip_gap`. Fehlender Start-km-Stand = Ende minus Strecke.
- `odometer_km` eines Vorgangs MIT Uhrzeit = Ende der letzten Fahrt vor dem
  Ladebeginn (10 min Toleranz), nur wenn keine Fahrt ueber den Ladebeginn
  laeuft und danach noch eine Fahrt in der Datei steht. Wird vor der
  Geschwindigkeit gerechnet und dort schon benutzt.
- Nur leere Felder; Notizzeile "MySkoda-Fahrten: ...". Gegen die echte Datei
  des Nutzers (228 Fahrten ab 22.04.) mit nachgebauten Ladungen geprueft:
  34 von 39 Vorgaengen bekommen einen Wert, 4 Hinweise wegen fehlender Fahrten.

## Ladevorgang bearbeiten: alle Felder (`templates/sessions.html`, ab 2026-10-19, v0.44.0)

Wunsch des Nutzers (19.10.2026): beim Bearbeiten soll alles sinnvoll
Anpassbare im Formular stehen, alles Weitere hinter einem Schalter. Standard
sind seitdem zusaetzlich Endzeit, Notiz und Netzbezug. Der Schalter "Alle
Felder anzeigen" (`.show-adv`, im `localStorage` gemerkt) blendet
Koordinaten, `energy_is_estimated`, `outside_temp_source` und - nur beim
Bearbeiten (`.edit-only`) - Quelle, `external_session_id`, "weiter zur
Pruefung markieren", das Fahrzeug sowie ID/Zeitstempel ein. Die
erweiterten Felder gehen nur mit, wenn sie vom Stand beim Oeffnen abweichen:
sonst wuerde jedes Speichern die Ableitungen in `update_session()`
aushebeln (Temperatur-Herkunft MANUAL, "geschaetzt" faellt bei geaenderten
kWh). `needs_review` bleibt "Speichern = geprueft", ausser der Haken ist
gesetzt. Nicht editierbar bleiben nur `id`, `user_id`, `created_at`,
`updated_at`. `SessionUpdate` nimmt dafuer `vehicle_id` (Eigentum geprueft),
`source` und `external_session_id` an; `null` bei den beiden Pflichtfeldern
heisst "nicht aendern". Tests: `tests/test_session_edit_all_fields.py`.

## Laufender Ladevorgang (`active_sessions.py`, `GET/POST/DELETE /api/sessions/active`, ab 2026-10-23, v0.45.0)

Wunsch des Nutzers (23.10.2026): ein gerade laufender Vorgang soll sichtbar
sein - als markierter Eintrag ueber der Ladevorgangsliste und ganz oben im
Dashboard, in Web, iOS und Android, inkl. Startmeldung aus Home Assistant.

**Kein ChargingSession-Datensatz.** Der Vorgang entsteht weiterhin erst beim
Ausstecken; die Anzeige ist ein Zwischenstand ohne ID, nicht bearbeitbar,
nicht im Sync, nicht im Backup. Rueckdatierung und Start-SoC aus der Energie
greifen erst beim Anlegen - die Anzeige zeigt die Rohwerte und sagt das.

**Woher die Werte kommen:**
- Poller (MyŠkoda, VW-Datenportal, Renault): der offene Zustand in den
  `open_*`-Spalten, nur bei eingeschalteter Quelle. Aktueller SoC = `last_soc`
  (letzter Bericht), Stand = `last_captured_at` - beim VW-Datenportal oft
  Stunden alt, deshalb steht er immer dabei. kWh: `open_energy_kwh`, sonst
  geschaetzt aus SoC-Zuwachs x Akkukapazitaet.
- Home Assistant: `POST /api/sessions/active` beim `begin_charging_session`
  (Lademonitor-HA 0.9.0), optional Zwischenstaende mit `soc_current` ueber
  `lademonitor.update_charging_session`. Eine Zeile je Fahrzeug
  (`models.ActiveChargeReport`, entsteht per `create_all()`); fehlende Felder
  im Zwischenstand bleiben stehen, eine andere `start_time` beginnt neu. Der
  Push auf `/auto` raeumt sie weg (auch bei Dublette), `DELETE` verwirft sie
  ohne Push. Meldungen aelter als `HA_REPORT_MAX_AGE` (3 Tage seit der
  letzten Meldung) werden nicht mehr angezeigt - sonst stuende ein Vorgang,
  dessen Ende nie ankam, fuer immer da.
- BMW CarData: nur fertige Vorgaenge, taucht nie auf.

**Preisschaetzung (seit 0.55.0, Wunsch des Nutzers 14.11.2026):** die
Antwort traegt `price_per_kwh`/`price_total`/`price_source` plus
`provider_name`/`location_name`. Passt die Position beim Einstecken
(Poller: `open_latitude/longitude`; HA: neue optionale `latitude`/`longitude`
der Startmeldung ab Lademonitor-HA 0.10.0, gespeichert verschluesselt in
`ActiveChargeReport`) zu einem Ladeort mit Standardanbieter, gilt dessen
letzter Preis der Lade-Art (`provider`, wie `apply_provider_price()`). Sonst
`average`: Summe Gesamtpreis / Summe kWh der Vorgaenge DIESES Fahrzeugs der
letzten 365 Tage, bevorzugt derselben Lade-Art, dann alle Lade-Arten, dann
alle Fahrzeuge. Bewusst OHNE Grundgebuehren - die Liste zeigt den
Gebuehrenanteil auch beim fertigen Vorgang getrennt vom Saeulenpreis. Die
Apps sperren die Preiszeile auf aelteren Servern (`ServerCapabilities`).
Die roten Striche auf dem Ladebalken der Apps sind die lokale Einstellung
"Ladebalken" (Mindest-/Zielladestand), seit iOS 1.22.0/Android 1.13 auch auf
der "Laedt gerade"-Karte.

Je Fahrzeug hoechstens ein Eintrag, aus der genauesten Quelle
(`session_merge.TIME_SOC_RANK`, seit 0.55.1 - vorher Poller vor HA). Ein
offener Vorgang, zu dem `session_merge.find_match()` schon einen FERTIGEN
Ladevorgang findet, wird nicht angezeigt (Fall 14.11.2026: HA hatte beendet,
das VW-Datenportal sah noch das Kabel); der Poller-Zustand bleibt dabei
unberuehrt. Web: Partial
`templates/_active_charging.html` (Dashboard und Ladevorgaenge), laedt jede
Minute nach. Apps: nur im Server-Modus, ein aelterer Server (404) zeigt
einfach nichts. Tests: `tests/test_active_sessions.py`.

## Mehrere Datenquellen je Fahrzeug (`session_merge.py`, ab 2026-10-26, v0.46.0)

Wunsch des Nutzers (26.10.2026): mehrere Quellen fuer dasselbe Fahrzeug
gleichzeitig, die genauere gewinnt. Analyse vorab (Claude Doc "Mehrere
Datenquellen je Fahrzeug zusammenfuehren"): HA und MyŠkoda-Poller lesen
dieselbe Cloud, der Gewinn liegt vor allem bei Zeiten/SoC und darin, dass eine
zweite Quelle Ausfaelle der ersten abfaengt - kWh bringt das VW-Datenportal
nicht (siehe unten).

**Wer zuerst kommt, legt an, jede weitere Quelle ergaenzt.** Vor dem Anlegen
rufen `charge_detection.create_session` (MyŠkoda, VW, Renault),
`bmw_cardata_poller.import_history_item` und `routers/sessions.py::
push_auto_session` `session_merge.merge_or_none` auf. Zuordnung: gleiches
Fahrzeug, Zeitraeume ueberschneiden sich (30 min Spiel); fehlt ein Ende, Beginn
innerhalb 3 h. Echte getrennte Ladungen ueberschneiden sich nie. Die
`external_session_id` des ergaenzten Vorgangs bleibt die der ersten Quelle; ein
wiederholter Push oder das erneute Lesen der BMW-Historie findet ihn wieder ueber
die Zeit und aendert dann nichts mehr (keine Notizzeile).

**Regeln** (Docstring in `session_merge.py`): leere Felder immer fuellen;
ueberschreiben nur an `needs_review` + `AUTOMATIC` (Bestaetigtes und von Hand
Angelegtes fasst keine Quelle an). Zeiten/SoC/km nach `TIME_SOC_RANK`
(MySkoda-CSV 0, HA/BMW 1, MyŠkoda/Renault 2, VW-Datenportal 3; die Quelle wird
aus dem Praefix der `external_session_id` abgeleitet, sonst AUTOMATIC = HA).
Gemessene kWh schlagen geschaetzte; aendert sich der SoC einer Schaetzung, wird
neu geschaetzt; DC schlaegt AC; Fahrzeugtemperatur schlaegt Wetterdienst;
gemessene HA-Kosten schlagen den Anbieterpreis. Jede Aenderung als Zeile
"Ergaenzt durch <Quelle>: ..." in der Notiz. HA-Zeitstempel (mit Offset) werden
fuer den Vergleich per `naive_local()` in naive Ortszeit umgerechnet.

**Beginn und Start-SoC (seit v0.58.0):** ein frueherer Beginn mit
niedrigerem Start-SoC gewinnt unabhaengig von der Rangfolge, ein spaeterer mit
hoeherem verliert auch gegen eine schlechtere Quelle - jede pollende Quelle,
HA eingeschlossen, sieht das Einstecken zu spaet. Vorher ueberschrieb ein
spaeter bemerkter HA-Start den zurueckdatierten MyŠkoda-Start.

**Zwei Ladungen kurz nacheinander (seit v0.60.1):** dieselbe Quelle mit
anderer `external_session_id` wird nur bei echter Ueberschneidung ohne Spiel
zusammengefuehrt, und eine Folgeladung (Beginn nach dem Ende, Start-SoC >=
End-SoC davor, SoC steigt) ist auch zwischen Quellen ein eigener Vorgang.
Anlass: Enyaq 12.12.2026, kurz abgesteckt, der zweite HA-Push (Beginn eine
Minute nach dem Ende des ersten) ging still im ersten auf. Ein Push, der
zusammengefuehrt wird, traegt jetzt `X-Lademonitor-Merged-Into` in der
Antwort. Die Datenqualitaet nutzt dieselbe Regel (`same_charge`).

Die Sperre "nur eine Quelle" (`_other_active_source` in den VW-/Renault-Routern,
`auto_enable.other_source_active`) ist entfallen.

**VW-Datenportal-kWh gelten als geschaetzt** (`DetectionSource.energy_measured
=False`): der Zaehler stieg beim Enyaq am 18.10.2026 ueber die ganze Ladung mit
genau 0,80 kWh je Prozentpunkt, ist also aus dem SoC gerechnet (und blieb am
Ende bei 49 kWh stehen, obwohl der SoC noch von 71 auf 80 % stieg). Neue Vorgaenge
bekommen die Server-Schaetzung, den Zaehler nur ohne SoC. Fuer Nacherkennung
und Start-SoC aus der Energie zaehlt er weiter. Bestandsvorgaenge (`vwda-%`)
stellt `database._mark_vw_portal_energy_estimated` EINMAL um - ueber die neue
Tabelle `applied_data_migrations` (`_run_once`), damit eine spaetere
Handkorrektur beim naechsten Start nicht wieder kippt.

**Offen:** Herkunft je Feld wird nicht gespeichert (Stufe 2 der Analyse) - die
Rangfolge kennt nur die Quelle, die den Vorgang angelegt hat; ein zweites Feld
fuer Fahrzeug-kWh neben den Lade-kWh (Stufe 3) ebenfalls nicht. Kontingent:
laufen HA-MyŠkoda-Integration und Poller mit demselben API-Key, teilen sie sich
20 Anfragen/h.

## Mehrverbrauch nach Tempo und Temperatur (`drive_breakdown.py`, ab 2026-10-26, v0.47.0)

Wunsch des Nutzers (25./26.10.2026): eine Autobahnfahrt mit 20,5 statt 16-18
kWh/100 km soll sich aufteilen lassen, ohne alles der Temperatur zuzuschreiben
und ohne grobe Kategorien wie Stadt/Land/Autobahn (Spritmonitor).

**Die Angabe:** `ChargingSession.avg_speed_kmh`, die Ø-Geschwindigkeit "seit
Laden" aus dem Bordcomputer - deckt genau die Strecke N-1 bis N ab, aus der
`consumption.py` rechnet. **Keine automatische Quelle liefert sie** (geprueft
26.10.2026: MyŠkoda Public API hat nur den Fahrzeug-Endpunkt, die laufenden
Datensaetze des VW-Datenportals - 44 echte Enyaq-Payloads - haben weder Tempo
noch Fahrzeit; nur das von Hand angeforderte historische Datenpaket enthaelt
Geschwindigkeitskanaele, das waere ein spaeterer Import). Bereich 5-250 km/h.

**Modell** (Docstring in `drive_breakdown.py`): `y = a + c*v^2 + (q + h*kalt +
k*warm) * 100/v` - Luftwiderstand je km waechst mit v^2, Grundlast und
Heizen/Kuehlen sind LEISTUNGEN und kosten je km umso mehr, je langsamer.
Komfortband fest 18-24 Grad. Ridge-Regression zu Vorgabewerten hin
(`PRIOR_*`, Gewicht `PRIOR_DRIVES` = 5 Fahrten; Staerke = Fahrten x mittlere
km x Merkmalsskala^2), Koeffizienten nie negativ (auf 0 festsetzen und neu
anpassen), km-gewichtet, ab `MIN_DRIVES` (5) Fahrten mit Tempo UND Temperatur
(Paarung wie `temperature.drive_temperature()`). Aufteilung gegen das eigene
Normal (km-gewichteter Median-Tempo, Komfortband): Basis + Tempo + Temperatur
+ Rest = gemessen, exakt.

**Ausgabe:** `SessionOut.consumption_breakdown` (in `attach_consumption()`,
Modell je Fahrzeug aus der ganzen Historie) und `GET /api/stats/drive-breakdown`
(ein Fahrzeug; ohne `vehicle_id` bei mehreren Fahrzeugen `needs_vehicle`).
Web: Feld im Formular, Zeile unter dem Verbrauch in der Liste, Abschnitt im
Dashboard. Fahrweise bewusst ohne Schalter - sie bleibt im Rest. Tests:
`tests/test_drive_breakdown.py`. **Offen:** Vorgabewerte nur an synthetischen
Daten geprueft; der Kaelteverlust des Akkus (je km) landet im Heizterm (je h).

## Datenqualitaet (`data_quality.py`, `routers/data_quality.py`, `templates/settings_quality.html`, ab 2026-12-02, v0.59.0)

Idee aus skoda-mate (AGPL-3.0, nur die Idee, kein Code), Wunsch des Nutzers
02.12.2026 nach einem Vergleich: Verlaufsfunktionen (Ladekurve, Standverlust)
und ein Fahrtenbuch wollte er ausdruecklich NICHT (Home Assistant hat den
Verlauf, ein Fahrtenbuch aus Abrufen waere zu ungenau), ebenso keine Start-
oder Minutengebuehr (Blockiergebuehr traegt er im Gesamtpreis nach).

Unterseite `/data-quality` (Kachel in den Einstellungen), nur Server und Web.
`GET /api/data-quality` liest nur vorhandene Daten, keine Quelle wird
abgefragt. Fuenf Pruefungen mit stabilem Schluessel je Fund (Regeln im
Docstring): Verbrauch fehlt (kein km-Stand, km-Stand KLEINER als davor -
gleich ist erlaubt, keine kWh; nicht bei nur einem Vorgang), unplausibel
(SoC gesunken, Verbrauch < 8 / > 40 kWh/100 km, > 1,50 EUR/kWh), Dubletten
(gleiche Regel wie `session_merge._matches`), haengende offene Vorgaenge
(Poller-`open_*` aelter als 48 h oder bei abgeschalteter Quelle, HA-Startmeldung
aelter als 48 h), Stammdaten (keine Akkukapazitaet, Vorgang ohne Anbieter).

Die API liefert `reason` plus Werte statt fertiger Saetze, weil API-Anfragen
keine Sprache setzen; die Seite baut die Texte aus `quality.*` (ueber den neuen
Jinja-Global `translations_for`). "Als geprueft markieren" speichert die
Schluessel der aktuellen Funde (`DataQualityReview`), gezaehlt werden danach
nur neue; ein Schluessel enthaelt die beanstandeten Werte, eine Aenderung
daran laesst den Fund wieder auftauchen.

**Zusammenfuehren** nimmt `session_merge.merge_into` (leere Felder immer,
vorhandene nur an automatisch-zu-pruefenden), haengt die Notiz an, legt einen
Grabstein fuer den geloeschten Vorgang an und speichert beide Zustaende als
verschluesseltes JSON (`DataQualityMerge`). **Rueckgaengig** stellt den
behaltenen wieder her und legt den geloeschten mit NEUER ID an - die alte
steht bei den Apps als Grabstein. Vorschlag, wer bleibt: bestaetigt vor "zu
pruefen", von Hand/Import vor automatisch, dann der vollstaendigere.
**Verwerfen** ruft `charge_detection.reset_open_session()` (Protokollzeile
`session_discarded`) bzw. `active_sessions.clear_report()`; steckt das Kabel
noch, beginnt die Quelle beim naechsten Abruf neu. Beide Tabellen per
`create_all()`, `_purge_owned_data()` loescht sie mit. Tests:
`tests/test_data_quality.py`. **Apps** (iOS 1.25.0, Android 1.17, Wunsch des
Nutzers 09.12.2026): Tool "Datenqualitaet" ganz oben in Tools, nur im
Server-Modus, gesperrt unter 0.59.0 (`dataQuality`/`DATA_QUALITY`); sie
rechnen nichts nach, sondern zeigen diese Antwort und rufen dieselben
Reparatur-Endpunkte auf - die Saetze zu `reason` liegen dort ein zweites Mal
(neue Gruende also in beiden Apps nachziehen). **Offen:** nicht im Browser
angesehen.

## Ladekurve (`charge_curve.py`, `static/curve.js`, ab 2026-12-08, v0.60.0)

Idee aus skoda-mate (nur die Idee), Wunsch des Nutzers 08.12.2026, "besonders
bei DC, aber auch AC". Leistung und Akkustand ueber die Zeit, eine Zeile
`ChargingCurve` je Vorgang (`points` JSON `[[UTC-Epoch, kW, SoC], ...]`,
hoechstens 720 Punkte, dichtere auf gleich lange Fenster gemittelt). FK mit
`ON DELETE CASCADE`, nicht verschluesselt, nicht im Sync, nicht im Backup.

**Wege:** Home Assistant schickt die Kurve EINMAL mit dem Push am Ladeende
(`AutoSessionPush.curve`, Lademonitor-HA 0.13.0 liest sie aus dem Recorder,
waehrend des Ladens geht nichts zusaetzlich ueber die Leitung). Die Poller
(MyŠkoda, VW-Datenportal, Renault) sammeln je Abruf einen Punkt in
`open_curve` (ChargeDetectionStateMixin) und schreiben ihn in
`charge_detection.create_session()`. BMW CarData hat nur Ladebloecke, keine
Kurve. So dicht wie die Quelle: HA mit Wallbox-Sensor sekundengenau (AC), die
Fahrzeug-Cloud eher alle paar Minuten - eine DC-Ladung hat dann wenige Punkte.
`curve` ist bewusst `list[Any]`: `normalize()` verwirft Unbrauchbares still,
eine kaputte Kurve darf den Push nie mit 422 verwerfen. Ein wiederholter Push
reicht eine fehlende Kurve nach. Zwei Quellen fuer denselben Vorgang
(`session_merge`): die Kurve mit mehr Punkten gewinnt.

**Kurve nach Akkustand** (`GET /api/stats/charging-curve`, Dashboard): mittlere
Leistung je 5 % SoC ueber alle Kurven, AC/DC getrennt, nur Punkte ab 0,5 kW; je
Ladung zaehlt jede Stufe EINMAL (Mittel ihrer Punkte), sonst bestimmte eine
dicht gemessene Heimladung das Bild; Stufe erst ab 2 Ladungen. Ohne
Zeitraumfilter, nur Fahrzeug. Gezeichnet als Punktwolke (`points`: je Ladung und
ganzem Prozent ein Punkt, hoechstens `MAX_PROFILE_POINTS`) mit den Stufenmitteln
als Trendlinie - Wunsch des Nutzers 08.12.2026 statt Balken. Die Kurve je
Vorgang hat einen Umschalter Zeit / Akkustand (Leistung je ganzem Prozent,
`localStorage`). **Apps** (iOS 1.24.0, Android 1.16): dieselben zwei
Ansichten in der Detailansicht und die Punktwolke im Dashboard, nur im
Server-Modus, gesperrt unter 0.60.0 (`chargingCurve`/`CHARGING_CURVE`);
die Leistung je Prozent der Einzelkurve rechnen sie wie `curve.js` nach.

**MyŠkoda-Kontingent (im selben Schritt):** die API meldet seit Dezember 2026
`RateLimit-Limit: 50` (Doku: 20). Intervalle sind seitdem Kommazahlen ab 1
Minute (Spalten `DOUBLE PRECISION`), der Scheduler laeuft alle 15 s. Knopf
"Maximale Abrufe" traegt `myskoda_poller.max_rate_interval()` ein: Limit (ohne
Angabe 50) minus `RATE_LIMIT_RESERVE`, geteilt durch die eingeschalteten
Fahrzeuge desselben Nutzers mit demselben Key, auf die Viertelminute
aufgerundet (50 -> 1,25 min). Andere Programme mit demselben Key kennt der
Server nicht - darauf weist der Hinweis am Knopf hin.

## Backup-Export/-Import (`routers/backup.py`)

Reiner Backup/Restore-Mechanismus (z.B. Server-Neuaufsetzung), bewusst KEIN
flexibles Datenaustauschformat - unterscheidet sich vom Spritmonitor-Importer
(`importer.py`, eigenes CSV-Format mit Spaltenerkennung).

- `GET /api/backup/export`: liefert eine ZIP mit `README.txt` +
  `vehicles.csv`/`providers.csv`/`locations.csv`/`sessions.csv` (feste
  Dateinamen). Foreign Keys bleiben als Original-UUIDs erhalten (robust fuer
  den Reimport); zusaetzlich gibt es rein lesbare Spalten wie `vehicle_name`,
  `provider_name`, `location_name`, `default_provider_name` (werden beim
  Import ignoriert, koennen veraltet sein).
- `POST /api/backup/import`: erwartet exakt die vom Export erzeugte
  ZIP-Struktur (alle vier CSVs muessen vorhanden sein). Import-Reihenfolge
  wegen FKs: Vehicles → Providers → Locations → Sessions.

  **Fix 2026-08-31:** Die ID-Pruefung war GLOBAL statt pro Nutzer
  (`if row["id"] in existing_vehicle_owners`). Folge: ein Export aus Konto A,
  importiert in Konto B DERSELBEN Instanz, uebersprang restlos alles ("0
  importiert, 46 uebersprungen") - die UUIDs existierten ja bereits, nur eben
  bei A. Der Restore auf einen frischen Server hatte den Fehler nicht, weil
  dort noch gar keine IDs vergeben sind. Jetzt entscheidet `_target_id()` nach
  Besitzer: ID unbekannt → Original-ID behalten (Restore-Fall, IDs bleiben
  stabil); ID gehoert dem importierenden Nutzer → echte Dublette,
  ueberspringen; ID gehoert einem ANDEREN Nutzer → neue UUID vergeben, weil
  die Primaerschluessel global sind, die Daten aber pro Nutzer getrennt.
  Die Fremdschluessel in locations.csv/sessions.csv laufen dafuer ueber
  `vehicle_id_map`/`provider_id_map`/`location_id_map`.
- Dublettenerkennung zusaetzlich ueber **Fachdaten**, nicht nur ueber die ID -
  sonst waere der Import nach obigem Fix nicht mehr idempotent (bei jedem
  erneuten Lauf haetten Ladeorte/Ladevorgaenge wieder neue IDs bekommen und
  waeren dupliziert worden; genau das hat der Test aufgedeckt). Schluessel:
  Fahrzeug = `external_id`, Anbieter = `name` (beide ohnehin pro Nutzer
  eindeutig, siehe `models.py __table_args__`), Ladeort = Name +
  gerundete Koordinaten, Ladevorgang = Fahrzeug + `start_time` (dasselbe Auto
  kann nicht zweimal zur selben Sekunde zu laden beginnen). Nebeneffekt: eine
  ZIP von einem ANDEREN Server (gleiche Fachdaten, voellig andere UUIDs) wird
  jetzt korrekt zusammengefuehrt statt dupliziert - und der Insert laeuft
  nicht mehr in einen IntegrityError (HTTP 500) wegen
  `uq_vehicles_user_external_id`.
- Web-UI: neue Sektion "Daten-Backup" unten in `settings.html`.
- Kein flexibles Multi-File-Upload mit Datei-Erkennung (bewusste
  Design-Entscheidung) - falls spaeter einzelne Tabellen unabhaengig
  im-/exportiert werden sollen, braeuchte es echte Spaltenerkennung wie beim
  Spritmonitor-Importer.

## Automatisches WebDAV-Backup (`webdav_backup.py`, `routers/webdav_backup.py`)

Laedt in konfigurierbarer Haeufigkeit dieselbe ZIP wie der manuelle Export
(dafuer wurde `export_backup()` in `routers/backup.py` in eine wiederverwendbare
`build_backup_zip(db, user)`-Funktion aufgeteilt) automatisch per WebDAV-PUT
auf ein Nutzer-Ziel hoch (z.B. Nextcloud).

- **Ein `WebdavBackupConfig` pro Nutzer** (nicht global) - konsistent mit der
  Pro-Nutzer-Datentrennung im Rest der App: jeder sichert nur seine eigenen
  Daten auf sein eigenes Ziel. `password` liegt optional verschluesselt in
  der DB (seit 2026-09-09, `FIELD_ENCRYPTION_KEY`, siehe Abschnitt
  "Verschluesselung personenbezogener Daten"), sonst Klartext - kein
  Secrets-Vault vorhanden, Postgres ist ohnehin nur via localhost im
  Container erreichbar. GET/PUT `/api/backup/webdav`
  geben das Passwort nie zurueck (nur `has_password: bool`) - ein leeres
  Passwort-Feld beim Speichern laesst ein bereits gesetztes Passwort
  unveraendert.
- **Kein neuer Scheduler-Dienst/Cron** - ein einzelner `asyncio`-Task
  (`main.py::_webdav_scheduler_loop`, per `lifespan`-Kontextmanager statt des
  deprecateten `@app.on_event`) prueft alle 15 Minuten per
  `asyncio.to_thread(run_due_backups)`, ob fuer irgendeinen Nutzer die
  konfigurierte Haeufigkeit (taeglich/woechentlich/monatlich, feste Tage-Werte
  1/7/30 statt echter Kalendermonate) abgelaufen ist. `to_thread` bewusst,
  weil die eigentliche Backup-Logik komplett synchron ist (sync SQLAlchemy
  `Session`, sync `httpx.Client`, wie der Rest der App) - ein Backup-Lauf soll
  den Event-Loop fuer alle anderen Requests waehrenddessen nicht blockieren.
- **Kein PROPFIND-Verzeichnislisting fuers Aufraeumen alter Backups** (WebDAV-
  Server antworten darauf mit teils sehr unterschiedlichem XML) - stattdessen
  fuehrt die neue Tabelle `WebdavBackupFile` selbst Buch ueber jede
  hochgeladene Datei; die Retention-Logik loescht daraus einfach alles
  aelter als `retention_days`, sowohl per WebDAV-DELETE als auch die DB-Zeile
  (bei fehlgeschlagenem DELETE bleibt die DB-Zeile bewusst stehen, damit der
  naechste Lauf es erneut versucht statt die Datei "zu vergessen").
- **Dateiname mit Mikrosekunden-Praezision**
  (`lademonitor-backup-%Y-%m-%dT%H-%M-%S-%f.zip`) statt nur Sekunden - bei
  einer Namenskollision (z.B. zweimal schnell hintereinander auf "Jetzt
  sichern" geklickt) wuerde die Retention-Logik sonst faelschlich die gerade
  erst hochgeladene Datei fuer eine gleichnamige aeltere DB-Zeile loeschen.
- Vor jedem Upload ein bestmoeglicher `MKCOL` auf den Zielordner (nicht
  rekursiv, Elternordner muessen existieren) - schlaegt bei den meisten
  Servern mit 405 fehl, wenn der Ordner schon da ist, das wird ignoriert.
- `POST /api/backup/webdav/run` dient als manueller "Jetzt sichern"-Button
  UND gleichzeitig als Verbindungstest (kein separater Test-Endpunkt) -
  einfacher, weil beides praktisch derselbe Codepfad ist.
- Web-UI: neue Sektion "Automatisches WebDAV-Backup" unten in
  `settings.html`, direkt unter "Daten-Backup".

## In-App-Versionierung (`backend/app/changelog.py`)

Nach dem Vorbild von [media-vault](https://github.com/halvar20000/media-vault)
(dortige `frontend/src/changelog.ts` + `ChangelogModal.tsx`), an die
server-rendered Jinja2-Architektur hier angepasst (keine separate
Frontend-API/Fetch noetig): `CHANGELOG` ist eine simple, absteigend sortierte
Python-Liste (`version`, `date`, `title`, `changes`), `VERSION` ist immer
`CHANGELOG[0]["version"]`. `main.py::_page()` reicht beides in jeden
Template-Kontext durch, `base.html` zeigt den Versions-Badge im Header (Klick
oeffnet ein Modal mit der vollen Historie, aktuelle Version bekommt ein
"Deine Version"-Badge, `<Config>`-freies reines Server-Rendering + minimales
Vanilla-JS zum Oeffnen/Schliessen). `/health` liefert `version` zusaetzlich
als JSON mit.

**Release-Workflow:** Bei einem Release einen neuen Eintrag oben in
`CHANGELOG` ergaenzen (+ denselben Text ins root `CHANGELOG.md`), COMMITTEN,
dann erst `git tag vX.Y.Z && git push origin vX.Y.Z` - das triggert den
GHCR-Publish-Workflow (siehe unten), der bei genau diesem Tag-Muster
`latest`/`X.Y.Z`/`X.Y` aktualisiert. Die Versionsnummer hier und der
Git-Tag sollten synchron bleiben (bewusst keine automatische Ableitung
z.B. aus `git describe` - der Wert im Modal soll auch bei einem
Dev-/Beta-Checkout ohne Git-Metadaten stabil und lesbar sein).

**Update 2026-08-24:** Der manuelle Sync ist genau beim allerersten Tag
(`v0.8.1`) schon einmal auseinandergelaufen (Tag gepusht, `changelog.py`
zeigte noch die vorherige Zwischenversion `1.0.0`) - dadurch zeigt das bereits
gebaute `v0.8.1`-Image dauerhaft faelschlich "v1.0.0" im Header (bewusst NICHT
per Tag-Neuvergabe korrigiert, siehe unten) - deshalb gibt es jetzt einen
harten Schutz statt nur der Konvention oben: der Schritt "Verify tag matches
in-app VERSION" in `.github/workflows/docker-publish.yml` laeuft bei jedem
`v*.*.*`-Tag-Push, vergleicht den Tag-Namen (ohne `v`-Prefix) mit
`backend.app.changelog.VERSION` per `python3 -c "from backend.app.changelog
import VERSION; ..."` und bricht den Build mit Fehler ab, wenn beides nicht
uebereinstimmt (Tag existiert dann zwar in Git, aber es wird kein Image
gebaut/gepusht - im Zweifel den Tag loeschen und mit passendem Changelog neu
setzen). Bewusst ein reiner String-Vergleich ohne SemVer-Parsing, da beide
Werte ohnehin von Hand gepflegt werden. Die eigentliche Korrektur kam als
neuer Tag `v0.8.2` (bewusst kein Force-Retag von `v0.8.1` - Nutzer hat sich
fuer den konventionelleren Weg entschieden, `v0.8.1` bleibt im GHCR mit dem
Anzeige-Bug stehen, aber nicht mehr `latest`).

## Deployment-Varianten

Es gibt jetzt ZWEI parallele Deployment-Wege - beide bleiben bestehen, keiner
ersetzt den anderen:

1. **docker-compose.yml (Stack, 2 Container)** - bisheriger Weg fuer lokale
   Entwicklung/Tests: `backend/Dockerfile` (nur FastAPI) + separater
   `postgres:16-alpine`-Container. Nach Datei-Aenderungen im Backend:
   kompletten Ordner ersetzen, nicht nur einzelne Dateien (fuehrte in der
   Vergangenheit zu Versions-Mismatches zwischen Templates und Router-Code).
   Bei hartnaeckigen Cache-Problemen: `docker compose build --no-cache backend`.
   Hat bewusst kein `version:`-Feld mehr (obsolet in neueren
   Compose-Versionen, erzeugt sonst eine Warnung).
2. **Dockerfile (Root, Einzelcontainer)** - fuer Unraid gedacht, EIN
   Container statt Stack: Basis-Image `postgres:16` (nicht `python:3.12-slim`
   wie beim Compose-Weg!), Python wird per `apt-get` nachgeruestet, App laeuft
   in einem venv unter `/venv`. `entrypoint.sh` startet Postgres (delegiert an
   das offizielle `docker-entrypoint.sh`, laeuft im Hintergrund) und danach
   uvicorn im Vordergrund; `wait -n` sorgt dafuer, dass der GANZE Container
   stoppt, sobald einer der beiden Prozesse stirbt - Unraids Restart-Policy
   startet dann beides sauber neu, statt dass die App weiterlaeuft ohne
   funktionierende DB. Bewusst KEIN s6-overlay/Supervisor (Ein-Nutzer-
   Heimnetz-App, das waere unnoetige Komplexitaet). Postgres ist NUR via
   localhost im Container erreichbar, kein zweiter Port noetig - nur EIN
   Port-Mapping (App) + EIN Pfad-Mapping (`/config` = komplettes
   Postgres-Datenverzeichnis unter `/config/postgres`) fuer den Unraid-Nutzer.
   DB-Zugangsdaten sind fest im Dockerfile verdrahtet (nicht von aussen
   erreichbar, daher unkritisch).
   - `templates/lademonitor-server.xml`: Community-Applications-Template
     (v2-Schema, `ca_profile.xml` im Repo-Root fuers Repository-Profil) -
     `<Repository>` zeigt auf `ghcr.io/idomi94/lademonitor-server:latest`.
     Image wird per `.github/workflows/docker-publish.yml` (GitHub Actions)
     automatisch gebaut und nach GHCR gepusht - **Tag-Strategie bewusst
     getrennt**, damit Testen auf dem eigenen Server nicht versehentlich
     den `latest`-Tag fuer alle CA-Nutzer aktualisiert: jeder Push auf
     `main` baut nur `:beta` neu, `:latest` (+ `:X.Y.Z`/`:X.Y`) wird
     ausschliesslich bei einem Git-Tag `vX.Y.Z` aktualisiert (bewusster
     Release-Schritt, z.B. `git tag v0.1.0 && git push origin v0.1.0`).
     Das Template hat dafuer einen `<Branch>`-Tag-Selector (CA-UI:
     Stable/`latest` vs. Beta/`beta`), damit man in Unraid selbst ohne
     manuelles Editieren des Repository-Felds auf Beta wechseln kann.
     Struktur
     folgt dem offiziellen Unraid-CA-Starter-Repo (`ca_profile.xml` +
     `templates/*.xml`), damit die Einreichung ueber ca.unraid.net/submit
     durchlaeuft. **Einmalig nach dem ersten Workflow-Lauf noetig:** GHCR-Paket
     `lademonitor-server` in den GitHub-Package-Settings auf "Public" stellen,
     sonst kann Unraid das Image nicht pullen.
   - **Noch nicht auf echter Hardware getestet** (kein Docker in der
     Umgebung verfuegbar, in der das erstellt wurde) - beim ersten Test auf
     Unraid besonders pruefen: `reverse_geocoder`/`scipy`-Installation
     (`build-essential` ist als Sicherheitsnetz mit drin, falls kein
     vorgebautes Wheel fuer die Ziel-Architektur existiert), und ob `initdb`
     beim allerersten Start sauber durchlaeuft.
