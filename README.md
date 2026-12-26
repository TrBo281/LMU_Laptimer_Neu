# LMU Laptimer Neu

Neustart der App von Grund auf. Version 0.1.0 enthält:

- **Bridge:** liest die LMU-Shared-Memory (`LMU_Data`), zeichnet Sessions und
  Runden auf und serviert ein Dashboard mit Rundenzeit-Auswertung,
  Telemetrie-Vergleich (Gas- und Brems-Graphen) und Excel-Export.
- **App:** Dashboard im gofast.gg-Design mit Pill-Navigation und den Tabs Live,
  Rundenzeit, Telemetrie, Strategie sowie Session & Excel (Tabs brechen bei
  schmalen Bildschirmen in weitere Zeilen um). Dazu die Pairing-Seite (URL,
  Token, QR-Code anzeigen und scannen, Bridge im WLAN suchen, Verbindung
  testen), erreichbar über die Verbindungs-Anzeige oben rechts.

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
ersatzweise Windows-Systemschriften. Inspiration: Mulsanne, Pitlane HQ,
LMU Pitwall, LMU Trace, Garage 61 und gofast.gg.

- **Live:** Live-Timing aus dem neuesten Frame: Speed, Gang, RPM, Pedale,
  Delta, letzte/beste Runde, Sektoren, Kraftstoff, virtuelle Energie, Wetter,
  Elektronik, Reifen (4 Räder) und Timing-Turm.
- **Rundenzeit:** Bestzeit, theoretische Bestzeit, Durchschnitt, Konstanz,
  Rundenzeiten-Verlauf und alle Runden mit Sektoren. Zeile anklicken öffnet
  die Runde in der Telemetrie.
- **Telemetrie:** zwei Runden vergleichen. Streckenkarte mit Cursor-Sync,
  Graphen für Geschwindigkeit, Delta, Gas und Bremse sowie Lenkung über der
  Strecke. Dazu Segmente und Bremszonen mit Zeitverlust; Klick auf Segment
  oder Zone zoomt die Graphen. Ältere Sessions ohne Reifen- und Positionsdaten
  zeigen statt Karte und Reifen einen Hinweis.
- **Strategie:** Kraftstoffverbrauch, Reichweite, Stint-Planer mit Ziel-Runden
  und VE-Hinweis (PUSH / ON TARGET / LIFT) sowie Reifenanalyse pro Runde
  (Temperaturen, Druck, Verschleiß, Bremsen).
- **Session & Excel:** Session-Überblick und automatische Excel-Dateien. Pro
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

## Neue Ideen als Plugin

Jede Dashboard-Funktion ist ein Plugin:

1. `lmu_bridge/plugins/<name>.py` mit `PLUGIN` und `setup(app, ctx)` anlegen
   (Routen über `ctx.auth` schützen).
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
