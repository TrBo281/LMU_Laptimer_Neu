# LMU Laptimer Neu

Neustart der App von Grund auf. Version 0.5.0 enthält:

- **Bridge:** liest die LMU-Shared-Memory (`LMU_Data`), zeichnet Sessions und
  Runden auf und serviert ein Dashboard mit Rundenzeit-Auswertung,
  Telemetrie-Vergleich (Gas- und Brems-Graphen), Debrief, Karriere und
  Excel-Export.
- **App:** Dashboard im gofast.gg-Design mit Pill-Navigation und den Tabs Live,
  Rundenzeit, Telemetrie, Strategie sowie Session & Excel (Tabs
  brechen bei schmalen Bildschirmen in weitere Zeilen um). Dazu die Pairing-Seite (URL,
  Token, QR-Code anzeigen und scannen, Bridge im WLAN suchen, Verbindung
  testen), erreichbar über die Verbindungs-Anzeige oben rechts.
- **Dashboard im Browser:** dieselben Tabs plus **Debrief** und **Karriere**,
  Reifenprognose im Tab Strategie sowie Restzeit und Abstand im Tab Live.
- **Ingenieur mit Stimme:** direkt im Tab **Live** steuerbar (App und
  Dashboard), mit den Modi **Renningenieur** und **Coach**. Es gibt nur
  Sprachausgaben, keine Textmeldungen. Die App und das Dashboard sprechen die
  Ansagen auf dem Gerät aus (Deutsch, offline). Optional spricht die Bridge
  selbst am PC (PC-Stimme, auch ohne offene App und ohne Dashboard).

Die alte Version 1.3.0 liegt unverändert im bisherigen Projektordner.

## Start

Am einfachsten per Doppelklick im Ordner `bridge`:

- `Bridge starten.bat` – startet die Bridge für echte LMU-Fahrten.
- `Demo starten.bat` – startet die Bridge mit einer erfundenen Demo-Fahrt.

Ein Konsolenfenster öffnet sich und zeigt URL, Pairing-Link, Token und
Datenordner. Nach etwa 3 Sekunden öffnet sich das Dashboard im Browser.
Zum Beenden im Fenster `Strg+C` drücken oder das Fenster schließen.

Beim ersten Start fragt Windows evtl. nach der Firewall-Freigabe. Für die
Android-App im WLAN muss sie erlaubt werden. Für das Dashboard am PC reicht
`127.0.0.1`.

Manuell:

```text
cd bridge
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

Dashboard: <http://127.0.0.1:8756/dashboard>  
Pairing-Seite: <http://127.0.0.1:8756/pair>

Ohne LMU testen (erzeugt eine Demo-Fahrt):

```text
.venv\Scripts\python.exe run.py --demo
```

LMU muss nicht vor der Bridge gestartet sein. Die Bridge verbindet sich, sobald
LMU läuft und die Strecke geladen ist. Währenddessen zeigt `/health`
`connected: false`.

## Dashboard

Dunkles Design im Stil von gofast.gg: schwarzer Hintergrund, Mintgrün
`#27e88d` mit Glow, schwebende Pill-Navigation, dunkle Karten mit feinen
Rändern und runden Pill-Buttons. Schriften: „Funnel Display“ und „Satoshi“,
ersatzweise Windows-Systemschriften. Inspiration: Mulsanne, Coach Dave Delta,
Track Titan, LMU Trace, LMU Pitwall, Pitlane HQ, TinyPedal, SimHub, CrewChief,
RaceLab, Second Monitor, Popometer, Garage 61 und gofast.gg.

Die Tabs sind in Gruppen aufgeteilt, getrennt durch einen kurzen Strich:
**Fahren** (Live, Strategie), **Analyse** (Rundenzeit,
Telemetrie, Debrief, Karriere) und **Daten** (Session).

- **Live:** Live-Timing aus dem neuesten Frame: Speed, Gang, RPM, Pedale,
  Delta, letzte/beste Runde, Sektoren, Kraftstoff, virtuelle Energie, Wetter,
  Elektronik, Reifen (4 Räder), Restzeit der Session, Abstand zum Vordermann
  und zum Hintermann sowie Timing-Turm. Dazu die Steuerung des Ingenieurs:
  Modus (Renningenieur / Coach), Ansage-Stufe (Aus, Leise, Normal,
  Gesprächig), Stimme AN/AUS, PC-Stimme und Funkcheck (siehe Abschnitt
  „Ingenieur: Renningenieur und Coach“).
- **Rundenzeit:** Bestzeit, theoretische Bestzeit, Durchschnitt, Konstanz,
  Rundenzeiten-Verlauf und alle Runden mit Sektoren. Zeile anklicken öffnet
  die Runde in der Telemetrie.
- **Telemetrie:** zwei Runden vergleichen. Streckenkarte mit Cursor-Sync,
  Graphen für Geschwindigkeit, Delta, Gas und Bremse sowie Lenkung über der
  Strecke. Dazu Segmente und Bremszonen mit Zeitverlust; Klick auf Segment
  oder Zone zoomt die Graphen. Ältere Sessions ohne Reifen- und Positionsdaten
  zeigen statt Karte und Reifen einen Hinweis.
- **Debrief:** Rennanalyse der gewählten Session: Bestzeit, Potenzial,
  Rennrhythmus, Konstanz, Reifenprognose und Verbrauch als Kennzahlen.
  Dazu die drei größten Baustellen (Streckenabschnitt mit Zeitverlust und
  Tipp, z. B. später bremsen oder früher ans Gas), der stärkste Abschnitt,
  eine farbig markierte Streckenkarte (Klick auf eine Baustelle markiert den
  Abschnitt), eine Sektor-Matrix (grün = Sektor-Bestwert) und ein Diagramm
  der Rundenzeiten mit 3-Runden-Schnitt. Ein automatischer Rennbericht fasst
  die Ergebnisse in Sätzen zusammen. Zeile anklicken öffnet die Runde in der
  Telemetrie.
- **Karriere:** Fahrerprofil über alle Sessions: schnellste Runde, Sessions,
  Runden, Fahrzeit, Distanz und Anzahl der Bestzeiten. Bestzeiten je Strecke
  und Auto mit Potenzial und Debrief-Button, Formkurve (Bestzeit je Session
  mit PB-Linie), meistgenutzte Autos und Strecken sowie Session-Verlauf mit
  Abstand zur persönlichen Bestzeit. Zeile anklicken öffnet die Session im
  Debrief.
- **Strategie:** Kraftstoffverbrauch, Reichweite, Stint-Planer mit Ziel-Runden
  und VE-Hinweis (PUSH / ON TARGET / LIFT), Reifenanalyse pro Runde
  (Temperaturen, Druck, Verschleiß, Bremsen) sowie Reifenprognose (Verschleiß
  je Runde und geschätzte Runden bis 80 % Verschleiß; lineare Schätzung).
- **Session:** Session-Überblick und automatische Excel-Dateien. Pro
  Strecke gibt es eine Datei (`LMU_<Strecke>.xlsx`), pro Auto ein Tabellenblatt
  mit allen Runden, Datum, Grip und Nässe. Die Bridge schreibt jede neue Runde
  und jede neue Session auf der gleichen Strecke automatisch in dieselbe Datei.
  Der Ordner ist standardmäßig `bridge/data/excel`. Mit „Ordner wählen“ im Tab
  wählst du einen anderen Ordner; die Bridge merkt sich den Ort in
  `settings.json` neben den Sessions. Der Tab zeigt, ob der letzte
  Schreibvorgang geklappt hat, und warnt, wenn die Datei gesperrt ist
  (z. B. weil sie in Excel geöffnet ist).

Die Bridge speichert Session-Dateien unter `bridge/data/sessions`. Demo-Fahrten
(`--demo`) landen getrennt davon unter `bridge/data/demo/sessions` und
erscheinen nicht zwischen echten LMU-Sessions.

## Recherche: Inspiration

Vorbilder aus der LMU-Szene: MoTeC i2 Pro, Coach Dave Delta, Track Titan, LMU
Trace, LMU Pitwall, Pitlane HQ, TinyPedal, SimHub, CrewChief, RaceLab, Second
Monitor und Popometer; gofast.gg dient als Layout-Vorbild.

Diese Programme bieten meist Live-Timing, Runden- und Sektorauswertung,
Telemetrie-Vergleich mit Streckenkarte, Reifen- und Bremsenanalyse,
Kraftstoff- und Stint-Planung, Setup-Vergleich, Alarme und Rennberichte. Aus
der Team-Praxis kommen Debriefings mit klaren Baustellen, Fahrer- und
Setup-Vergleiche, Gegnerüberwachung, Boxenfenster, Reifenabbau-Prognosen und
Wetterbeobachtung dazu.

Daraus entstanden in Version 0.4.0 der Tab **Debrief** (Zeitverluste je
Abschnitt mit Tipp, Streckenkarte, Sektor-Matrix, Rennbericht), der Tab
**Karriere** (Bestzeiten, Formkurve, Session-Verlauf), die **Reifenprognose**
sowie **Restzeit und Abstand** im Tab Live.

## Ingenieur: Renningenieur und Coach

Der Ingenieur wird direkt im Tab **Live** gesteuert (App und Dashboard):
Modus, Ansage-Stufe, Stimme AN/AUS, PC-Stimme und Funkcheck. Einen eigenen
Tab Ingenieur gibt es nicht mehr. Der Ingenieur wertet die Live-Daten der
Bridge aus und gibt nur kurze Sprachansagen aus – keine Funksprüche oder ein
Protokoll als Text.

Es gibt zwei Modi:

- **Renningenieur** (Standard): meldet in Rennsessions Gegner und Position,
  Abstand nach vorn und hinten, Rundenzeiten (erste Runde, neue Bestzeit,
  langsamere Runde, ungültige Runde) und Flaggen (gelb, blau, wieder frei).
  Dazu berechnet er live den Kraftstoff und die Boxenstopps: wie viele
  Runden noch zu fahren sind, wie viel Liter dafür nötig sind, wie viel Liter
  jetzt im Tank sind, wie viel Liter fehlen und wie viel Sprit pro Runde zu
  sparen ist. Daraus ergibt sich das Boxenstopp-Fenster („Box in 2 Runden“,
  „Box in 1 Runde“, „Jetzt in die Box!“). Reicht der Kraftstoff bis zum Ziel,
  sagt er das einmal („Kraftstoff reicht bis zum Ziel“). Die Berechnung läuft
  in Rennen mit Zeitlimit (LMU liefert die Restzeit); bei reinen
  Rundenzahl-Rennen bleibt sie aus. In der Boxengasse meldet er Ein- und
  Ausfahrt und beim Stopp die zu tankende Menge. In Trainings- und
  Qualifying-Sessions nennt er nur die Rundenzeiten, Flaggen, die Boxengasse
  und die Warnungen bei knappem Tank und knapper virtueller Energie.
- **Coach** (Fahrentipps): Rundenzeiten mit Sektor-Tipp (welcher Sektor am
  meisten kostet), Sektor-Deltas (Vorsprung / Rückstand), Reifen zu heiß,
  Bremsen zu heiß, Reifen noch kalt, Konstanz (bei Stufe Gesprächig) und
  Hinweis beim Verlassen der Box (bei Stufe Gesprächig).

Flaggen, die Warnung „Kraftstoff fast leer“ und „Virtuelle Energie fast
leer“ bleiben als Sicherheitshinweise in beiden Modi aktiv.

Die Ansage-Stufe wird in der Bridge gespeichert (`settings.json`, wie auch
der Modus): **Aus**, **Leise** (nur Wichtiges), **Normal** (Standard) und
**Gesprächig** (mehr Hinweise).

Gesprochen wird auf dem Gerät selbst, ohne Cloud und ohne Zusatzpaket: die
Android-App nutzt die Android-Sprachausgabe (Deutsch), das Dashboard die
Sprachausgabe des Browsers. Die Stimme lässt sich im Tab **Live** ein- und
ausschalten; mit **Funkcheck** testet man sie. Auf dem Handy muss eine
deutsche Sprachausgabe installiert sein (meist vorhanden, sonst in den
Android-Einstellungen unter Text-to-Speech nachladen). Der Browser spricht
erst, nachdem man einmal auf die Seite geklickt hat. Die App hält das Display
an, solange sie im Vordergrund ist. Ohne PC-Stimme muss die App geöffnet
sein (beliebiger Tab) oder das Dashboard im Tab **Live** laufen; sonst
sammelt die Bridge die Meldungen nur kurz für die Clients.

**PC-Stimme:** Im Tab **Live** (Dashboard und App) lässt sich die PC-Stimme
einschalten. Dann spricht die Bridge selbst über die Windows-Sprachausgabe,
auch wenn weder App noch Dashboard geöffnet sind. Die Einstellung bleibt in
`settings.json` gespeichert. Solange die PC-Stimme an ist, sprechen App und
Dashboard die Ansagen nicht mit. Die Windows-Sprachausgabe arbeitet offline;
auf deutschem Windows ist eine deutsche Stimme vorhanden (z. B. Microsoft
Hedda).

Die API der Bridge: `GET /api/coach?after=<seq>` liefert Zustand, Modus,
Stufe, Live-Prognose, Kraftstoff-Strategie und neue Sprachansagen (ohne
Textausgaben), `POST /api/coach/settings?level=...` setzt die Stufe,
`POST /api/coach/mode?mode=race|coach` wechselt den Modus,
`POST /api/coach/voice?enabled=true|false` schaltet die PC-Stimme,
`POST /api/coach/test` erzeugt einen Funkcheck. Dazu kommen
`GET /api/debrief/session/<id>` für den Debrief und `GET /api/career` für die
Karriere-Übersicht.

## Neue Ideen als Plugin

Jede Dashboard-Funktion ist ein Plugin:

1. `lmu_bridge/plugins/<name>.py` mit `PLUGIN` und `setup(app, ctx)` anlegen
   (Routen über `ctx.auth` schützen). `PLUGIN.group` ordnet den Tab einer
   Gruppe zu (`drive`, `analysis`, `data`); die Reihenfolge in `load_plugins()`
   bestimmt die Reihenfolge der Tabs.
2. `lmu_bridge/web/plugins/<name>.js` mit
   `Dashboard.register({id, mount(el, ctx)})` anlegen.
3. Das Plugin in `load_plugins()` in `lmu_bridge/plugins/__init__.py` eintragen.

## Prüfen

```text
cd bridge
.venv\Scripts\python.exe -m pytest tests -q

cd ..\android
.\gradlew.bat :app:assembleDebug
```

Ohne LMU zeigt `/health` `connected: false` und den Grund. Auf dem Rig liest
der Reader die echten Werte.

## Release-APK bauen

Die Release-APK wird mit dem Schlüssel unter `android/keystore` signiert
(`lmulaptimer-release.jks`, Passwörter in `keystore.properties`).

```text
cd android
.\gradlew.bat :app:assembleRelease
```

Die Datei liegt danach unter
`android/app/build/outputs/apk/release/app-release.apk`. Schlüssel und
Passwörter gut aufbewahren: Nur mit demselben Schlüssel lassen sich spätere
Versionen als Update über die installierte App legen. Der Ordner
`android/keystore` steht in `.gitignore` und gehört nicht in ein Repository.
