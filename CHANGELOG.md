# Changelog

Alle nennenswerten Änderungen an Lademonitor stehen hier. Dieselbe Historie ist
auch in der App sichtbar – auf den Versions-Badge im Header klicken.

Format angelehnt an [Keep a Changelog](https://keepachangelog.com/), Versionen
folgen [Semantic Versioning](https://semver.org/).

## [0.60.3] — 2026-12-18

### Fixed
- VW-Datenportal: Der Login beginnt jetzt wie der Anmeldeknopf des Portals bei `/services/redirect/authentication` (mit Referer) und nimmt die Authorize-URL aus dessen `redirect.html`-Weiterleitung. VW zieht Marken auf `group.identity.vwgroup.io` um (Dezember 2026: Audi, Škoda, Bentley); dort prüft der Callback das Cookie `login_nonce` aus diesem Start, mit selbst gebauter URL gab es keine Sitzung (Callback leitete nach `/content/euda/de/de/login.html`, „Cookie access_token fehlt“). Antwortet das Servlet nicht brauchbar, bleibt es bei der klassischen URL. Wie HA_VAG-EU-Data-Act 0.7.0 (#98).

### Added
- VW-Datenportal: Anmeldung über die Auth0-Seite des neuen Identity-Dienstes (`/u/login`, E-Mail und Passwort in einem Schritt), Fehlercodes der Seite in der Meldung, und Überspringen der neueren Marketing-Frage (`/v2/login/ui/marketing-consent/skip`, ohne Zustimmung, mehrere hintereinander).

## [0.60.2] — 2026-12-17

### Fixed
- VW-Datenportal: OIDC-`redirect_uri` zeigt jetzt auf die neue Portaladresse (`eu-data-act.vwgroup-datahub.com/login`) statt auf die alte. Mit der alten kam der Code zwar über die 301-Umleitung am neuen Callback an, das Portal eröffnete aber keine Sitzung („Cookie access_token fehlt“, seit 16.11.2026 keine Daten). HA_VAG-EU-Data-Act ≥ 0.6.54, CarConnectivity-connector-vw-eu-data-act und evcc nutzen ebenfalls die neue Adresse.

### Changed
- Fehlt das Cookie nach dem Callback, nennt die Meldung HTTP-Status und Ziel der Weiterleitung (ohne Query).

## [0.60.1] — 2026-12-14

### Fixed
- `session_merge`: zwei Vorgänge derselben Quelle mit verschiedener `external_session_id` werden nur noch bei echter Überschneidung (ohne `OVERLAP_TOLERANCE`) zusammengeführt. Vorher verschwand ein zweiter HA-Push, der eine Minute nach dem Ende des ersten begann, ohne Spur im ersten Vorgang (Enyaq 12.12.2026).
- `session_merge`: Folgeladung (Beginn nach dem Ende des anderen, Start-SoC ≥ dessen End-SoC, SoC steigt) gilt auch zwischen verschiedenen Quellen als eigener Vorgang. Dieselbe Regel nutzt die Dublettenprüfung der Datenqualität (`same_charge`).

### Changed
- `POST /api/sessions/auto`: bei Zusammenführung mit einem vorhandenen Vorgang Header `X-Lademonitor-Merged-Into` (ID) und `X-Lademonitor-Merge-Changes` (Anzahl Änderungen) plus Log-Zeile.

## [0.60.0] — 2026-12-08

### Added
- Ladekurve je Ladevorgang (`charge_curve.py`, Tabelle `charging_curves` per `create_all()`): HA-Push nimmt `curve` (Punkte `{t, power_kw, soc}`, lose geprüft, Unbrauchbares fällt still weg, höchstens 720 Punkte, dichtere werden gemittelt) an; MyŠkoda, VW-Datenportal und Renault sammeln je Abruf einen Punkt in `open_curve` und speichern ihn beim Anlegen. Zwei Quellen für denselben Vorgang: die Kurve mit mehr Punkten gewinnt. `GET /api/sessions/{id}/curve`, `SessionOut.curve_point_count`, Diagramm auf der Ladevorgänge-Seite (`static/curve.js`) mit Umschalter Zeit / Akkustand (Leistung je ganzem Prozent, Auswahl im Browser gemerkt).
- `GET /api/stats/charging-curve`: mittlere Leistung je 5 % Akkustand, AC/DC getrennt, je Ladung und Stufe einmal gezählt, ab zwei Ladungen je Stufe; dazu `points` (je Ladung und ganzem Prozent ein Punkt, höchstens 4000). Dashboard-Abschnitt „Ladekurve nach Akkustand“ als Punktwolke mit Trendlinie.
- MyŠkoda: Knopf „Maximale Abrufe“ (`MySkodaConfigOut.max_rate_interval_minutes`, aus `RateLimit-Limit`, ohne Angabe 50, minus Reserve, geteilt durch Fahrzeuge mit demselben Key).

### Changed
- MyŠkoda-Intervalle als Kommazahl ab 1 Minute (vorher ganze Minuten ab 3); Migration stellt die Spalten auf `DOUBLE PRECISION` um. Scheduler-Takt 15 s statt 60 s.
- Datenqualität: beim Zusammenführen wandert die Ladekurve des gelöschten Vorgangs mit.

## [0.59.0] — 2026-12-02

### Added
- Datenqualitäts-Karte (`data_quality.py`, `routers/data_quality.py`, Seite `/data-quality`, Kachel in den Einstellungen): fünf Prüfungen (Verbrauch fehlt, unplausible Werte, mögliche Dubletten, hängende offene Vorgänge der Quellen, fehlende Stammdaten), „Als geprüft markieren“ je Prüfung (`data_quality_reviews`), Dubletten zusammenführen mit Rückgängig (`data_quality_merges`, neue ID beim Wiederherstellen), offenen Vorgang einer Quelle bzw. HA-Startmeldung verwerfen. Neue Tabellen entstehen per `create_all()`.

## [0.58.0] — 2026-11-28

### Added
- HA-Push: optionale Felder `soc_before`, `soc_before_time`, `detected_time`, `start_time_measured` (Lademonitor-HA 0.11.0). `charge_detection.backdate_pushed_start()` datiert Start-SoC und Startzeit zurück wie beim MyŠkoda-Abruf (Alterswächter 60 min, Physik-Wächter mit der mittleren Leistung nach dem Erkennen). Mit gemessenem Start (Wallbox-Zähler) bleibt die Startzeit, nur der Start-SoC wird nachgerechnet.

### Fixed
- Zusammenführen mehrerer Quellen: ein früherer Beginn mit niedrigerem Start-SoC gewinnt immer gegen einen späteren mit höherem. Vorher überschrieb ein später bemerkter HA-Start einen zurückdatierten Poller-Start.

## [0.57.0] — 2026-11-28

### Added
- MyŠkoda Public API 1.2.0: `charging.status.state = CHARGING_ERROR` zählt als „Kabel steckt“ (offener Vorgang läuft weiter), `chargingErrorReason` wird gelesen (`VehicleSnapshot.charging_error_reason`, in `summary()`) und als Protokollzeile `charging_error` mit Grund geschrieben.

### Fixed
- Unbekannter Wert von `state` ohne `plugConnectionState`: `is_plugged_in` liefert jetzt `None` und `charging_state` `None`, die Zustandsmaschine entscheidet nichts (Protokoll: „Unbekannter Ladezustand …“). Bis 0.56.3 galt jeder unbekannte Wert als ausgesteckt und hätte einen laufenden Vorgang beendet - die API kündigt neue Werte ausdrücklich an.

## [0.56.3] — 2026-11-22

### Added
- Status-Mail bei anhaltenden Abruffehlern (`notifications._run_stalled_sources`, 15-min-Scheduler): steht eine eingeschaltete Quelle (MyŠkoda, BMW CarData, VW-Datenportal, Renault) seit mindestens 24 h auf `error` oder `rate_limited`, geht eine Mail raus (Schalter `notify_myskoda_error`). Je Störung einmal, Merker `stalled_since`/`stalled_notified_at` an den vier Config-Tabellen (Migration), zurückgesetzt bei jedem anderen Status. `auth_error`/`no_request`/`tfa_required` behalten ihre Sofort-Mail.
- Hinweis zur abgelaufenen VW-Datenanfrage nennt die neue Portaladresse.

## [0.56.2] — 2026-11-22

### Fixed
- VW-Datenportal: Umzug von `eu-data-act.drivesomethinggreater.com` nach `eu-data-act.vwgroup-datahub.com`. API-Abrufe gehen an die neue Adresse (die alte leitet per 301 auf einen Pfad um, der 404 liefert - das kam seit 16.11. als „Portal lieferte kein JSON“ an). Der Login erlaubt beide Hosts in der Weiterleitungskette und hält erst am Callback der neuen Adresse an; die OIDC-`redirect_uri` bleibt auf der alten Adresse, bei der die Clients registriert sind. Eine Umleitung bei einem API-Abruf wird als solche gemeldet.

## [0.56.1] — 2026-11-22

### Changed
- Kostenbalken (`static/ui.js::renderCostBars`): Gutschriften (negative Beträge, z. B. THG-Quote) wachsen von einer Nulllinie nach links, Kosten nach rechts, gemeinsamer Maßstab; Betrag grün. Die Zeilen liegen in einem gemeinsamen Grid (`.cost-list`), damit Balkenbreite und Nulllinie in allen Zeilen gleich sind.

## [0.56.0] — 2026-11-21

### Added
- Gutschriften (Rabatte, Gutscheine) für Ladeanbieter: `ProviderFee.amount` darf negativ sein und wird wie eine Grundgebühr nach kWh umgelegt (0 → 422). Neue Felder `single_session` (ganzer Betrag auf die erste Ladung des Anbieters ab `start_date`) und `spread_months` (Zeitraum in Monaten, der Server setzt `end_date`), beide nur bei `once`. Migration: zwei Spalten an `provider_fees`; Backup `fees.csv` um beide Spalten erweitert.
- Web: Art „Gebühr / Abo“ oder „Gutschrift“, bei „Einmalig“ Auswahl „Verteilen auf“ (eine Ladung / Monate / Zeitraum bis Enddatum). Liste und Dashboard benennen Gutschriften als solche.

## [0.55.1] — 2026-11-14

### Fixed
- „Lädt gerade“ (`GET /api/sessions/active`) zeigt je Fahrzeug nur noch die genaueste Quelle (Rangfolge `session_merge.TIME_SOC_RANK`: Home Assistant vor MyŠkoda/Renault vor VW-Datenportal; bisher gewann immer der Poller).
- Ein offener Vorgang, zu dem es schon einen fertigen Ladevorgang gibt (`session_merge.find_match()`), wird nicht mehr angezeigt – z. B. wenn Home Assistant das Ladeende gemeldet hat, das VW-Datenportal aber noch das Kabel sieht.

## [0.55.0] — 2026-11-14

### Added
- „Lädt gerade“ zeigt eine Preisschätzung (Gesamtpreis und €/kWh für die bisher geladenen kWh, mit ~ gekennzeichnet). Passt die Position beim Einstecken zu einem Ladeort mit Anbieter, gilt dessen letzter Preis der Lade-Art; sonst der Durchschnittspreis (Gesamtpreis / kWh der Vorgänge dieses Fahrzeugs der letzten 12 Monate, bevorzugt derselben Lade-Art, ohne Grundgebühren). Neue Felder in `GET /api/sessions/active`: `price_per_kwh`, `price_total`, `price_source` (`provider`/`average`), `provider_name`, `location_name`.
- `POST /api/sessions/active` nimmt optional `latitude`/`longitude` an (Lademonitor-HA 0.10.0), verschlüsselt gespeichert wie alle GPS-Spalten.

## [0.54.0] — 2026-11-13

### Added
- Datei `/.well-known/apple-app-site-association` (ohne Anmeldung): verknüpft die Domain mit der iOS-App, damit Passwortmanager die Zugangsdaten im Anmeldeformular der App vorschlagen (ab iOS 1.21.0, wirkt für lademonitor.cloud). Eigene App-Builds tragen ihre App-ID per `APPLE_APP_IDS` ein.

## [0.53.0] — 2026-11-13

### Changed
- Neues Logo „Säule lädt Auto“ (aus Lademonitor-App PR #53): Kopfleiste, Anmeldeseiten, Favicon, Apple-Touch- und PWA-Icons sowie das `icon.png` für Unraid. Markenfarbe `--brand` und `theme_color` jetzt Türkis `#5EEAD4` statt Grün.
- Eigenes maskierbares PWA-Icon (`icon-maskable-512.png`), das Motiv liegt ganz in der Sicherheitszone.
- `design/logo/icons.py` erzeugt jetzt alle Icons aller fünf Repos (Server, iOS, Android, HA-Integration, HA-Add-on) aus den SVGs in `design/logo/saeule-auto/`.

## [0.51.1] — 2026-11-09

### Fixed
- VW-Datenportal: Zählt ein Fahrzeug die geladene Energie je Ladevorgang (ID.3, Enyaq), wurde bisher der Stand der vorigen Ladung abgezogen, wenn der Rücksprung auf null zwischen zwei Datensätzen lag – z. B. 16 statt 31 kWh. Fällt der Zähler einmal, merkt sich der Server jetzt, dass er je Vorgang zählt, und rechnet ab null.
- VW-Datenportal: Kam der erste Bericht mit Ladezustand erst mitten in oder nach der Ladung, stand der Vorgang mit zu hohem Start-SoC da, im schlimmsten Fall 100 % → 100 % mit 0 kWh. Der Start-SoC wird dann aus dem Energiezähler nachgerechnet (höchstens bis zum Wert des Berichts vor dem Einstecken) und die Startzeit entsprechend vorgezogen. Bereits angelegte Vorgänge werden nicht geändert.

## [0.51.0] — 2026-11-05

### Fixed
- Kein doppelter Eintrag nach einem Funkloch: Die Apps schicken beim Anlegen ihre lokale ID als `Idempotency-Key` mit. Kommt dieselbe Anlage noch einmal (die Antwort auf den ersten Versuch ging verloren), liefert der Server den schon angelegten Eintrag zurück statt einen zweiten anzulegen. Gilt für Ladevorgänge, Fahrzeuge, Anbieter, Ladeorte, Grundgebühren, Fahrzeugkosten, Erinnerungen, Erstattungssätze, Reifensätze und Profilmessungen (iOS 1.18.0, Android 1.11). Ohne den Header – Weboberfläche, Home Assistant, ältere Apps – bleibt alles wie bisher.

## [0.50.0] — 2026-11-04

### Added
- THG-Quote eintragen: neue Kategorie „THG-Quote“ im Kostenformular auf der Seite „Fahrzeug“. Sie ist eine Gutschrift und zählt negativ für das Kalenderjahr ihres Datums, gleichmäßig auf die Monate verteilt – 300 € sind 25 € pro Monat in Gesamtkosten, Kosten je km und Jahresübersicht. Nur begonnene Monate zählen.
- Wurde das Auto erst im Laufe des Jahres gekauft oder geleast (Kaufdatum bzw. Leasingbeginn am Fahrzeug), verteilt sich der volle Betrag auf die Monate ab dann – Kauf im Juli, 300 €: 6 × 50 €.
- „Jährlich“ trägt die Quote für jedes Folgejahr ein. Sie kommt mit ins Backup und wird mit den Apps synchronisiert (iOS 1.17.0, Android 1.10).

## [0.49.1] — 2026-11-04

### Fixed
- **Ø Verbrauch mit Zeitraumfilter.** Der Ø Verbrauch im Dashboard ist jetzt
  der nach km gewichtete Durchschnitt der Verbrauchswerte der einzelnen
  Ladevorgänge (über die ganze Fahrzeughistorie gerechnet, wie im
  Rückblick). Vorher: kWh ab der zweiten Ladung im Zeitraum ÷ km zwischen
  erstem und letztem Kilometerstand – bei „Monat bis jetzt“ mit zwei
  Ladungen (19,4 und 20,6 kWh/100 km) kamen so 29,5 heraus.
- **Preis je 100 km** = Ø Verbrauch × Ø Preis je kWh (inkl. Grundgebühren),
  statt Kosten ab der zweiten Ladung ÷ km.
- **Gefahrene Kilometer** zählen je Fahrzeug ab dem letzten Kilometerstand
  vor dem Zeitraum (wie im Rückblick) und werden über die Fahrzeuge summiert –
  vorher wurden ohne Fahrzeugfilter Kilometerstände verschiedener Autos
  voneinander abgezogen.
- Monatsverbrauch: der erste Vorgang im Zeitraum bekommt seinen Vorgänger.

## [0.49.0] — 2026-11-02

### Added
- **Kosten auf längere Zeiträume verteilen.** Neues Feld „Verteilen auf“
  (Monate oder Jahre) an jedem Fahrzeug-Kosteneintrag. Reifen für 800 € auf
  4 Jahre zählen dann mit 16,67 € je Monat in Gesamtkosten, Kosten je km und
  Jahresübersicht – Monat für Monat ab dem Kaufdatum, statt alles im
  Kaufmonat; noch nicht begonnene Monate zählen erst, wenn sie dran sind. Bei
  wiederkehrenden Kosten wird jede Zahlung für sich verteilt (z. B. die
  Jahresversicherung auf 12 Monate).
- Die Kostenliste zeigt Monatsanteil und bisher eingeflossenen Betrag
  (`spread_monthly`, `spread_to_date` in der API). Neue Spalte
  `spread_months` (Migration), im Backup hinten an `costs.csv`, im Sync der
  Apps (iOS 1.16.0, Android 1.9).

## [0.48.0] — 2026-10-27

### Added
- **Ø-Geschwindigkeit aus der MySkoda-Fahrtenstatistik.** Der MySkoda-Abgleich
  erkennt den Fahrten-Export der App an den Spalten (`myskoda_trips.py`) und
  füllt je Ladevorgang `avg_speed_kmh` = Summe km / Summe Fahrzeit der Fahrten
  seit dem Vorgang davor, zugeordnet über den Kilometerstand (Fahrten mit
  Ladestopp anteilig). Fehlende km-Stände an Vorgängen mit Uhrzeit werden aus
  der letzten Fahrt davor ergänzt. Nur leere Felder, Vorschau zum Abhaken,
  Hinweis bei weniger als 80 % Abdeckung.

## [0.47.0] — 2026-10-27

### Added
- **Ø km/h seit Laden** (`avg_speed_kmh`) am Ladevorgang: Durchschnittsgeschwindigkeit
  seit dem letzten Laden aus dem Bordcomputer. Keine automatische Quelle liefert sie.
- **Mehrverbrauch nach Tempo und Temperatur**: der Verbrauch jeder Fahrt wird in
  Normal, Tempo (Luftwiderstand ~ v²), Temperatur (Heiz-/Kühlleistung je Stunde,
  also je km umso mehr, je langsamer) und Rest aufgeteilt. Physikalisches Modell
  mit Vorgabewerten, die mit jeder Fahrt mehr den eigenen Daten weichen; ab 5
  Fahrten mit Tempo und Temperatur. In der Ladevorgangsliste
  (`SessionOut.consumption_breakdown`) und im Dashboard
  (`GET /api/stats/drive-breakdown`).

## [0.46.1] — 2026-10-27

### Fixed
- **Gesamtpreis ließ sich beim Bearbeiten nicht festlegen.** `update_session()`
  rechnete den Gesamtpreis immer aus dem Preis je kWh neu, sobald einer da war.
  Die Apps schicken beide Felder bei jedem Speichern mit, also gewann der alte
  kWh-Preis. Jetzt gewinnt ein geänderter Gesamtpreis, der Preis je kWh wird
  daraus abgeleitet (`tests/test_session_price_edit.py`).

## [0.46.0] — 2026-10-26

### Added
- **Mehrere automatische Quellen je Fahrzeug ohne Dubletten.** Vor dem Anlegen
  sucht jede Quelle (HA-Push, MyŠkoda, VW-Datenportal, Renault, BMW CarData)
  einen Vorgang desselben Fahrzeugs mit überlappender Ladezeit und ergänzt ihn,
  statt einen zweiten anzulegen (`session_merge.py`). Leere Felder werden immer
  gefüllt; überschrieben wird nur an noch zu prüfenden automatischen Vorgängen,
  je Feld nach Genauigkeit der Quelle. Änderungen stehen in der Notiz.

### Changed
- Die Sperre „nur eine automatische Quelle je Fahrzeug“ ist entfallen.
- **VW-Datenportal: kWh gelten als geschätzt.** Der Zähler des Portals ist aus
  dem SoC gerechnet. Neue Vorgänge bekommen die Server-Schätzung (SoC-Hub ×
  Akkukapazität), der Zählerstand nur ohne SoC. Bestandsvorgänge werden einmalig
  auf „geschätzt“ umgestellt (neue Tabelle `applied_data_migrations`).

## [0.45.0] — 2026-10-23

### Added
- **Laufender Ladevorgang** („Lädt gerade“) ganz oben im Dashboard und über der
  Ladevorgangsliste, mit Beginn, Start-SoC, aktuellem SoC, bisher geladenen kWh
  (gemessen oder geschätzt), AC/DC, km-Stand, Außentemperatur und Stand des
  letzten Berichts. Quellen: MyŠkoda, VW-Datenportal, Renault (offener Zustand
  der Ladeerkennung) und Home Assistant (neue Startmeldung, Lademonitor-HA
  0.9.0). BMW CarData kennt keine laufenden Vorgänge.
- `GET /api/sessions/active`, `POST /api/sessions/active` (Startmeldung bzw.
  Zwischenstand aus HA) und `DELETE /api/sessions/active?vehicle_external_id=`.
  Der Push am Ladeende räumt die HA-Meldung weg; eine Meldung ohne Ende
  verschwindet nach drei Tagen aus der Anzeige.

## [0.44.3] — 2026-10-21

### Fixed
- **MyŠkoda: Kabelstatus aus `charging.status.plugConnectionState`** (seit API
  1.1.0). Die API lässt `state` weg, wenn die Kombination aus Ladeprozess und
  Stecker keinen Namen hat; weggelassen heißt laut Doku nicht ausgesteckt.
  `VehicleSnapshot.is_plugged_in` nimmt jetzt zuerst den Kabelstatus
  (Rückspeisung zählt weiter als ausgesteckt), `charging_state` fällt ohne
  `state` auf `PLUG_CONNECTED`/`PLUG_DISCONNECTED` zurück, damit die
  Zustandsmaschine entscheiden kann. Unbekannte Werte werden ignoriert.
  Tests: `tests/test_myskoda_plug.py`.

## [0.44.2] — 2026-10-21

### Changed
- **Start-SoC-Korrektur abhängig von der Fahrt** (`charge_detection.energy_based_start()`).
  Die Ladeerkennung merkt sich den Kilometerstand des Berichts, der den SoC lieferte
  (`last_soc_odometer_km`, `open_soc_start_odometer_km`). Ist das Fahrzeug seitdem
  gefahren, wird schon ab 2 Punkten korrigiert, ohne Fahrt gar nicht, ohne
  Kilometerstände weiter ab 5 Punkten. Migration: zwei INTEGER-Spalten je Quelle.

## [0.44.1] — 2026-10-21

### Fixed
- **Start-SoC aus gemessener Energie nachgerechnet** (`charge_detection.energy_based_start()`).
  Hat der Bericht beim Einstecken keinen SoC, war der Startwert der letzte bekannte,
  auch nach einer Fahrt (ID.3, 20.10.2026: 77 % statt rund 50 %). Mit Energiezähler
  und Akkukapazität gilt jetzt `SoC_Ende − kWh / Kapazität`, wenn das mindestens
  5 Punkte niedriger liegt; nie nach oben, nie unter 0 %. Vermerk in Notiz und Protokoll.

## [0.44.0] — 2026-10-19

### Added
- **Ladevorgang bearbeiten: alle gespeicherten Felder** (`templates/sessions.html`).
  Standardmäßig neu: Endzeit, Notiz, Netzbezug (`grid_energy_kwh`). Hinter dem
  Schalter „Alle Felder anzeigen“ (im `localStorage` gemerkt): Koordinaten,
  `energy_is_estimated`, `outside_temp_source` und beim Bearbeiten Quelle,
  `external_session_id`, `needs_review` und das Fahrzeug, dazu ID und
  Zeitstempel zur Info. Erweiterte Felder gehen nur bei einer echten Änderung
  mit, damit die Ableitungen des Servers (Temperatur-Herkunft, „geschätzt“)
  weiter greifen. Unveränderte Zeiten behalten ihre Sekunden.
- `PATCH /api/sessions/{id}` nimmt `vehicle_id` (nur eigene Fahrzeuge),
  `source` und `external_session_id` an; `null` bei den beiden Pflichtfeldern
  ändert nichts.

### Changed
- Das Fahrzeugfeld ist beim Bearbeiten im einfachen Formular gesperrt (die
  Änderung wurde bisher stillschweigend verworfen).

## [0.43.4] — 2026-10-19

### Fixed
- **Uhrzeit automatisch erkannter Ladevorgänge** (MyŠkoda, VW-Datenportal,
  Renault): `charge_detection.create_session()` schrieb `start_time`/`end_time`
  als naive UTC, die DB erwartet naive Ortszeit (wie HA-Push und BMW CarData).
  Folge: Vorgänge standen in Mitteleuropa 1–2 h zu früh. Jetzt über
  `utc_to_local()` umgerechnet; die `external_session_id` bleibt UTC-basiert.
  Bestandsvorgänge werden nicht migriert.

## [0.43.3] — 2026-10-19

### Changed
- **API & Debug: gewählte Quelle wird am Konto gespeichert** (`User.api_debug_source`,
  `PUT /api/auth/api-debug-source`) statt im `localStorage`. Ohne gespeicherte
  Auswahl öffnet die Seite die erste Quelle mit eingeschaltetem Abruf
  (Reihenfolge MyŠkoda, BMW, VW, Renault).

## [0.43.2] — 2026-10-19

### Fixed
- **VW-Datenportal: Datensatz mit älterem Stand als der zuletzt verarbeitete
  wird übersprungen** (`vw_data_act_poller._apply`). Beim ID.3 kam nach einem
  Stand von 06:02 (Kabel gezogen) ein ZIP mit dem Stand von 05:24 (Kabel
  steckt) und eröffnete einen Ladevorgang mit Startzeit 05:24.
- **Ladevorgang wird angelegt, sobald die Quelle einmal „lädt“ gemeldet hat**
  (`charge_detection.finish_open_session`, neue Spalte `open_charging_seen`),
  auch ohne SoC-Zuwachs, Leistung oder Zählerstand – vorher verworfen. Nur
  „steckt, lädt aber nicht“ (bereit, Ziel erreicht) bleibt Rauschen.

## [0.43.1] — 2026-10-19

### Changed
- **Automatischer Abruf geht beim Speichern der Zugangsdaten an** (MyŠkoda,
  VW-Datenportal, Renault: sobald Zugangsdaten und FIN stehen; BMW CarData:
  nach dem Verbinden, sobald die FIN bekannt ist). Nicht, wenn für das
  Fahrzeug schon eine andere Quelle aktiv ist. Ein bewusst ausgeschalteter
  Abruf bleibt aus, bis neue Zugangsdaten kommen (`auto_enable.py`).

## [0.43.0] — 2026-10-19

### Added
- **API & Debug: Umschalter zwischen den Quellen** (MyŠkoda, BMW CarData,
  VW-Konzern, Renault/Dacia). Gezeigt wird nur die gewählte, die Auswahl
  merkt sich der Browser (`localStorage`), `#source=myskoda|bmw|vw|renault`
  gibt sie per Link vor.
- **Protokoll als ZIP** für alle vier Quellen (`GET /api/<quelle>/logs/export.zip`,
  `log_export.py`): `protokoll.json` mit allen Einträgen, älteste zuerst, und
  je Eintrag mit Rohdaten eine Datei unter `rohdaten/`.

### Fixed
- **VW-Datenportal: Energiezähler ohne Stand vor dem Einstecken.** Fehlte
  `last_energy_raw_kwh` (erster Vorgang nach dem Einrichten), wurde der erste
  Zählerwert mit steckendem Kabel zum Ausgangswert und die bis dahin geladene
  Energie fehlte (Enyaq 18./19.10.2026: 36 statt 49 kWh). Jetzt gilt in
  diesem Fall null, solange der erste Wert ein plausibler Einzelvorgang ist
  (bis 250 kWh); ein höherer Wert bleibt als Gesamtzähler der Ausgangswert.

## [0.42.0] — 2026-10-16

### Added
- **Renault und Dacia als fünfte automatische Quelle** (`renault.py`,
  `renault_poller.py`, `routers/renault.py`, Endpunkte unter `/api/renault`).
  Login und Abruf sind aus `renault-api` (hacf-fr, MIT) nachgebaut, das auch
  die Home-Assistant-Integration `renault` nutzt: Gigya-Anmeldung mit
  E-Mail und Passwort, danach Kamereon `battery-status`, `cockpit`,
  `location` und `hvac-status`. Die Ladevorgänge setzt die gemeinsame
  Ladeerkennung (`charge_detection.py`) zusammen, wie bei MyŠkoda und dem
  VW-Datenportal, inklusive Rückdatierung und Nacherkennung.
- Zwei-Faktor-Anmeldung per E-Mail-Code in der Web-UI. Login-Token und
  Geräte-Kennungen werden gespeichert (verschlüsselt, wenn
  `FIELD_ENCRYPTION_KEY` gesetzt ist), damit ein Neustart keinen neuen Code
  verlangt. Fällt die Anmeldung im Hintergrund weg (`auth_error` oder
  `tfa_required`), kommt beim Übergang eine Mail.
- Die Zusatzabrufe (Kilometerstand, Position, Temperatur) laufen nur beim
  ersten Abruf, beim Ein- oder Ausstecken und bei einem SoC-Sprung, um das
  Kontingent von rund 60 Anfragen je Stunde und Konto zu schonen.

### Known issues
- Nicht gegen ein echtes My-Renault-Konto getestet, nur gegen einen
  nachgebauten Dienst (`tests/test_renault.py`).

## [0.41.1] — 2026-10-15

### Fixed
- **VW-Datenportal: kurze Ladevorgänge zwischen zwei Datensätzen.** Ein ZIP
  enthält je Datenfeld nur den letzten Wert (in den echten Skoda-Daten kommt
  jeder Schlüssel genau einmal vor), keinen Verlauf. Ein Vorgang, der
  komplett zwischen zwei Datensätzen liegt, wurde deshalb nur über einen
  SoC-Sprung ab 5 Punkten nacherkannt. Die Nacherkennung
  (`charge_detection.detect_missed_session`) greift jetzt zusätzlich, wenn
  der Energiezähler des Fahrzeugs um mindestens 1 kWh gestiegen ist
  (`MISSED_SESSION_MIN_ENERGY_KWH`); die gemessenen kWh werden übernommen.
  Ein Zähler, der je Vorgang bei null beginnt, wird wie bisher erkannt.

## [0.41.0] — 2026-10-15

### Added
- **Gemessene Kosten und Sonnenanteil bei der Heimladung** (PV-Anlage,
  Hausakku): `POST /api/sessions/auto` nimmt optional `grid_energy_kwh`
  (davon aus dem Netz, Rest von Sonne/Hausakku) und `price_total` (gemessene
  Kosten, z.B. bei zeitabhängigem Tarif) an. Ein `price_total` ersetzt den
  Preis aus dem Preis-Gedächtnis des Anbieters, `price_per_kwh` wird daraus
  abgeleitet. Anbieter und Ladeort werden weiterhin über die Koordinaten
  zugeordnet. Unbrauchbare Sensorwerte (`unknown`, negativ) lassen das Feld
  weg, statt den Push abzulehnen.
- Neue Spalte `ChargingSession.grid_energy_kwh` (leer = unbekannt), in
  `SessionOut`, `SessionCreate`/`SessionUpdate` (Sync der Apps) und im
  Backup (`sessions.csv`, Spalte am Ende, ältere ZIPs bleiben importierbar).
  Ein Netzbezug über der geladenen Energie wird auf diese gekappt (nur gegen
  echte, nicht gegen geschätzte kWh).
- `StatsSummary.solar_kwh`: von Sonne/Hausakku geladene kWh im Zeitraum.
- Web-UI: Sonnenanteil „☀ 78 % Sonne“ unter den Kosten in der
  Ladevorgangsliste.

### Changed
- Das Preis-Gedächtnis des Anbieters (`last_price_ac/dc_per_kwh`) wird von
  Vorgängen mit Sonnenanteil nicht mehr überschrieben, auch nicht beim
  späteren Prüfen und Speichern: ihr Preis je kWh ist ein Mischwert aus
  Netz- und Sonnenstrom und würde die nächste Ladung ohne Messung viel zu
  billig vorschlagen.

## [0.40.1] — 2026-10-15

### Fixed
- **Ladeerkennung: Bericht ohne SoC löscht den letzten bekannten nicht mehr**
  (`charge_detection.apply_snapshot`). Das VW-Datenportal liefert neben
  vollständigen Berichten auch Teilberichte (nur Einstellungen und
  Ladezustand). `last_soc` wurde dadurch auf `None` gesetzt; begann das Laden
  im nächsten Bericht, fehlten Start-SoC und Rückdatierung. Fehlt der SoC beim
  Einstecken, gilt jetzt der letzte bekannte Wert. Gefunden an echten
  Skoda-Datensätzen.

## [0.40.0] — 2026-10-14

### Added
- **Abgleich mit der MySkoda-App** (`myskoda_import.py`,
  `POST /api/import/myskoda/preview` und `/commit`): liest den CSV-Export der
  Ladestatistik und ordnet jede Ladung den vorhandenen Ladevorgängen zu.
  Vorgänge mit Endzeit passen zu einer Ladung (Überschneidung oder Beginn
  höchstens 3 h entfernt), Vorgänge ohne Endzeit zu bis zu vier
  aufeinanderfolgenden Ladungen (Spritmonitor-Sammeleinträge), geprüft über
  die kWh-Summe bzw. den SoC an beiden Enden.
- Vorgeschlagen werden Start-/End-SoC (Abweichung über 2 Punkte oder leer),
  Start-/Endzeit (Import ohne Uhrzeit oder Abweichung über 30 min), fehlende
  Lade-Art (DC über 12 kW mittlere Leistung) und fehlende kWh. Jede
  übernommene Änderung wird in der Notiz vermerkt.
- Ladungen ohne Vorgang in der Nähe (±1/+3 Tage) werden mit `source=import`,
  `needs_review`, `energy_meter="vehicle"` und
  `external_session_id=myskoda-app-<Session ID>` angelegt; ein zweiter Lauf
  ändert nichts mehr. Nicht eindeutig Zuordenbares erscheint nur als Hinweis.
- Web-UI: Bereich „MySkoda-App“ auf der Import-Seite mit Vorschau und
  Auswahl je Vorgang.

## [0.39.0] — 2026-10-14

### Added
- **VW-Datenportal nach EU Data Act als vierte automatische Quelle**
  (`vw_data_act.py`, `vw_data_act_poller.py`, `routers/vw_data_act.py`) für
  alle Marken des VW-Konzerns außer Porsche. Anmeldung per nachgebautem
  OIDC-Login mit E-Mail und Passwort (portiert aus den MIT-lizenzierten
  Projekten HA_VAG-EU-Data-Act und carconnectivity-connector-vw-eu-data-act),
  danach liest der Server alle 15 Minuten die neuen ZIP-Datensätze der
  fortlaufenden Datenanfrage.
- Die Ladeerkennung aus dem MyŠkoda-Poller liegt jetzt in
  `charge_detection.py` und wird von beiden Quellen genutzt; die Zustands-
  spalten sind ein Mixin (`ChargeDetectionStateMixin`). Neu ist gemessene
  Energie aus einem Zähler im Fahrzeug (`last_energy_raw_kwh`,
  `open_energy_kwh`, `open_energy_raw_kwh`, auch auf `myskoda_configs`):
  aufsummiert werden nur Zuwächse, damit Gesamt- und Je-Vorgang-Zähler
  dasselbe ergeben. Messort Fahrzeug (`energy_meter="vehicle"`).
- Neue Tabellen `vw_data_act_configs` und `vw_data_act_log_entries` (E-Mail,
  Passwort, FIN und Rohdaten verschlüsselt, wenn `FIELD_ENCRYPTION_KEY`
  gesetzt ist). Nicht im Backup, nicht im Sync.
- Web-UI: Abschnitt „VW-Konzern: Datenportal nach EU Data Act“ auf der Seite
  „API & Debug“ samt Protokoll; Mail beim Übergang nach `auth_error` und nach
  `no_request` (Datenanfrage abgelaufen).
- Einschalten wird abgelehnt (422), wenn für dasselbe Fahrzeug MyŠkoda oder
  BMW CarData aktiv ist.

## [0.37.0] — 2026-10-11

### Added
- **BMW CarData als dritte automatische Quelle** (`bmw_cardata.py`,
  `bmw_cardata_poller.py`, `routers/bmw_cardata.py`): Anmeldung per Device
  Code Flow mit PKCE (Scope `cardata:api:read`, kein Streaming), danach liest
  der Server `/customers/vehicles/{vin}/chargingHistory` und legt jeden
  abgeschlossenen Ladevorgang als `source=automatic`, `needs_review` an.
- `energyConsumedFromPowerGridKwh` gilt als gemessen
  (`energy_is_estimated=false`, `energy_meter="charger"`); AC/DC aus der
  Ladeleistung (über 23 kW = DC); Anbieter über den Ladeort, sonst über den
  von BMW erkannten Ladepunkt-Betreiber, wenn ein Anbieter genau so heißt.
- Neue Tabellen `bmw_cardata_configs` und `bmw_cardata_log_entries`
  (Client-ID, FIN, Tokens und Rohdaten verschlüsselt, wenn
  `FIELD_ENCRYPTION_KEY` gesetzt ist). Eigenes Tageskontingent: 40 der 50
  Anfragen je Konto, Abruf standardmäßig alle 4 Stunden, erster Abruf 30 Tage
  zurück.
- Web-UI: Abschnitt „Ladehistorie von BMW“ auf der Seite „API & Debug“ samt
  Protokoll; Mail beim Übergang nach `auth_error`.

## [0.36.0] — 2026-10-11

### Added
- **Jahres- und Monatsrückblick** (`review.py`):
  `GET /api/stats/review?period=year|month&year=&month=&vehicle_id=` mit
  Kennzahlen (`totals`, Vorperiode `previous`), Ersparnis gegenüber einem
  Verbrenner (`savings`), Rekorden (`records`), Verteilung AC/DC und
  Zuhause/Arbeit/unterwegs (`split`) und – beim Jahr – zwölf Monatszeilen
  (`monthly`). Regeln wie im Vertrag `schritt-11-vertrag.md`, die Apps rechnen
  sie lokal nach.
- **Vergleichsfahrzeug** je Nutzer: `GET`/`PUT /api/combustion-vehicle`
  (`fuel_type` petrol/diesel, `consumption_l_per_100km`, `fuel_price_per_l`,
  `grid_co2_kg_per_kwh`; ohne gespeicherte Werte Standardwerte mit
  `configured: false`). Neue Spalten `combustion_*` am Nutzer.
- Web-Seite `/review` (Jahr/Monat, Fahrzeugfilter, Druckansicht), Kachel im
  Dashboard, Abschnitt „Vergleichsfahrzeug“ in den Einstellungen.
- Jahresrückblick per Mail Anfang Januar (`User.notify_yearly_review`,
  Standard an – auch für Bestandsnutzer; Merker `last_yearly_review_year`).
  `NotificationSettingsUpdate.notify_yearly_review` ist optional.

### Changed
- Der Monatsbericht enthält zusätzlich Vormonatsvergleich, Ersparnis und
  Rekorde; sein Knopf führt auf den Monatsrückblick.
- `renderVerticalBarChart` liegt jetzt in `static/ui.js` (Dashboard und
  Rückblick).

## [0.35.0] — 2026-10-11

### Added
- **Erstattungsbericht für den Dienstwagen** (`reimbursement.py`,
  `routers/reimbursement.py`): neue Fahrzeugfelder `is_company_car`,
  `reimbursement_mode` (`flat`/`actual`), `reimbursement_include_fees`,
  `employee_name`, `employee_number`, `license_plate` (die drei letzten
  verschlüsselt) und `reimbursement_monthly_mail`; neue Tabelle
  `reimbursement_rates` (Satz je kWh mit `valid_from`, CRUD unter
  `/api/reimbursement/rates`, Grabstein-Typ `reimbursement_rate`).
- `GET /api/reimbursement/report?vehicle_id=&from=&to=&format=json|csv`: nur
  Heimladungen (`Provider.charging_place == "home"`), kWh-Herkunft
  `charger`/`vehicle`/`estimated`, Summen je Monat; CSV auf Deutsch mit
  Semikolon und Dezimalkomma.
- Web-Seite `/reimbursement` (Unterseite von „Fahrzeug“) mit Einstellungen,
  Sätzen, Bericht, CSV-Download und Druckansicht für PDF.
- Optionale Monatsmail mit dem Bericht des Vormonats als CSV-Anhang
  (`mailer.send` kann jetzt Anhänge).
- Backup: Dienstwagen-Spalten in `vehicles.csv`, neue `reimbursement_rates.csv`
  (beim Import optional).

## [0.34.0] — 2026-10-11

### Added
- **Reale Reichweite je Temperatur** (`range_estimate.py`): `GET
  /api/stats/temperature` liefert zusätzlich `range` (nur bei genau einem
  Fahrzeug mit Akkukapazität): Reichweite 100 → 0 % in 5-°C-Schritten über den
  gemessenen Bereich plus 0 und 20 °C (`extrapolated` außerhalb), dazu `curve`
  mit dem Verbrauch ab Akku je ganzem Grad von −20 bis 40 °C für den
  Reichweitenrechner der Apps. Der Ladeverlust (energiegewichtet aus
  `battery.py`, mindestens 3 an der Ladesäule gemessene Vorgänge) wird je Fahrt
  herausgerechnet, nur bei an der Ladesäule gemessener Energie.
- Dashboard-Abschnitt „Reale Reichweite (100 → 0 %)“.

### Fixed
- `trend` in `GET /api/stats/temperature` enthielt `model`, `curve`,
  `breakpoint_c`, `slope_cold`, `slope_warm` und `at_0c_is_extrapolated` nie
  (seit v0.25.0 berechnet, aber nicht ausgeliefert).

## [0.33.0] — 2026-10-10

### Added
- **Erinnerungen** (`models.Reminder`, `/api/reminders`, `reminders.py`): Art
  (`hu`, `inspection`, `brake_fluid`, `tire_winter`, `tire_summer`,
  `insurance`, `tax`, `thg`, `custom`), Bezeichnung und Notiz (verschlüsselt),
  `due_date`/`due_km`, `repeat_months`/`repeat_km`, `lead_days`/`lead_km`.
  Nur lesend: `status` (`ok`/`due_soon`/`overdue`/`done`), `current_km`,
  `km_remaining`, `km_forecast_date`, `days_remaining`, `next_due_date`,
  `cost_category`. Grabstein-Typ `reminder`.
- `POST /api/reminders/{id}/complete`: setzt die nächste Fälligkeit aus der
  Wiederholung (feste Kalendertage bei Reifenwechsel, Versicherung, Steuer,
  THG). Ein neuer Reifenwechsel hakt die passende Erinnerung ab.
- Mail je Stufe (bald fällig/überfällig), Schalter `notify_reminders`
  (Standard an; in `PUT /api/auth/notifications` optional).
- Web: Bereich „Erinnerungen“ auf der Seite „Fahrzeug“, Hinweis oben im
  Dashboard. Backup: neue `reminders.csv` (beim Import optional).

## [0.32.0] — 2026-10-10

### Added
- **Fahrzeugkosten** (`models.VehicleCost`, `/api/vehicle-costs`): Betrag,
  Kategorie (`insurance`, `tax`, `maintenance`, `repair`, `tires`, `wallbox`,
  `parking`, `toll`, `cleaning`, `other`), Wiederholung `once`/`monthly`/
  `yearly` mit optionalem Enddatum, km-Stand, Bezeichnung und Notiz
  (verschlüsselt). Antwort mit `paid_to_date`. Grabstein-Typ `vehicle_cost`.
- `GET /api/vehicle-costs/summary`: Kosten je Kalenderjahr und Kategorie inkl.
  Laden, Wertverlust/Leasing und Kosten je km.
- **Kauf/Leasing am Fahrzeug**: `ownership` (`none`/`purchase`/`leasing`),
  `purchase_price`, `purchase_date`, `first_registration`,
  `purchase_odometer_km`, `depreciation_monthly_override`,
  `leasing_rate_monthly`, `leasing_start`, `leasing_end`,
  `leasing_down_payment`. Nur lesend: `estimated_value`,
  `depreciation_suggested_monthly`, `ownership_monthly` (`vehicle_costs.py`).
- `GET /api/stats/summary` liefert `vehicle_costs` (Gesamtkosten, Kosten je km,
  je Kategorie), `null` ohne Kosten- oder Kauf/Leasing-Angaben.
- Web: neue Seite „Fahrzeug“, Kauf/Leasing im Fahrzeug-Formular, Dashboard-
  Abschnitt „Gesamtkosten“, Zeile „Fahrzeugkosten“ im Monatsbericht.
- Backup: Kauf/Leasing-Spalten in `vehicles.csv`, neue `costs.csv` (beim Import
  beides optional).

## [0.31.0] — 2026-10-10

### Added
- `POST /api/sessions/auto` nimmt optional `energy_meter` (`charger`/`vehicle`)
  an. Gespeichert wird es nur zusammen mit einer echten `energy_kwh` und wie
  beim normalen Anlegen nur als Ausnahme vom Anbieter
  (`normalize_energy_meter()`). Ein unbekannter Wert verwirft den Push nicht.
  Gegenstück ist der Wallbox-Energiezähler in Lademonitor-HA 0.6.0: dessen
  kWh sind eine Messung an der Ladesäule und sollen auch bei einem
  Heim-Anbieter mit Messort „Fahrzeug" in die Verlustrechnung eingehen.
- `Provider.charging_place` (`home`/`work`/`public`, Standard `public`), im
  Anbieter-Formular als „Ladeort". Neu in `GET /api/stats/summary`:
  `by_place` mit Vorgängen, kWh, Kosten (inkl. Grundgebühren) und Preis je kWh
  je Ladeort. Die Liste bleibt leer, solange im gefilterten Zeitraum kein
  Vorgang zuhause oder bei der Arbeit liegt; Vorgänge ohne Anbieter zählen als
  unterwegs. Backup-Spalte `charging_place` in `providers.csv`, beim Import
  optional.

## [0.30.0] — 2026-09-29

### Added
- **DOT-Alter der Reifen** (`TireSet.dot`, `TireSet.dot_rear`): vierstelliger
  Datumscode (Woche + Jahr), geprüft und normalisiert (`tires.parse_dot()`,
  akzeptiert auch „23/23" oder die komplette DOT-Nummer). Die Übersicht liefert
  je Satz `produced_on`, `production_age_days` und `age_status`
  (`ok`/`check` ab 6 Jahren/`replace` ab 10). Die DOT gehört nicht zur
  Satz-Signatur – nachgetragen an einer Montage gilt sie für alle Montagen
  desselben Satzes.
- **Profiltiefe** (`TireTreadMeasurement`): Messungen je Montage mit Datum,
  Kilometerstand, geringster Tiefe und optional vier Einzelwerten.
  `GET /api/tires/tread`, `POST /api/tires/{id}/tread`,
  `PATCH`/`DELETE /api/tires/tread/{id}`. Beim Anlegen eines Wechsels nehmen
  `tread` (aufgezogener Satz) und `removed_tread` (vorherige Montage) die
  Messungen gleich mit. Übersicht: `tread_depth_mm`, `tread_measured_on`,
  `tread_status` (`ok`/`low`/`legal_min`) je Montage und je Satz.
- Web-UI: DOT-Felder und Profil beim Wechsel im Formular, neue Spalten
  „Alter (DOT)" und „Profil", eigener Abschnitt „Profiltiefe".

### Fixed
- Die Kennzahl „Mehrverbrauch Winter- gegenüber Sommerreifen" stand ohne Wert
  sichtbar auf der Reifenseite (Inline-`display:flex` schlug `hidden`).

## [0.29.0] — 2026-09-29

### Added
- **Messort der kWh** (`Provider.energy_meter`, `ChargingSession.energy_meter`):
  Ladesäule oder Fahrzeug. Der Anbieter legt den Standard fest, der
  Ladevorgang kann davon abweichen; gespeichert wird nur die Abweichung (leer =
  wie der Anbieter), sodass eine Änderung am Anbieter auf alle folgenden
  Vorgänge durchschlägt. `SessionOut.energy_meter_effective` liefert den
  geltenden Wert. Web-UI: Häkchen beim Anbieter, Auswahl im Ladevorgang
  (vorbefüllt vom Anbieter).

### Changed
- **Akku und Ladeverluste:** im Fahrzeug abgelesene Vorgänge fehlen in der
  Verlustrechnung (`excluded.vehicle_measured`), im Akku-Index bilden sie eine
  eigene Gruppe mit eigenem Anfangswert (`AC/vehicle`, `DC/vehicle`).
- Backup-CSV um die Spalte `energy_meter` in `providers.csv` und
  `sessions.csv` erweitert, beim Import optional.

## [0.28.0] — 2026-09-29

### Added
- **Akku und Ladeverluste** (`battery.py`, `GET /api/stats/battery`, neuer
  Abschnitt im Dashboard): scheinbare Kapazität je Ladevorgang
  (kWh ÷ SoC-Hub × 100) aus Vorgängen mit gemessener Energie und mindestens
  20 Prozentpunkten Hub. Ladeverluste als Mehrbedarf gegenüber der
  Nennkapazität, kWh-gewichtet je Lade-Art und je Anbieter. Akku-Index je
  Quartal relativ zum Anfang der Aufzeichnung, getrennt nach Lade-Art
  normiert, plus Trend pro Jahr ab 180 Tagen und 8 Vorgängen. Geschätzte
  Energie, zu kleiner Hub und Unplausibles werden gezählt statt still
  verworfen.

## [0.27.0] — 2026-09-22

### Added
- **Grundgebühren/Abos der Anbieter** (`models.ProviderFee`, `fees.py`,
  `routers/provider_fees.py`, neuer Abschnitt in den Einstellungen): Betrag je
  Periode, Rhythmus (`monthly`/`yearly`/`once`), Beginn und optionales Ende
  (Kündigung; bei `once` Pflicht). Monatliche Perioden laufen vom
  ursprünglichen Ankertag aus (31.01. → 28.02. → 31.03.), halboffen, und nur bis
  heute; eine angebrochene Periode zählt voll.
- **Umlage nach kWh** auf alle Ladevorgänge des Anbieters in der Periode, auf
  den Cent genau (Rest an den größten Vorgang). Haben alle Vorgänge keine kWh,
  wird gleichmäßig verteilt. Frisch bei jedem Abruf gerechnet wie der
  Verbrauch, nie gespeichert; `price_total` bleibt der Säulenpreis.
- `SessionOut.fee_share` (nur lesend); `StatsSummary.total_fees` und
  `.unallocated_fees`, `ProviderStat.total_fees`, `MonthlyStat.total_fees`.
- Grabstein-Typ `provider_fee`; Löschen eines Anbieters löscht seine Gebühren
  mit, je mit Grabstein.
- Backup: `fees.csv` (beim Import optional), Dublette = Anbieter + Beginn +
  Rhythmus + Betrag.

### Changed
- `total_cost`, `avg_price_per_kwh`, `price_per_100km`, `by_provider[].total_cost`
  und `monthly[].total_cost` enthalten die Grundgebühren. Die Umlage läuft über
  alle Vorgänge, Filter greifen erst danach. Perioden ohne Ladevorgang zählen
  im Monat ihres Beginns, nicht bei einem Fahrzeugfilter.

## [0.26.1] — 2026-09-22

### Added
- **`TireSet.size_rear`**: zweite Größe für die Hinterachse (Mischbereifung),
  optional. `size` gilt ohne sie für alle vier Räder, mit ihr für die
  Vorderachse — ein Pflichtfeld „hinten" wäre bei den meisten Fahrzeugen eine
  Dopplung. Zwei Felder statt eines Freitexts, weil sonst jeder seine eigene
  Schreibweise hätte und ein späterer Vergleich über die Größe daran
  scheiterte. Geht in `_signature()` ein: derselbe Reifen einmal rundum gleich
  und einmal gestaffelt sind zwei Sätze und dürfen nicht zu einer Gruppe
  verschmelzen. Bestandszeilen bleiben NULL — das heißt „gleiche Größe rundum".

### Fixed
- Das deutsche Label der Reifengröße stand als „Groesse" ohne Umlaut da,
  während alle übrigen Texte ihn ausschreiben.

## [0.26.0] — 2026-09-22

### Added
- **Reifensätze als eigene Dimension** (`models.TireSet`, `tires.py`,
  `routers/tires.py`, neue Seite `/tires`): je Wechsel eine Zeile mit Art
  (Sommer/Winter/Ganzjahr), Montagedatum, Größe, Marke, Modell und Notiz. Eine
  Zeile ist eine MONTAGE, kein physischer Satz — es gibt bewusst kein Enddatum,
  der nächste Wechsel beendet den vorigen.
- **`GET /api/tires/comparison`**: Verbrauch je Reifenart und je Satz,
  temperaturbereinigt. Verglichen wird nicht der rohe Saison-Durchschnitt
  (der misst die Jahreszeit), sondern die km-gewichtete relative Abweichung von
  der Verbrauchskurve über der Außentemperatur, zurückgerechnet auf eine
  gemeinsame Referenztemperatur.
- Einstiegserklärung auf der Reifenseite: der erste Eintrag ist der aktuell
  aufgezogene Satz mit seinem tatsächlichen Montagedatum. Sie steht über dem
  Formular, solange noch kein Wechsel existiert — im zugeklappten Hilfetext
  findet sie in genau diesem Moment niemand.
- **`TireSet.odometer_km`**: Kilometerstand beim Wechsel, optional. Ist er an
  beiden Enden einer Montage bekannt, ist die Laufleistung die Differenz —
  exakt, und inklusive der Fahrt über den Wechsel hinweg; sonst bleibt es bei
  der Summe der zugeordneten Fahrten. `km_source` (`odometer`/`drives`) sagt,
  welcher Weg genommen wurde. Ein fehlender oder rückwärts laufender Stand
  fällt sicher auf die Fahrten zurück.
- **`GET /api/tires/overview`**: Laufleistung, Dauer und Fahrten je Montage
  und je Satz (Wiedermontagen zusammengefasst), plus Alter seit der ersten
  Montage. Gezählt werden nur Fahrten, die ganz auf einer Montage lagen —
  dieselbe Regel wie beim Vergleich. Die Web-UI zeigt das als Übersicht über
  der Auswertung und ergänzt die Wechsel-Tabelle um Zeitraum, Dauer, Fahrten
  und Kilometer.
- `overlap_span_c`/`overlap_ok`: gemeinsamer Temperaturbereich der Sätze. Ohne
  ihn ist die Bereinigung eine Hochrechnung; die Web-UI weist darauf **über**
  der Tabelle hin. `drives_without_set`/`drives_spanning_change` zählen die
  ausgeschlossenen Fahrten.
- `tests/test_tires.py`: Zuordnung vor dem ersten Wechsel, Fahrt über einen
  Wechsel hinweg, Zusammenfallen wiedermontierter Sätze, Rückgewinnung eines
  bekannten Aufschlags aus temperaturgetrennten Bändern samt Gegenprobe ohne
  Aufschlag, fehlende Überlappung, CRUD und Fremdzugriff.

### Notes
- Reifensätze sind **nicht** Teil von `SyncEntityType` und bekommen keinen
  Grabstein — die Apps kennen sie noch nicht.
- `_purge_owned_data()` räumt sie beim Löschen eines Nutzers mit weg (FK auf
  Nutzer und Fahrzeug).

## [0.25.0] — 2026-09-22

### Changed
- **`temperature.build_trend()` fittet ein Knickmodell statt einer Geraden**:
  zwei Geraden mit gemeinsamem Knickpunkt
  (`y = a + s_kalt·min(x−b,0) + s_warm·max(x−b,0)`), Knickpunkt in
  0,5-K-Schritten abgesucht. Der Verbrauch über der Temperatur ist eine Wanne
  (Heizen unten, Kühlen oben) — eine Gerade mittelt beide Äste gegeneinander
  weg. Eine Parabel erzwänge symmetrische Krümmung und extrapoliert
  unbrauchbar; beide Äste dürfen unterschiedlich steil sein.
- Bei festem Knickpunkt ist das Modell linear in seinen drei Parametern und
  der Kreuzterm fällt weg — das 3×3-System löst sich in geschlossener Form.
  Weiterhin kein numpy/scipy.

### Added
- **`TempTrendOut.curve`**: Streckenzug des tatsächlich benutzten Modells (zwei
  Eckpunkte bei der Geraden, drei beim Knickmodell), nur über den gemessenen
  Bereich. Dazu `model`, `breakpoint_c`, `slope_cold`, `slope_warm`.
  `slope`/`intercept` beschreiben weiterhin IMMER die einfache Gerade, damit
  ältere App-Builds eine plausible Linie zeichnen.
- **`TempTrendOut.at_0c_is_extrapolated`**: true, sobald 0 °C unter der
  kältesten gemessenen Fahrt liegt. Die Web-Oberfläche hängt den Hinweis direkt
  an die Kennzahl statt in eine Fußnote.

### Notes
- Das Knickmodell ersetzt die Gerade nur bei ≥4 Fahrten UND ≥8 K Spannweite je
  Ast, erwarteter Wannenform und ≥0,10 besserem R². Die letzten beiden Werte
  standen zuerst auf 5 K / 0,05 und wurden an echten Daten korrigiert: ein
  Datensatz ohne Winter bekam damit einen Knick bei 23 °C, bei dem zwei heiße
  Urlaubsfahrten den „warmen" Ast trugen. `tests/test_temperature.py` hält
  diese Fahrten als Regressionsfall fest.

## [0.24.1] — 2026-09-21

### Changed
- **Der Wetterdienst mittelt jetzt über das ganze Fahrt-Intervall** statt über
  einen Zeitpunkt: für jeden Tag zwischen dem vorherigen Ladevorgang und
  diesem die Tagstunden 6–20 Uhr Lokalzeit, an den Rändern auf den
  tatsächlichen Zeitraum beschnitten (`weather._interval_windows()`). Zwei
  Ladungen am selben Tag mitteln nur die Stunden dazwischen; ein Abstand über
  `MAX_INTERVAL_DAYS` (60) wird gekappt. Der Verbrauch eines Vorgangs stammt
  aus der Strecke seit dem vorherigen — die Temperatur beschreibt damit
  denselben Abschnitt.
- **`temperature.py` nimmt solche Werte unverändert**, statt sie wie bisher
  mit `temp(N-1)` zu mitteln: sie decken die Fahrt bereits ab, eine zweite
  Mittelung würde die Nachbarfahrt hineinmischen. Für Fahrzeugwerte bleibt es
  bei der Paarung beider Intervallenden.
- Werte aus dem Fahrzeug (HA-Push, MyŠkoda-Poller) sind unberührt — ein Sensor
  misst zwangsläufig punktuell. **`TemperatureSource.weather_daily`** ist
  deshalb der Normalfall für alles, was der Wetterdienst schreibt; `weather`
  steht nur noch für Bestandszeilen aus der Zeit davor.
- Die Stundenwerte einer Koordinate werden über alle Anfragen hinweg zu EINER
  Reihe zusammengelegt und erst danach ausgewertet: ein Intervall kann länger
  sein als ein Abfragebereich und die Grenze zwischen Vorhersage- und
  Archiv-Endpunkt überschreiten.

### Fixed
- **Zeitraum ohne vollen Stundenwert**: zwei Ladevorgänge wenige Minuten
  auseinander (07:36 → 07:41) ergeben ein Fenster, in dem kein Stundenwert
  liegt. `_evaluate()` greift dort auf die Tagstunden des Ladetages zurück,
  statt gar keinen Wert zu liefern und die Zeile still auf ihrem alten stehen
  zu lassen.
- **Spritmonitor-Importe** tragen keine Uhrzeit (der Importer setzt 00:00).
  Beim Wort genommen traf der alte Punktwert dort systematisch das
  Tagesminimum – an echten Stundendaten im Mittel 3,9 K zu kalt, in der
  Spitze 8,8 K, einseitig auf genau der Hälfte der Daten.

### Added
- **`POST /api/weather/backfill?refresh=true`**: Korrekturlauf für alle, die
  den Nachtrag vor dieser Änderung haben laufen lassen. Holt Werte neu, deren
  Herkunft `weather`/`weather_daily` ist – `vehicle` und `manual` bleiben
  unangetastet, anders als bei `overwrite`. In den Einstellungen als
  Ankreuzfeld beim Nachtrags-Knopf; die Vorschau zeigt dann zusätzlich den
  bisherigen Wert.

## [0.24.0] — 2026-09-21

### Added
- **Außentemperatur vom Wetterdienst**: neuer Schalter in den Einstellungen
  („Außentemperatur automatisch holen"), der die Temperatur für neue
  Ladevorgänge nachträgt, wenn sie nicht vom Fahrzeug kam – plus ein Knopf,
  der sie für bestehende Ladevorgänge nachträgt. Der Nachtrag läuft immer
  zweistufig: Probelauf mit echter Abfrage und Vorschau, geschrieben wird erst
  nach dem Bestätigen. Neue Endpunkte `GET/PUT /api/weather/settings` und
  `POST /api/weather/backfill?dry_run=`.
- **`ChargingSession.outside_temp_source`**: Herkunft der Temperatur
  (`vehicle` | `manual` | `weather`). Wandert in den Backup-Export; ältere
  Backup-ZIPs bleiben importierbar.

### Notes
- Der Schalter hängt am Konto, nicht am Server, und ist **standardmäßig aus**:
  dabei verlässt erstmals eine Koordinate den Server. Übermittelt werden nur
  der Ladeort – auf zwei Nachkommastellen gerundet (rund 1,1 km; feiner wäre
  sinnlos, das Wettermodell rastert in 9–25 km) – und der Tag des Ladebeginns.
- Standardanbieter ist Open-Meteo (ohne API-Schlüssel). Eine selbst betriebene
  Instanz lässt sich in den Einstellungen eintragen.
- Vorhandene Temperaturen werden nie überschrieben; Ladevorgänge ohne
  Koordinaten (weder eigene noch die ihres Ladeorts) bleiben leer und werden
  im Probelauf ausgewiesen.

## [0.23.0] — 2026-09-21

### Added
- **Verbrauch nach Außentemperatur** im Dashboard: Streudiagramm (eine Fahrt =
  ein Punkt) mit Mittelwert je 5-°C-Klasse und Ausgleichsgerade, darüber als
  Kennzahl der Mehrverbrauch bei 0 °C gegenüber 20 °C, dazu ein Vergleich der
  vier Jahreszeiten. Neuer Endpunkt `GET /api/stats/temperature`.
- **`ChargingSession.outside_temp_c`**: Außentemperatur beim Ladebeginn –
  wahlweise von Home Assistant (ab Lademonitor-HA 0.5.0), vom MyŠkoda-Poller
  (falls die API sie liefert) oder von Hand im Ladevorgangs-Formular. Wandert
  in den Backup-Export; ältere Backup-ZIPs bleiben importierbar.

### Notes
- Die Auswertung berücksichtigt nur Ladevorgänge mit Temperatur und nennt die
  Anzahl der übrigen. Eine Ausgleichsgerade gibt es erst ab fünf Fahrten und
  mindestens 8 °C Spannweite, zusammen mit dem Bestimmtheitsmaß R².

## [0.22.0] — 2026-09-20

### Added
- **Web-Oberfläche als App installierbar** ("Zum Startbildschirm hinzufügen"):
  Web-App-Manifest und ein bewusst nicht zwischenspeichernder Service Worker.
- **`GET /api/sync/deletions`**: meldet ausdrücklich, welche Datensätze auf dem
  Server gelöscht wurden, damit die Apps ihren lokalen Spiegel aufräumen können,
  ohne das aus dem Fehlen eines Eintrags raten zu müssen.
- **Automatisierte Tests** (`backend/tests/`) und ein GitHub-Actions-Workflow
  dafür. Nicht Teil des Images.

### Fixed
- **Ladevorgangs-Liste zeigte überall nur die 200 neuesten Einträge** – in der
  Web-Oberfläche, auf der Karte, in der iOS- und in der Android-App.
  `GET /api/sessions` hatte `limit=200` als Vorgabe, und kein Client schickte je
  einen Wert mit. Nach einem Spritmonitor-Import mit mehreren hundert Vorgängen
  waren die älteren nicht erreichbar und wurden von den Apps nie gespiegelt; die
  Statistik zeigte trotzdem vollständige Zahlen, weil sie serverseitig
  aggregiert wird. Ohne Angabe liefert der Endpunkt jetzt alles,
  `limit`/`offset` bleiben für seitenweises Laden verfügbar.
- **Serverseitige Löschungen kamen in den Apps nie an** ("Geisterzeilen"):
  gelöschte Ladevorgänge, Fahrzeuge, Anbieter und Ladeorte verschwinden jetzt
  beim nächsten Abgleich auch auf dem Gerät.

## [0.21.0] — 2026-09-16

### Changed
- **Ein Klick auf einen Ladeort listet dessen Ladevorgänge auf**, statt
  direkt das Bearbeiten-Formular zu öffnen – nachsehen, was man dort
  überhaupt geladen hat, war vorher gar nicht möglich. Eine Zeile öffnet die
  Vorschau, das Bearbeiten des Ortes liegt als Knopf unter der Liste. Mit
  aufgeführt werden auch Ladevorgänge, die im Radius des Ortes liegen, aber
  noch keinem Ort zugeordnet sind (genau die, die das Geo-Matching diesem
  Ort zuschlagen würde).

### Fixed
- **Die Liste eines Clusters erschien praktisch nie.** Sie kam nur, wenn die
  Punkte enger als 11 Meter beieinanderlagen – die GPS-Punkte mehrerer
  Ladevorgänge an derselben Wallbox streuen aber um einige zehn Meter. Man
  zoomte deshalb bis zum Anschlag und stand dann vor einem Cluster, das sich
  nicht mehr auflöste. Ob Hineinzoomen überhaupt noch etwas trennt,
  entscheidet sich jetzt in Bildschirmpixeln bei maximalem Zoom.

## [0.20.0] — 2026-09-15

### Added
- **Kartenansicht** (neue Seite „Karte“ in der Hauptnavigation): zeigt alle
  bekannten Ladeorte und alle Ladevorgänge mit eigenen Koordinaten gemeinsam
  auf einer OpenStreetMap-Karte – das Gegenstück zum Karten-Tab der iOS-App
  (`MapOverviewView.swift`), das es im Web bislang gar nicht gab. Ladeorte
  tragen ihren Matching-Radius als Kreis, damit sichtbar wird, wie nah ein
  Ladevorgang liegen muss, um automatisch diesem Ort zugeordnet zu werden.
- **Zoom-abhängiges Clustering der Ladevorgänge** (dieselbe Single-Linkage-
  Logik wie in der App): ein Klick auf einen Zahlen-Marker zoomt hinein,
  solange sich die Punkte noch auftrennen lassen – liegen sie praktisch am
  selben Punkt (mehrfach an derselben Wallbox geladen), öffnet sich
  stattdessen eine Liste der betroffenen Ladevorgänge. Noch nicht geprüfte
  Einträge (`needs_review`) sind orange statt blau.
- **Vorschau und Schnellaktionen**: ein Klick auf einen einzelnen
  Ladevorgang öffnet eine Detailvorschau; von dort lässt er sich direkt
  bestätigen (nimmt das Prüf-Flag, ohne das Formular zu öffnen) oder auf der
  Ladevorgänge-Seite bearbeiten (`sessions#edit=<id>`). Ein Klick auf einen
  Ladeort öffnet dessen Bearbeiten-Dialog gleich auf der Karte.
- **Legende als Filter** (Ladeorte/Ladevorgänge einzeln ausblenden), der
  bestehende Zeitraum-Filter wirkt auch auf der Karte, und ein Knopf zoomt
  auf den eigenen Standort.

### Changed
- **Leaflet liegt lokal im Image** (`backend/app/static/vendor/leaflet/`)
  statt an einem CDN – dieselbe Überlegung wie bei der seinerzeitigen
  Entfernung von Chart.js, weil nicht jede Installation CDN-Zugriff hat. Nur
  die Kartenkacheln selbst kommen naturgemäß von openstreetmap.org.
- **Datenschutzerklärung** um einen Abschnitt zu den Kartenkacheln ergänzt
  (der Browser kontaktiert dabei OpenStreetMap direkt; die Ladedaten selbst
  werden nicht übermittelt).

## [0.19.0] — 2026-09-14

### Added
- **Rate-Limiting auf `/api/auth/login` und `/api/auth/register`**: neuer,
  leichtgewichtiger In-Memory-Limiter pro Client-IP (kein Redis/slowapi
  nötig) – Login max. 20 Versuche pro 5 Minuten, Registrierung max. 5 pro
  Stunde, danach HTTP 429. Bremst automatisiertes Passwort-Raten und
  Spam-Registrierungen aus, jetzt der Server öffentlich erreichbar ist.
  Zusätzliche Schutzschicht, kein Ersatz für ein starkes, einzigartiges
  Passwort.

### Fixed
- **Nutzername war case-sensitiv**, obwohl die Anmeldung mit E-Mail-Adresse
  Groß-/Kleinschreibung schon länger ignoriert – "Domi" und "domi" wären
  zwei getrennte Konten gewesen. Login, Registrierung und Admin-Nutzeranlage
  vergleichen den Nutzernamen jetzt einheitlich unabhängig von Groß-/
  Kleinschreibung.

## [0.18.0] — 2026-09-13

### Changed
- **Neues Logo**: gestauchte, comic-hafte Fahrzeugsilhouette nach dem Vorbild
  des Škoda Enyaq, dazu Ladesäule und gestricheltes Kabel in Electric Green auf
  dunklem Grund. Ersetzt das bisherige Symbol (Auto-Umriss mit Blitz) in
  Browser-Tab, Lesezeichen, Startbildschirm und PWA-Installation. Entwürfe und
  Generator liegen unter `design/logo/`.
- Favicon-Größen (16 und 32 px) nutzen eine **reduzierte Fassung** desselben
  Motivs – ohne Türfugen, Griffe und Leuchten, dafür mit kräftigerem Kabel; die
  volle Zeichnung zerläuft in dieser Größe zu einem Fleck. Das
  `apple-touch-icon` ist randlos quadratisch, weil iOS seine eigene Maske
  darüberlegt.
- Icon-Verweise in den Seitenköpfen tragen jetzt wie `style.css` eine
  Versionsnummer (`?v=…`) – Browser halten ein Favicon besonders hartnäckig
  fest.
- **Navigationsleiste**: Wort-Bild-Marke statt des bisherigen ⚡-Emojis. Das
  Zeichen liegt dort **quer** – in der Leiste gilt die Quadrat-Beschränkung des
  App-Icons nicht, quer passt die ganze Szene bei gleicher Höhe rund dreimal so
  breit hinein und bleibt lesbar. Größe von Zeichen und Schriftzug regelt
  `clamp()` fließend, damit Marke, Versions-Badge und Menü-Knopf auch auf 320 px
  eine Zeile bleiben, ohne einen zweiten Breakpoint einzuführen.
- **Anmeldeseiten** (Anmelden, Registrieren, Passwort vergessen, Passwort
  setzen, Adresse bestätigen) tragen die Marke ebenfalls – sie haben keine
  Navigationsleiste und waren dadurch als einzige Seiten ganz ohne
  Markenzeichen. Dort größer und zentriert über der Karte; die Grundform liegt
  nur einmal in `style.css`, damit beide Stellen nicht auseinanderlaufen.
- **Datenschutzseite** trägt die Marke ebenfalls – linksbündig über dem
  Zurück-Link statt zentriert, weil sie ein Fließtext-Dokument in voller
  Breite ist und keine zentrierte Karte. Dort fehlte außerdem noch die
  Versionsnummer an den Icon-Verweisen.

### Fixed
- Das von `templates/lademonitor-server.xml` und `ca_profile.xml` verlinkte
  `icon.png` existierte nicht im Repo; der Eintrag im Unraid-App-Katalog hatte
  dadurch ein kaputtes Bild. Die Datei wird jetzt miterzeugt.

## [0.17.0] — 2026-09-09

### Added
- **Datenschutzerklärung** unter `/privacy`, öffentlich erreichbar und im
  Footer jeder Seite sowie bei der Registrierung verlinkt. Beschreibt konkret
  Kontodaten, Ladeorte/-vorgänge, Fahrzeugdaten sowie die drei einzigen Fälle,
  in denen Daten den Server verlassen (OpenStreetMap Nominatim für die
  Adresssuche, die optionale MyŠkoda-Anbindung, ein selbst konfiguriertes
  WebDAV-Backup) – jeweils klar als optional gekennzeichnet.
- Verantwortlicher (Name/Anschrift/Kontakt-E-Mail) über die neuen,
  optionalen Umgebungsvariablen `PRIVACY_CONTROLLER_NAME`,
  `PRIVACY_CONTROLLER_ADDRESS`, `PRIVACY_CONTROLLER_EMAIL` konfigurierbar
  (siehe `.env.example`) – datenschutzrechtlich verantwortlich ist der
  Betreiber der jeweiligen Installation. Ohne gesetzte Variablen zeigt die
  Seite einen deutlichen Hinweis statt unvollständiger Angaben.

## [0.16.0] — 2026-09-09

### Added
- **Eigenes Konto löschen**, unter "Mein Konto" mit dem aktuellen Passwort
  bestätigt. Löscht alle eigenen Daten: Fahrzeuge, Ladevorgänge, Anbieter,
  bekannte Ladeorte, MyŠkoda- und WebDAV-Backup-Konfiguration samt
  Protokollen sowie das eigene Mail-Versandprotokoll. Der letzte verbliebene
  Admin kann sich nicht selbst löschen.

### Fixed
- Die bestehende Admin-Löschfunktion (Benutzerverwaltung) räumte bisher nur
  Nutzer-Datensatz und Sitzungen auf, nicht aber Fahrzeuge, Ladevorgänge,
  Anbieter usw. – bei einem Konto mit echten Daten schlug das an Postgres'
  Fremdschlüssel-Constraint mit einem Serverfehler fehl. Beide Löschwege
  räumen jetzt vollständig auf.

## [0.15.0] — 2026-09-09

### Added
- **Optional: GPS-Koordinaten (Ladeorte und Ladevorgänge, auch ein gerade
  laufender MyŠkoda-Ladevorgang), Notizen (Ladevorgänge und Anbieter),
  automatisch ermittelte Ortsnamen, Fahrzeug-/Ladeort-Namen, die
  Fahrzeug-Identifizierungsnummer (VIN), das MyŠkoda-Debug-Protokoll sowie
  gespeicherte Zugangsdaten (SMTP-Passwort, WebDAV-Adresse/-Nutzername/
  -Passwort, MyŠkoda-API-Key) können jetzt verschlüsselt in der Datenbank
  gespeichert werden** statt im Klartext – relevant, sobald der Server
  öffentlich erreichbar ist statt nur im eigenen Heimnetz. Standardmäßig
  AUS, keine Aktion nötig für einen reinen Heimnetz-Betrieb.

  Aktivieren über die neue optionale Umgebungsvariable
  `FIELD_ENCRYPTION_KEY`:
  ```bash
  python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
  und sicher aufbewahren (z.B. Passwort-Manager) – **nicht** im Datenverzeichnis
  (`/config`) ablegen, sonst landet er im selben Backup wie die damit
  verschlüsselten Daten. Einmal gesetzt und benutzt nicht mehr entfernen – ein
  verlorener oder entfernter Schlüssel macht die betroffenen Felder dauerhaft
  unlesbar, der Server verweigert dann bewusst den Start. Bestehende
  Klartextwerte werden beim nächsten Start mit gesetztem Schlüssel automatisch
  migriert, auch wenn er erst später gesetzt wird. Der aktuelle Stand steht
  als Badge unten in den Einstellungen.

  Kein Zero-Knowledge-Schutz: der Schlüssel liegt im Server-Environment, der
  Server entschlüsselt weiterhin transparent bei jedem Request. Schützt gegen
  Diebstahl von Datenbank/Backup/Datenträger, nicht gegen Einsicht durch, wer
  auch immer den laufenden Server-Prozess kontrolliert. Bewusst NICHT
  verschlüsselt (an SQL-Gleichheitsvergleiche bzw. Eindeutigkeits-Prüfungen pro
  Nutzer gebunden): Fahrzeug-Kurzschlüssel (`external_id`, Home-Assistant-Push),
  Anbieter-Name, Nutzername, E-Mail-Adresse. Der CSV-Export und das
  automatische WebDAV-Backup bleiben bewusst menschenlesbar und damit
  unverschlüsselt.

  Bei einer eigenen DSGVO-Prüfung (systematisch alle Datenbankfelder
  durchgegangen) gefunden und mitkorrigiert: der MyŠkoda-Poller baute die
  interne Dubletten-Kennung eines Ladevorgangs aus der VIN
  (`myskoda-<VIN>-<Startzeit>`) – die wäre trotz verschlüsselter VIN-Spalte
  über dieses zweite, für den Dublettencheck zwingend unverschlüsselte Feld
  wieder im Klartext gelandet. Läuft jetzt über die interne, nicht
  personenbezogene Fahrzeug-ID statt der VIN.

## [0.14.1] — 2026-09-08

### Changed
- **`PUT /api/auth/password` gibt den neuen Token zurück** (`{token, user}` mit
  Status 200) statt eines leeren 204.

  Der Wechsel beendet weiterhin alle Sitzungen des Nutzers und stellt sofort
  eine neue aus – die wurde bisher aber nur als Cookie gesetzt, half also
  ausschließlich der Web-Oberfläche. Ein Client, der sich per
  `Authorization: Bearer` anmeldet (die iOS-App, Home Assistant), hatte seinen
  Token gerade selbst ungültig gemacht, bekam keinen neuen und war beim
  nächsten Aufruf abgemeldet: er musste sich mit dem neuen Passwort ein zweites
  Mal anmelden, obwohl der Server die Sitzung längst erzeugt hatte.

  Für die Web-Oberfläche ändert sich nichts – sie liest nur den Status und
  fährt mit dem Cookie weiter. Und weil 200 wie 204 ein Erfolg ist, läuft auch
  ein Client weiter, der die Antwort gar nicht ausliest.

## [0.14.0] — 2026-09-08

### Added
- **SMTP-Zugang** (Einstellungen → E-Mail, nur für Admins). Gilt bewusst für
  die **gesamte Installation und nicht pro Nutzer** wie das WebDAV-Backup: die
  "Passwort vergessen"-Mail muss gerade dann verschickt werden können, wenn
  niemand angemeldet ist – eine am Nutzer hängende Konfiguration wäre in dem
  Moment nicht erreichbar. Mit Testmail (der einzige ehrliche Verbindungstest)
  und einem Versandprotokoll, ohne das ein fehlgeschlagener Versand unsichtbar
  bliebe.
- **E-Mail-Adresse pro Nutzer**, selbst pflegbar unter "Mein Konto", von Admins
  in der Benutzerverwaltung nachtragbar. Eine neue Adresse bekommt einen
  Bestätigungslink; **nur eine bestätigte Adresse darf ein Passwort
  zurücksetzen** – bei einem Tippfehler hielte sonst ein Fremder einen gültigen
  Token für ein fremdes Konto in der Hand.
- **"Passwort vergessen"**: Link per Mail, eine Stunde gültig, einmal
  verwendbar. Der Endpunkt antwortet **immer** mit 204 – auch bei unbekanntem
  Konto, fehlender Adresse oder erreichtem Limit; jede Unterscheidung wäre ein
  Verzeichnis aller Nutzernamen und Adressen dieses Servers. Höchstens drei
  Anfragen pro Konto und Stunde.
- **Eigenes Passwort ändern** – gab es bisher überhaupt nicht, das Passwort war
  nach der Registrierung unveränderbar.
- **Einladungen**: Admins legen ein Konto an, der Nutzer setzt sein Passwort
  über einen Link selbst. Kein vom Admin vergebenes Startpasswort, das über
  einen zweiten Kanal übermittelt werden müsste und danach zwei Leuten bekannt
  wäre. Das Einlösen bestätigt zugleich die Adresse.
- **Benachrichtigungen**, einzeln pro Nutzer abschaltbar:
  - fehlgeschlagenes WebDAV-Backup (Übergang "läuft" → "kaputt", danach
    höchstens wöchentlich erinnert). Das ist die wertvollste davon: ein
    nächtliches Backup, das seit Wochen scheitert, sieht man sonst nur beim
    zufälligen Öffnen der Einstellungen – und ein Backup, das man fälschlich
    für laufend hält, ist schlimmer als keins.
  - MyŠkoda-Anmeldung fehlgeschlagen (`auth_error`) und Vorwarnung 14/7/1 Tage
    vor Ablauf des API-Keys. Beides steht sonst still, bis jemand die fehlenden
    Ladevorgänge bemerkt.
  - Sammelmeldung über zu prüfende Ladevorgänge, pro Nutzer **aus / täglich /
    wöchentlich**.
  - Monatsbericht mit kWh, Kosten, Ø-Preis, Ø-Verbrauch, km und Anbietern –
    berechnet über denselben Code wie das Dashboard, damit Mail und Web-UI
    nicht auseinanderlaufen können.
  - Meldung an Admins bei neuer Registrierung (die ist bewusst offen; bisher
    fiel ein neues Konto nur beim Nachsehen auf).

### Changed
- **Anmeldung mit Nutzername ODER E-Mail-Adresse**, Groß-/Kleinschreibung der
  Adresse egal. Das Feld heißt in der API weiterhin `username`, damit die
  iOS-App und der Home-Assistant-Login unverändert funktionieren.
- **Beim Zurücksetzen und beim Ändern des Passworts werden alle Sitzungen
  beendet.** Wäre das Konto übernommen worden, liefe die Sitzung des Angreifers
  sonst weiter. Konsequenz in genau dieser App: der
  Home-Assistant-`rest_command`-Token und die iOS-Anmeldung sterben mit und
  müssen neu eingetragen werden – Mail, Bestätigungsseite und Einstellungen
  weisen darauf hin.
- Die Anmeldeseiten (Login, Registrieren + die drei neuen) teilen sich ein
  gemeinsames Grundgerüst `auth_base.html`. Vorher trugen Login und Registrieren
  denselben Style-Block je einmal selbst; mit drei weiteren Seiten wären daraus
  fünf Kopien geworden. Nebenbei haben sie jetzt ein Favicon (bisher `/favicon.ico`
  → 404).

### Security
- **Anmelde-Tokens liegen nicht mehr im Klartext in der Datenbank**, sondern als
  SHA-256-Hash. Ein Auth-Token *ist* eine fertige Anmeldung – wer die Tabelle
  lesen konnte, war damit sofort jeder Nutzer. Bewusst SHA-256 statt bcrypt: der
  Lookup geht über Gleichheit, ein gesalzener Hash ließe sich gar nicht suchen,
  und ein `token_urlsafe(32)` ist bereits 256 Bit Zufall – es gibt nichts zu
  erraten. Die Migration hasht bestehende Zeilen und entfernt danach die
  Klartextspalte; **niemand wird ausgeloggt**.
- Dieselbe Behandlung für die neuen Einmal-Tokens (Reset, Bestätigung,
  Einladung).
- Nutzer-Passwörter waren und bleiben bcrypt-gehasht; Klartext existiert nur im
  Request-Objekt und wird weder gespeichert noch geloggt noch exportiert.
- **Das SMTP-Passwort muss im Klartext liegen** – SMTP-AUTH überträgt es beim
  Anmelden, aus einem Hash ließe es sich nicht zurückgewinnen (beim Nutzer-Login
  wird dagegen nur *verglichen*). Der wirksame Schutz ist deshalb nicht
  Verstecken, sondern den Wert begrenzen: die Einstellungen empfehlen ein
  app-spezifisches Passwort bzw. ein eigenes Absender-Konto. Es wird über die
  API nie zurückgegeben (nur `has_password`) und nicht in die Backup-ZIP
  exportiert – dieselbe Linie wie beim MyŠkoda-API-Key.
- Die **Basis-Adresse für Links in Mails wird konfiguriert, nicht aus dem
  Request abgeleitet.** Der `Host`-Header kommt vom Client; wer ihn beim
  "Passwort vergessen"-POST fälscht, ließe dem Opfer sonst eine Mail mit einem
  Link auf seine eigene Domain zustellen (Host-Header-Poisoning). Außerdem gibt
  es bei geplanten Mails gar keinen Request.
- Reset- und Bestätigungslinks lösen **nichts per GET aus** – die Seiten zeigen
  ein Formular, gesetzt wird per POST. Mail-Scanner rufen Links beim Vorschauen
  automatisch ab und würden den Token sonst verbrauchen.

## [0.13.0] — 2026-09-08

### Fixed
- **Die Ladevorgangs-Tabelle musste am Rechner seitlich geschoben werden – bei
  jeder Fensterbreite.** Der Seiteninhalt ist auf 1100 px begrenzt (`.container`),
  die zwölf Spalten brauchten rund 1180 px; der `.tablewrap` scrollte also
  konstant um ~130 px, auch auf einem 1920-px-Bildschirm. Zwei Ursachen, zwei
  Gegenmaßnahmen:
  - Die Ladevorgangs-Seite darf bis 1500 px breit werden (`.container.wide`).
    Nur diese eine Seite – Dashboard und Einstellungen bleiben bei 1100 px,
    dort ist die volle Fensterbreite unangenehm zu lesen.
  - Die Aktionsspalte war mit den beschrifteten Knöpfen "Bearbeiten"/"Löschen"
    die breiteste Spalte der Tabelle (~200 px). Jetzt zwei quadratische
    Icon-Knöpfe (Stift/Papierkorb, ~76 px), Beschriftung als `title`/`aria-label`.

  Ergebnis: ab 1100 px Fensterbreite kein horizontaler Überlauf mehr (vorher
  128 px bei jeder Breite).

### Changed
- **Icon-Knöpfe in allen per JS gerenderten Tabellen** – Ladevorgänge,
  Fahrzeuge, Anbieter, Ladeorte, Benutzerverwaltung – sowie auf den
  Ladevorgangs-Karten der Handy-Ansicht. Inline-SVG statt Emoji
  (`static/ui.js`), weil Emoji je nach Plattform in Größe und Farbe
  auseinanderlaufen; `currentColor` lässt die Icons der Textfarbe des Knopfes
  folgen. Flächig gefärbt wären sie in einer langen Liste das auffälligste
  Element, deshalb nur Rahmen und Färbung beim Draufzeigen – dieselbe
  Zurückhaltung wie beim Löschen auf den Karten.
- **Die Einstellungen sind eine Übersichtsseite geworden.** Fahrzeuge,
  Ladeanbieter, Bekannte Ladeorte, Sprache und Benutzerverwaltung sind
  aufklappbare Abschnitte, die **Liste und Anlege-Formular gemeinsam**
  enthalten – vorher klappte nur das Formular, die Tabelle stand immer
  sichtbar darüber. Ein Zähler am Abschnittsnamen zeigt zugeklappt, wie viele
  Einträge drinstehen. "Bearbeiten" öffnet beide Ebenen, sonst scrollt es ins
  Leere.

  Messbar: Seitenhöhe am Rechner von 2136 px auf 604 px, auf dem Handy
  (375 px) von 2774 px auf 783 px.
- **Import, Backup und API-Einrichtung sind eigene Unterseiten**, erreichbar
  über Kacheln in den Einstellungen. "Backup" (`/backup`) fasst Daten-Backup,
  Backup-Import und das automatische WebDAV-Backup zusammen, "API & Debug"
  (`/api-debug`) die MyŠkoda-Konfiguration samt Debug-Protokoll. Die Pfade
  liegen bewusst auf oberster Ebene und **nicht** unter `/settings/...`: alle
  Links und `fetch()`-Aufrufe der App sind relativ, damit sie unter dem
  Home-Assistant-Ingress-Unterpfad genauso auflösen wie am Domain-Root – das
  funktioniert nur, solange jede Seite genau eine Ebene unter der Basis liegt.
- **Der Import ist aus der Hauptleiste verschwunden.** Er wird einmal beim
  Umstieg von Spritmonitor gebraucht und belegte dauerhaft einen von vier
  Plätzen. Jede Unterseite trägt oben einen Rückweg in die Einstellungen.

## [0.12.1] — 2026-09-06

### Fixed
- **Die Handy-Ansicht aus 0.12.0 kam beim Nutzer gar nicht an.** Der Menü-Knopf
  reagierte nicht, die Seiten-Links standen klein aneinandergereiht, die
  Ladevorgangs-Karten hatten keine Abgrenzung. Ursache war nicht das neue CSS,
  sondern dessen Auslieferung: `StaticFiles` setzt ETag und `Last-Modified`,
  aber **keinen `Cache-Control`-Header** – ohne den wenden Browser
  heuristisches Caching an und halten eine Datei ohne jede Rückfrage für
  frisch. Das neue HTML kam also an (`no-store` war dort schon gesetzt), die
  alte `style.css` blieb im Cache, und damit hatten `.navtoggle`, `.navlinks`
  und `.scard` schlicht keine Regeln.

  Zwei Ebenen dagegen: statische Dateien bekommen `Cache-Control: no-cache`
  (vor Benutzung rückfragen – dank ETag in aller Regel ein leeres 304, also
  praktisch dieselbe Ersparnis), und `style.css`/`filter.js` tragen die
  App-Version als `?v=`-Parameter. Ein Versionssprung ändert damit die Adresse
  und schlägt auch durch einen zwischengeschalteten Proxy-Cache durch.

### Changed
- **Das aufgeklappte Menü nutzt die volle Breite der Leiste**: jeder Eintrag
  ist eine eigene Zeile mit 44 px Höhe (übliche Mindestgröße für eine
  Fingerfläche) und eigener Trennlinie, statt eines kleinen Textlinks in einer
  Reihe. Der Menü-Knopf ist 44 × 44 px und färbt sich im geöffneten Zustand
  ein; der Logout-Link ist ein eigener Knopf statt Inline-Text.
- **Die Ladevorgangs-Karten heben sich deutlich ab.** Der Unterschied zwischen
  `--card` (#171e2e) und `--bg` (#0f1420) allein trug nicht – auf einem
  Handydisplay verschwammen beide zu einer Fläche. Jetzt: kräftigerer Rahmen,
  leichter Schatten und eine farbige linke Kante nach Lade-Art (blau AC,
  orange DC), die gleichzeitig trennt und codiert. `needs_review` bleibt
  unterscheidbar über eine schwache Flächenfärbung plus orange Kante.

## [0.12.0] — 2026-09-06

### Changed
- **Die Web-Oberfläche ist auf dem Handy benutzbar.** Bisher gab es keine
  einzige Media Query – alles war für den Desktop gebaut. Neu ab 720 px
  abwärts:
  - **Navigation:** Die Links liegen hinter einem Menü-Knopf und klappen unter
    der Leiste auf. Auf dem Desktop bleibt die Leiste unverändert (der
    Container nutzt `display: contents`, die Flexbox ist dieselbe wie vorher).
  - **Ladevorgänge:** Die zwölfspaltige Tabelle weicht Karten im selben Aufbau
    wie die Zeile in der iOS-App – Datum, Lade-Art und Ort links, kWh und Preis
    rechts, SoC und Kilometerstand darunter, Verbrauch mit Methoden-Symbol. Ein
    Tipp auf die Karte öffnet den Bearbeiten-Modus, Löschen ist ein
    zurückhaltender Knopf am Rand. Es liegt immer nur eine der beiden
    Darstellungen im DOM.
  - **Formulare:** Das Formular für einen neuen Ladevorgang ist auf dem Handy
    eingeklappt – ausgeklappt schob es die Liste um gut 1400 px nach unten. Ein
    Klick auf "Bearbeiten" klappt es selbstverständlich wieder auf.
  - **Dashboard:** Die Kennzahlen stehen zweispaltig statt untereinander.
- **Die Einstellungen sind kompakter – auf dem Handy wie am Desktop.** Die
  Anlege-Formulare für Fahrzeuge, Anbieter, Ladeorte und WebDAV-Backup klappen
  nur bei Bedarf auf (die bestehende Abschnittsüberschrift ist jetzt das
  `<summary>`), die langen Erklärtexte liegen unter "Hinweise". Die Seite ist
  dadurch am Handy von 4322 px auf 2568 px geschrumpft.
- **Das MyŠkoda-Debug-Protokoll steht in einem eigenen aufklappbaren
  Abschnitt** und wird erst beim Aufklappen geladen – zugeklappt spart das
  einen API-Aufruf bei jedem Öffnen der Einstellungen.

### Fixed
- Breite Tabellen (Ladeorte mit Koordinaten, das Debug-Protokoll) haben die
  ganze Seite seitlich aus dem Bild geschoben. Sie scrollen jetzt in einem
  eigenen Container; die Seite selbst bleibt an beiden Rändern stehen.

## [0.11.0] — 2026-09-06

### Changed
- **Der vom Abfrageintervall verschluckte Ladebeginn wird nachgetragen.** Die
  automatische Ladeerkennung über die MyŠkoda Public API bemerkte den
  Ladebeginn erst beim nächsten Abruf; beim DC-Schnellladen fehlte dadurch ein
  erheblicher Teil des Vorgangs. Zwei echte Vorgänge im Debug-Log wurden als
  30 %→77 % und 64 %→80 % erfasst, tatsächlich waren es 8 %→77 % und
  48 %→80 % — rund 17 bzw. 12 kWh, die in Energie, Kosten und
  Verbrauchsstatistik gefehlt haben.

  Als Startwert zählt jetzt der SoC des letzten Abrufs **vor** dem Einstecken.
  Das ist zulässig, weil Fahren den SoC senkt: solange nicht geladen wird, ist
  der SoC monoton fallend, dieser Wert kann also nie unter dem echten
  Startwert liegen. In beiden Fällen oben trifft er ihn exakt — beim zweiten
  sogar, obwohl zwischen den Abrufen noch 5 km gefahren wurden.

  Zwei Wächter verhindern, dass ein anderswo geladener Vorgang mitgezählt
  wird: der Abruf davor darf höchstens `backdate_max_gap_minutes` zurückliegen
  (Standard: das Doppelte des Leerlaufintervalls), und der Zuwachs muss bei der
  beobachteten Ladeleistung physikalisch möglich gewesen sein — letzteres
  setzt eine hinterlegte Akkukapazität am Fahrzeug voraus.

  Die Startzeit wird aus derselben Rechnung mit vorgezogen, sonst würde die
  aus Energie und Dauer abgeleitete Durchschnittsleistung unphysikalisch.

  Abschaltbar in den Einstellungen ("Ladebeginn auf den letzten Abruf davor
  zurückdatieren"). Die Rohwerte beider Abrufe stehen weiterhin in der Notiz
  des Ladevorgangs, die angewandte Korrektur ebenfalls — dort und als
  `session_backdated`-Zeile im Debug-Protokoll.

## [0.10.3] — 2026-09-01

### Changed
- **Automatisches API-Polling ist jetzt ein Schalter (AN/AUS) neben der
  Abschnittsüberschrift**, statt einer Checkbox zwischen zehn weiteren
  Formularfeldern. Dort wurde sie leicht übersehen – mit der Folge, dass
  ausschließlich die von Hand ausgelösten Abfragen liefen und die
  automatische Ladeerkennung stillschweigend nichts tat. Der Schalter
  speichert sofort, statt auf "Speichern" zu warten.

### Fixed
- Die Datumsspalte der Ladevorgangs-Tabelle bricht nicht mehr auf mehrere
  Zeilen um. In der englischen Oberfläche ist die Überschrift ("Date") kürzer
  als der Inhalt ("Sep 1, 2026, 5:56 PM"), und an der Überschrift hat sich die
  automatische Spaltenbreite orientiert.

## [0.10.2] — 2026-08-31

### Fixed
- MyŠkoda-Einstellungen: "Verbindung testen" und "Jetzt abfragen" lasen nur
  die zuletzt gespeicherte Konfiguration aus der Datenbank, nicht die gerade
  im Formular eingetragenen Werte. Da beide Buttons in der Reihenfolge vor
  "Speichern" stehen, führte das beim erstmaligen Einrichten leicht zu
  "Bitte zuerst API-Key und FIN eintragen und speichern", obwohl beide Felder
  ausgefüllt waren. Beide Buttons speichern die aktuellen Werte jetzt
  automatisch mit.

## [0.10.1] — 2026-08-31

### Fixed
- **Backup-Import in ein zweites Konto derselben Instanz übersprang restlos
  alles** (`0 importiert, 46 übersprungen`). Die Prüfung auf bereits
  vorhandene Datensätze lief über alle Nutzer hinweg statt nur über die
  eigenen – die UUIDs aus der ZIP existierten bereits, nur eben beim
  exportierenden Konto. Der importierende Nutzer bekommt jetzt eigene Kopien
  mit neu vergebenen IDs; die Fremdschlüssel werden dabei mitgezogen.
- Der Restore auf einen frischen Server behält die Original-IDs unverändert
  bei, und ein mehrfach ausgeführter Import legt weiterhin nichts doppelt an.
- Bereits vorhandene Datensätze werden zusätzlich an ihren Fachdaten erkannt
  (Fahrzeug an der External ID, Anbieter am Namen, Ladeort an Name +
  Koordinaten, Ladevorgang an Fahrzeug + Startzeit). Dadurch führt eine ZIP
  von einem *anderen* Server gleiche Einträge zusammen, statt sie zu
  duplizieren – und bricht nicht mehr mit HTTP 500 ab, wenn dort ein Fahrzeug
  mit derselben External ID existiert.

## [0.10.0] — 2026-08-31

### Added
- Automatische Ladeerkennung über die **MyŠkoda Public API**: neue Sektion in
  den Einstellungen, in der pro Fahrzeug ein API-Key (aus der MyŠkoda-App,
  [go.skoda.eu/api-keys](https://go.skoda.eu/api-keys)) und die FIN hinterlegt
  werden. Der Server fragt das Fahrzeug dann selbst ab und legt erkannte
  Ladevorgänge an - ohne Home Assistant.
- Läuft **parallel** zum bisherigen Home-Assistant-Push, ersetzt ihn nicht.
  Pro Fahrzeug sollte nur einer der beiden Wege aktiv sein, sonst entstehen
  doppelte Ladevorgänge (die Quellen erkennen sich gegenseitig nicht).
- Adaptives Abfrageintervall (Standard 20 min im Leerlauf, 5 min während eines
  Ladevorgangs) inklusive Auswertung der `RateLimit-*`-Header - bleibt mit
  Reserve unter dem Limit der API von 20 Anfragen pro Stunde und API-Key.
  Restkontingent und Ablaufdatum des Keys werden in der Web-UI angezeigt.
- Nacherkennung verpasster Ladevorgänge über einen SoC-Sprung, falls das
  Fahrzeug zwischen zwei Abfragen geschlafen hat (Schwelle konfigurierbar).
- Diagnose-Notiz an jedem automatisch erkannten Vorgang mit den Messwerten
  vor und nach dem Einstecken, maximaler Ladeleistung und Anzahl Abfragen.
- Debug-Protokoll pro Fahrzeug mit "Verbindung testen"- und "Jetzt
  abfragen"-Buttons, gespeicherten Rohantworten der API und JSON-Download.

### Changed
- Die Backup-ZIP enthält weiterhin **keine** Zugangsdaten; der neue
  MyŠkoda-API-Key und das WebDAV-Passwort sind dort ausdrücklich
  ausgenommen (steht jetzt auch in der README innerhalb der ZIP).

## [0.9.1] — 2026-08-25

### Fixed
- Web-UI funktioniert jetzt auch über den Home-Assistant-Ingress-
  Sidebar-Button: Templates/Redirects nutzen relative statt absolute
  Pfade – vorher führte ein Login-Redirect außerhalb des Ingress-Bereichs
  auf eine falsche URL (404).
- HTML-Seiten senden `Cache-Control: no-store`, damit Browser sie nicht
  mehr zwischenspeichern – verhindert, dass nach einem Update/Rebuild
  eine veraltete Seite angezeigt wird, bis der Browser-Cache manuell
  geleert wird.

### Docs
- README (Add-on- und Server-Repo): neuer Abschnitt zu Ingress vs.
  Direktport, warum beides nur lokal funktioniert, und wie externer
  Zugriff (VPN oder eigener Reverse-Proxy-Vhost) eingerichtet wird.

## [0.9.0] — 2026-08-25

### Added
- Automatisches WebDAV-Backup: neue Sektion in den Einstellungen, lädt die
  Backup-ZIP in konfigurierbarer Häufigkeit (täglich/wöchentlich/monatlich)
  automatisch auf einen WebDAV-Server hoch (z.B. Nextcloud).
- Aufbewahrungsfrist in Tagen konfigurierbar - selbst hochgeladene, ältere
  Backups werden automatisch wieder entfernt.
- "Jetzt sichern"-Button für einen sofortigen Lauf inkl. Erfolg/Fehler-Anzeige
  - dient gleichzeitig als Verbindungstest.
- Läuft im Hintergrund (alle 15 Minuten geprüft), kein Cron oder externer
  Scheduler nötig.

## [0.8.2] — 2026-08-24

### Added
- Ladevorgänge manuell erfassen oder automatisch per Home-Assistant-Automation
  pushen lassen.
- Verbrauchsberechnung (kWh/100km) über eine priorisierte Fallback-Kette,
  inkl. Vollladungs-Intervallen als Goldstandard.
- Spritmonitor-CSV-Import, vollständiger Backup-Export/-Import als ZIP,
  Mehrbenutzerfähigkeit mit isolierten Datensätzen.
- Deployment als Unraid-Community-Applications-Container, Home-Assistant-
  Add-on, einzelner Docker-Container oder Docker-Compose-Stack.
- Login-Cookie funktioniert jetzt auch bei direktem HTTP-Zugriff (z.B.
  Unraid-CA-Standardfall `http://<ip>:8111`), nicht mehr nur hinter
  HTTPS-Reverse-Proxy.

### Fixed
- Versionsanzeige im Header korrigiert (zeigte in v0.8.1 fälschlich v1.0.0)
  und CI-Check ergänzt, der einen Tag-Release ablehnt, falls Git-Tag und
  In-App-Version auseinanderlaufen.
