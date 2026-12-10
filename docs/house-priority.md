# Wohnhausvorrang vor Pool-Komfortheizung

Stand: 2026-11-22. Freischaltung mit `pool.hausvorrang: true`; ohne diese
Einstellung bleibt die bisherige Regelung unveraendert. Fuer den Betrieb mit
einer Waermepumpe eingerichtet; vor Inbetriebnahme einer zweiten Quelle neu
bewerten, nicht allein anhand einer virtuellen Quellenfreigabe abschalten.

## Entscheidung

- Aktive und freigegebene Hauskreise `fbh_eg` und `hk_backup` auswerten.
- Raumdaten aus der vorhandenen validierten `PlantTelemetry`: EG-Reglerausgang,
  OG-Ventilstellung, Soll-/Isttemperaturen; keine neuen HA-Schreibautomationen.
- Nur anfordernde Raeume mit Soll > 10 C zaehlen als Komfortbedarf.
- Raumabweichungen sind nur Diagnose, keine eigenstaendige Leistungssperre.
- Vorlaufdefizit > 3 K bei relevantem Raumabruf bestaetigt fehlende Versorgung
  nach 120 s. Startzustand ist gesperrt.
- Freigabe nach 60 s durchgehend Vorlaufdefizit <= 1 K in allen
  anfordernden Hauskreisen. Zeitluecken > 30 s starten die Bewertung neu.
- Nutzerkorrektur am 22.11.: urspruengliche 600 s waren zu traege und wurden
  auf 60 s verkuerzt. Die 120-s-Bestaetigung bei >3 K bleibt erhalten.
  Zwischen 1 und 3 K bleibt eine bereits erfolgte Freigabe bestehen.
- Schlafzimmer: Der bestaetigte offene Kontakt
  `binary_sensor.schlafzimmer_fenster_rechts_fenster` schliesst den Raum direkt
  vom Komfortbedarf aus, unabhaengig von einer verspaeteten Sollwertzustellung.
  Unbekannter Kontakt ist keine Freigabe; er wird als fehlendes Hausdatum
  behandelt. Geschlossen stellt den Raumabruf ohne Sollwertaenderung wieder her.
- Fehlende/veraltete Haus-Telemetrie sperrt Pool-Komfort sofort. Individuelle
  Messwertfrische wird durch PlantTelemetry geprueft; fehlende Daten sind kein
  Nachweis fuer ausreichende Hausversorgung.

## Pool und Sicherheit

Im Pool-Modus Auto wird der Komfort-PI waehrend der Sperre zurueckgesetzt.
Beide bisherigen Pool-Waermeanforderungspfade werden gesperrt. Gespeicherte
Pool-Sollwerte, Raum-Sollwerte und Zeitplaene bleiben unveraendert.

Bei Poolwasser ODER WT-Ausgang <= 7 C wird nur Frostwaerme mit einem
WT-Soll von 15 C angefordert. Beide Messstellen muessen mindestens 180 s
durchgehend >= 10 C sein, bevor die Frostanforderung endet.

DO02 bleibt der physische Pool-Ladepumpenausgang, DO12/DO13 bleiben Auf/Zu.
Die Ventilreferenzfahrt, gegenseitige Verriegelung, Druckfreigabe, Failsafe,
Messwertsperren und Hand-Aus bleiben erhalten. Kein Eingriff in DO23/SUNEX-
Frostschutz oder die Pool-Filterpumpen-Steckdose. Ein globaler Failsafe oder
ungueltige Frostsensoren sperren weiterhin die Ausgabe; eine Waermeanforderung
ist kein Nachweis fuer tatsaechlichen Durchfluss oder garantierte Frostfreiheit.
Die Sensorpositionen erfassen nicht jede exponierte Rohrstelle.

Der uebergeordnete Komfortvorrang gilt fuer Auto; explizite Modi Hand/Aus
werden nicht umgestellt. DO02-Hand-Ein kann eine gesperrte automatische
Pool-Komfortanforderung nicht uebersteuern.

### Eigene Betriebsart Frostschutz (lokal vorbereitet, nicht aktiviert)

Der Modus verwendet dieselbe Frostschwelle und Hysterese, jedoch nie die
Komfortanforderung oder den alten zweiten Waermepfad. Das 15-C-Ziel gilt
nur mit gueltigen Messwerten, aktiver Poolheizungsfreigabe, geeignetem
Ventilpfad und intaktem Druck-/Failsafe-Schutz. Aus sperrt beide
Waermeanforderungspfade der eingerichteten Poolheizung. Auto und Hand
bleiben unveraendert. Die Betriebsarten greifen nicht auf die separate
Filterpumpen-Steckdose zu. Im eingewinterten Zustand nichts einschalten.

## Diagnose und Rollout

MQTT: `heizung/pool/hausvorrang/state`, mit diagnostischen `room_deficits`,
Ist-/Soll-/Differenz je Heizkreis in `circuits`, Sperrgruenden,
Erholungsrestzeit, Frostanforderung und Sensorfehler. HA Discovery stellt
entsprechende Statusentitaeten bereit; Status verfaellt nach 30 s.
`priority_basis: heizkreis_vorlauf` kennzeichnet die aktuelle Entscheidung.
`rooms.og_schlafzimmer.ignored: fenster_offen` zeigt den direkten Ausschluss.
Die vorhandene HA-Telemetrie erhaelt nur den zusaetzlichen numerischen Kontakt
`og_schlafzimmer_fenster_offen` (0/1, sonst null). Bestehende Messwerte bleiben
unveraendert; ein unveraenderter Kontakt ist nicht allein wegen seines Alters
ungueltig, eine alte/fehlende Telemetrie-Nachricht hingegen schon.

Nur den schmalen Patch auf dem gesicherten Live-Quellstand ausrollen, nicht
unverwandte lokale Aenderungen mitkopieren. Isolierte Tests mit Live-Modulen,
SHA-256-Vergleich vor Aktivierung und private Sicherung von Quelltext,
settings.yaml und Betriebszustaenden. Erst nach bestandenen Tests und
Neustartfreigabe den Heizungsdienst neu starten. DO02 erst nach Live-Pruefung
von Hand-Aus nach Auto setzen. Natuerliche Erholung nicht durch einen
erzwungenen Aufheiz-/Abkuehltest ersetzen.

Rueckfall fuer die Korrektur vom 22.11.: nur gesicherte
`src/heizung/lib/house_priority.py` und `src/heizung/lib/plant_observer.py`
wiederherstellen und den Heizungsdienst kontrolliert neu starten. Bei Ruecknahme
des zusaetzlichen Kontakts anschliessend nur die gesicherte HA-Telemetrieautomation
zuruecksetzen; keine anderen Automationen ersetzen. Dabei keine
aktuellen Sollwerte oder Nutzer-Handschaltungen durch alte State-Dateien
ueberschreiben. Main und settings.yaml wurden bei dieser Korrektur nicht geaendert.
