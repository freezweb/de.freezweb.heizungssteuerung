# Hydraulik-Gesamtplanung

## Physischer Umbau und Pool-Ladeweg, 13.11.2026

Laut Nutzer ist die Oelheizung jetzt wassertechnisch ausgebaut. Der bisherige
Wasserdruckkontakt bleibt Teil der Gesamtanlage und wird nicht mit entfernt
(DI12 / I_12, NC_SAFE_HIGH). SUNEX versorgt den gemeinsamen Waermekreis.
Der Poolspeicher wird wieder ueber die vorhandene Brauchwasser-Ladepumpe
DO02 / pumpe_bw_lade bedient. Der angekuendigte Ventilantrieb ist noch nicht
installiert; die zukuenftige eigenstaendige Pool-Mischergruppe bleibt gesperrt.

Der vorhandene Speicher-PI-Regler ist freigegeben und die Ladepumpe nach
Ruecklesen der Automatik-Anforderung auf Auto zurueckgestellt. Poolziel
36.5 Grad C unveraendert, Speichermaximum 45 Grad C, Quellenreserve 5 K.
SUNEX-Heizsoll 50 Grad C unveraendert. Siehe `pool-speicher-kaskade.md`
und `NEXUS.md` fuer die Trennung zwischen Pumpenregelung und Bus-Sollwert.
Prozessabbild und Statusmeldungen sind kein hydraulischer Durchflussnachweis.

## Laufende Bestandsanlage: Regelkette ab 21.10.2026

Die unten beschriebene Ausbauplanung ist **kein Nachweis**, dass alle dort
aufgeführten Pumpen, Ventile oder Messstellen bereits installiert sind.
Für die laufende Anlage gilt folgende Zuständigkeit:

1. Raumregler erzeugen den Bedarf: vier HA-PID-Regler im EG, sechs interne
   Shelly-Regler im OG. Raum-Sollwerte bleiben dort; kein zusätzlicher Regler
   schreibt parallel auf dieselben Raumventile.
2. Die bestehende HA-Sammelanforderung führt die Räume je Heizkreis zusammen.
   Der zuvor fehlende Sauna-Antrieb ist jetzt enthalten. Dessen Leistung ist
   nicht bemessen; die kW-Summe der fünf anderen OG-Heizkörper ist bei aktiver
   Sauna ausdrücklich unvollständig und weiterhin nur eine Schätzung.
3. Die raumgeführte Kaskade ersetzt die reine Heizkurve als Vorlaufvorgabe:
   Raumabweichung und Ventilauslastung führen langsam den Heizkreis-Sollwert,
   der bestehende RevPi-Mischerregler folgt. Siehe `heizkreis-heizkurven.md`.
   Der Hauptregler koordiniert weiterhin die Wärmequellen. Der höchste Raum-Sollwert ist
   nicht unmittelbar als Vorlauf-Sollwert geeignet. Alle Räume dauerhaft zu
   öffnen ist keine Ersatzmaßnahme für fehlenden oder unbekannten Durchfluss.
4. Der Keller-Relaispfad erhält die bereits durch Hand/Auto aufgelösten
   Analogausgänge. Ein späteres Überlagern durch rohe Automatikwerte ist
   entfernt. Damit ist die Befehlspriorität eindeutig; das beweist weder die
   mechanische Endlage noch den hydraulischen Durchfluss eines Mischers.

### Keller-Mischer: Endlagenreferenz ab 2026-11-09

FBH EG und HK Backup verwenden zeitlich geschaetzte Stellungen, keine
Positionsrueckmeldung. Der fruehere Treiber stoppte auch bei Soll100 innerhalb
der1%-Toleranz (beobachtet99.1/99.6), ohne Endlagenreferenz. Eine Handfahrt
des Nutzers zeigte eine deutlich groessere reale Oeffnung als die Schaetzung.

- `keller_relais.groups.<name>.endstop_reference_enabled: true` aktiviert
  die neue Referenz fuer diese zwei Gruppen; Klima OG bleibt unveraendert.
- `opening_reference_pct: 95`: Soll95..100 bedeutet ganz AUF. Die volle,
  vom Nutzer gemessene Laufzeit120s wird unabhaengig vom geschaetzten Weg
  gefahren. Kein Zurueckpendeln auf97%, solange Soll in95..100 bleibt.
- Unter95% normale Positionsregelung; Soll0 bekommt eine volle ZU-Referenz.
- Nach Bewegung aus der Endlage, Handfahrt, Laufzeitaenderung,
  Kommunikationsfehler oder Neustart ist die Referenz wieder unbekannt.
  Bei dauerhaftem Endlagen-Soll erneute Referenz nach86400s.
- Ein geaenderter Sollwert unterbricht die Referenz; Relais-Handvorgaben
  behalten Vorrang. Keine erzwungene Auf-Fahrt bei fehlendem Endlagenbedarf.
- Vor Richtungswechsel wird die Fahrt abgeschaltet. Schreibantworten
  muessen den gesendeten Befehl bestaetigen. Referenzzeit beginnt erst nach
  erfolgreicher Ansteuerung; kein Anrechnen der Verbindungs-/Schreibdauer.
- Abschluss nach120s plus Regelzyklusgranularitaet, kein konfigurierter
  Zusatzueberlauf. Das ist eine softwareseitige Begrenzung, kein unabhaengiger
  Hardware-Watchdog und kein gemessener Endlagennachweis.
- `/opt/heizung/state/keller_relais.json` enthaelt `reference` mit
  `in_progress`, `remaining_s`, `endpoint`, `method: timed_not_measured`.
  Diese Referenz wird nach Neustart absichtlich nicht als gueltig geladen.

HA-Stellungs-Entities sind als berechnet gekennzeichnet. PID-Parameter,
Temperatursollwerte und native SUNEX-Steuerung bleiben davon unberuehrt.

### Gemeinsame Messbasis (Telemetrie)

`heizung/ha/anlage/state` überträgt alle 30 Sekunden vier zusätzliche
Rohrtemperaturen sowie Raumtemperatur, Sollwert, Regleranforderung und gemeldete
Stellungen aus zehn Räumen. Quelle und ursprünglicher HA-Meldezeitpunkt bleiben
erhalten. `heizung/anlage/state` ist die vom Hauptregler ausgewertete Rückmeldung.
Sie enthält auch dessen direkte Vor-/Rücklaufmessungen und Temperaturdifferenzen.
Die neuen acht MQTT-Entitäten gehören zur **Heizung Hauptsteuerung**; Ansicht
`/dashboard-heizung/gesamtanlage` zeigt die gesamte Kette und die Einzelräume.

| Eingang | Verifizierte bestehende HA-Quelle |
|---|---|
| Keller-Zulauf | `sensor.heizung_keller_vorlauf_heizung` |
| Keller-Rücklauf | `sensor.heizung_keller_ruecklauf_heizung` |
| Warmwasser-Vorlauf | `sensor.heizung_keller_vorlauf_warmwasser` |
| Zirkulationsrücklauf | `sensor.heizung_keller_ruecklauf_warmwasser` |

Diese Trinkwasser-Rohrtemperaturen ersetzen **keine** Speicherfühler. Insbesondere
darf ein vorhandenes `bw_*`-Signal der Pool-Speicherregelung nicht allein wegen
seines Namens einem Trinkwassersensor zugeordnet werden.

Transportdaten verfallen nach 90 Sekunden, Rohrtemperaturen und gemeldete
Ventilstellungen nach 15 Minuten ohne neue Quellmeldung, Batterieraumfühler nach
sechs Stunden. Konstante Sollwerte sind Konfiguration, keine frischen Messungen.
Fehlende/ungültige Werte werden `unknown`, nicht null Grad oder null Durchfluss.
Das Modul `plant_observer` bleibt **beobachtend** und schreibt selbst keine
Ausgänge. Seine geprüften Daten speisen jetzt zusätzlich den langsamen
HA-Führungsregler; dieser schreibt ausschließlich die zwei bestehenden
Vorlaufvorgaben. Raum-PID-Parameter und Sicherheitsfunktionen bleiben unverändert.

### Belegter Befund und noch offene Hydraulik

Im 24-Stunden-Fenster bis 21.10.2026 00:15 Uhr waren 1.438 Minuten vergleichbar.
In 563 Minuten betrug die Differenz Sammelvorlauf zu Keller-Zulauf mehr als 10 K.
Die Brauchwasser-Ladepumpe wurde während aller auswertbaren Minuten als AUS
gemeldet. Beide Mischer wurden in 1.434 Minuten mit mindestens 99 % angefordert.
Dies widerlegt eine alleinige Erklärung durch eine laufende Ladepumpe, beweist
aber keinen bestimmten Rohrkurzschluss. Historische unveränderte HA-Werte sind
keine unabhängigen Frische- oder Durchflussnachweise.

Die Restdiagnose muss reale Mischerstellung/Ankopplung, Pumpenförderung,
Durchfluss und Zulaufweg unterscheiden. Dafür fehlen weiterhin gemessene
Heizkreis-Volumenströme und echte Mischerpositionsgeber. Ohne diese Nachweise
keine höhere Kesseltemperatur, pauschale Vollöffnung oder automatische
Überbrückung von Begrenzungen. Die aktivierte Vorlaufoptimierung sperrt weitere
Anhebungen, solange der Folgeregler mehr als 1 K unter seinem vorhandenen Soll
liegt oder weniger als 2 K Zulaufreserve verfügbar sind. Nach wiederhergestellter
Versorgung kann sie selbstständig fortsetzen; Einzelraumregler begrenzen weiterhin
Fremdwärme und Übertemperaturen. Aktuell ist damit keine hydraulische Reparatur belegt.

Implementierung: `src/heizung/lib/plant_observer.py`,
`tests/test_plant_observer.py`. Mess-/Rolloutbelege im Haus-Projekt unter
`tmp/plant-20261021/`. 98 gezielte Tests vor Aktivierung bestanden.

Stand: 2026-08-14, Revision 2.1

Der einseitige A2-Plan mit normorientierten Symbolen und eindeutigen
Bauteilkennzeichen liegt unter
[`output/pdf/hydraulik-schema-gesamtanlage-a2-2026-08-14-r20.pdf`](../output/pdf/hydraulik-schema-gesamtanlage-a2-2026-08-14-r20.pdf).
Er wird reproduzierbar mit
[`tools/create_hydraulik_schema_a2.py`](../tools/create_hydraulik_schema_a2.py)
erzeugt.

## Verbindliche Topologie

WP1, WP2 und der bestehende Ölkessel speisen einen gemeinsamen Heizwasserkreis.
Die Verbraucher sind nicht fest einem Wärmeerzeuger zugeordnet. Je nach Last,
Temperaturanforderung und Freigabe kann jede aktive Quelle die aktiven Senken
versorgen.

| Bereich | Verteiler | Dimension | Abgänge |
|---|---|---:|---|
| A Hauptkeller/Wohnhaus | VB-A, 3-fach | DN25 | A1 FBH EG, A2 HK-Backup OG, A3 Klima/Kaltwasser OG |
| B Heizungsraum/Hauptverteilung | VB-B, 3-fach | DN32 | B1 Zuführung Haus, B2 Pool-Primär, B3 Nebengebäude |
| C WP/Gewächshaus | VB-C, 3-fach | DN32 | C1 WP1, C2 WP2, C3 Zuführung Gewächshaus D |
| D Gewächshaus | VB-D, 6-fach | DN32-Verteiler, DN25-Gruppen | D1 Tisch 1, D2 Tisch 2, D3 Tisch 3, D4 Fußboden, D5 Lufterhitzer, ein Reserveabgang verschlossen |

Die räumliche Hauptkette lautet:

```text
WP1 / WP2 / Gewächshaus (VB-C)
              |
              | ca. 22 m Vorlauf + Rücklauf über Dachspitz
              v
Heizungsraum: Haus / Pool / Nebengebäude (VB-B)
              |
              | Zuführung Wohnhaus
              v
Hauptkeller: FBH / Backup / Klima (VB-A)

VB-C, Abgang C3 -> Gewächshausverteiler VB-D -> D1 bis D5
```

## Vollständiger Komponentenrahmen

| Komponente | Anzahl | Bemerkung |
|---|---:|---|
| Gemischte Pumpengruppen | 14 | Jede mit Pumpe, 3-Wege-Mischer, Antrieb und wirksamer Rückflussverhinderung |
| Pumpengruppen DN32 | 5 | C1, C2, C3, B1, B2 |
| Pumpengruppen DN25 | 9 | B3, A1, A2, A3, D1 bis D5 |
| Verteiler DN32, 3-fach | 2 | VB-B und VB-C |
| Verteiler DN25, 3-fach | 1 | VB-A |
| Verteiler DN32, 6-fach | 1 | VB-D, fünf belegt und ein Anschluss als Reserve verschlossen |
| Dezentrale Pumpengruppen-Steuerungen | 14 | Je Gruppe: Pumpe, 3WV AUF/ZU, VL/RL, Modbus, WLAN/OTA |
| PT1000 für Pumpengruppen | 28 | Je Gruppe ein Vorlauf- und ein Rücklauffühler |
| Automatische Hochpunktentlüfter | 12 im Plan | 16 Stück inklusive vier Montage-/Änderungsreserve anfragen |
| Plattenwärmetauscher | 2 | WT-01 Pool, WT-02 Brunnenkühlung; Edelstahl ausreichend |
| Wärmepumpen | 2 | Monoblock, je 18 kW, wasserseitig 1 Zoll |
| Zusätzliche Bestandspumpen | 3 | Ölkessel P-K1, Brauchwasser-Ladepumpe P-BW, Pool-Filterpumpe P-POOL |

Das einheitliche Grundprinzip aller 14 Gruppen bleibt erhalten. Wegen der
unterschiedlichen Volumenströme werden aber nicht alle Gruppen in DN25
bestellt. Die fünf Zubringer-/Hochlastgruppen werden DN32 ausgeführt.

## Hydraulische Dimensionierung

Der erforderliche Volumenstrom ergibt sich näherungsweise aus
`V = P / (1,163 × ΔT)`.

| Leistung | ΔT 5 K | ΔT 7 K | ΔT 10 K |
|---:|---:|---:|---:|
| 18 kW, eine WP | 3,10 m³/h | 2,21 m³/h | 1,55 m³/h |
| 36 kW, beide WP | 6,19 m³/h | 4,42 m³/h | 3,10 m³/h |

Damit ist die bisher pauschal angenommene 28-mm-/DN25-Hauptleitung für den
gleichzeitigen 36-kW-Betrieb nicht ohne Druckverlustnachweis freigegeben. Für
die etwa 22 m lange Verbindung VB-C zu VB-B ist DN32 die Planungsbasis. Als
bevorzugte Angebotsvariante wird ein für geschlossene Heiz- und Kühlkreise
zugelassenes Edelstahl-Presssystem 35x1,5 mm angefragt, beispielsweise Viega
Temponox. Vergleichsvarianten bleiben 35-mm-C-Stahl, 35-mm-Kupfer,
40-mm-Mehrschichtverbundrohr mit ausreichend großem Innendurchmesser und
50-mm-PP-RCT. Der 1-Zoll-Anschluss der
Wärmepumpen wird erst lokal über kurze Flexanschlüsse adaptiert und bestimmt
nicht den Durchmesser der langen Sammelstrecke.

Edelstahl-Pressrohr ist gegenüber Kupfer derzeit wirtschaftlich interessant:
als Straßenpreis-Benchmark kostet ein DVGW-Edelstahlrohr 35x1,5 mm etwa
16,63 EUR/m, während ein aktuelles 35x1,5-mm-Kupferrohr-Angebot etwa
43,80 EUR/m erreicht. C-Stahl ist mit etwa 8,54 EUR/m weiterhin billiger,
eignet sich laut Anbieter aber nur für geschlossene Heizkreise in trockenen
Innenräumen. Für die über Dach und teilweise außen geführte Strecke ist daher
Edelstahl als robuste Vorzugsvariante vollständig mit Fittings und Werkzeug
anzubieten. Ein Materialmix innerhalb eines Presssystems ist unzulässig, sofern
der Systemhersteller ihn nicht ausdrücklich freigibt.

Vor Bestellung sind je Kreis reale Rohrlänge, Formstücke, Wärmetauscher,
Ventile, Soll-ΔT und erforderliche Restförderhöhe in einer Druckverlustrechnung
zu prüfen. Eine Verkleinerung von C3, B1 oder B2 auf DN25 ist nur nach dieser
Rechnung zulässig.

## Pumpengruppen und Betriebsaufgabe

| ID | Funktion | Richtung im Heizbetrieb | Regelaufgabe |
|---|---|---|---|
| C1 | WP1, 18 kW | Rücklaufpumpe drückt in WP1, WP-Vorlauf zum VB-C | WP-Einbindung und Frostschutz ≥10 °C |
| C2 | WP2, 18 kW | Rücklaufpumpe drückt in WP2, WP-Vorlauf zum VB-C | Wie C1, inklusive Laufzeitrotation |
| C3 | Zuführung VB-D | VB-C zum Gewächshaus | Zubringer, Temperaturbegrenzung; im Normalbetrieb 3WV weit offen |
| B1 | Zuführung VB-A | VB-B zum Wohnhaus | Zubringer; im Normalbetrieb 3WV weit offen |
| B2 | Pool-Primär | VB-B zu WT-01 | Dynamisches Vorlaufsoll aus Pool-Führungsregler |
| B3 | Nebengebäude | VB-B zum Bestandskreis | Eigener Vorlauf-Sollwert |
| A1 | FBH EG | VB-A zur FBH | Eigener Vorlauf-Sollwert |
| A2 | HK-Backup OG | VB-A zu Heizkörpern | Eigener Vorlauf-Sollwert |
| A3 | Klima/Kaltwasser OG | VB-A bzw. WT-02 zu Kaltwassergeräten | Heiz-/Kühlumschaltung, eigener Vorlauf-Sollwert |
| D1-D3 | Pflanztische 1-3 | VB-D zum jeweiligen Tisch | Je Tisch eigener Vorlauf-Sollwert |
| D4 | Gewächshaus-Fußboden | VB-D zur Fläche | Eigener niedriger Vorlauf-Sollwert |
| D5 | Gewächshaus-Lufterhitzer | VB-D zum Lufterhitzer | Eigener Vorlauf-Sollwert, Planwert etwa 35 °C |

Die Pumpen und Rückflussverhinderer C1/C2 sind so orientiert, dass der
Rücklauf in die Wärmepumpe gedrückt wird. Der warme WP-Vorlauf strömt über die
Rückflussverhinderung zum Verteiler. Im Stillstand darf kein fremder Kreis
durch die Wärmepumpe oder eine andere Pumpengruppe kurzschließen.

## Wärmeerzeuger, Sicherheit und Brauchwasser

- **WP1/WP2:** Jeweils eigene Pumpe und eigener 3-Wege-Mischer. Auch bei
  ausgeschalteter WP kann der Außenkreis zur Frostsicherung umgewälzt und auf
  mindestens 10 °C gehalten werden. Eine pumpenlose WP-Einbindung ist nicht
  zulässig.
- **Ölkessel K-01:** Ferroli Daphne N, 25 kW, Bestand. Anschluss über zwei etwa
  3 m lange Flexleitungen 1½ Zoll, Absperrungen, Kesselpumpe, Rückflussverhinderer,
  Vorlauf-/Rücklauffühler und vorhandenen Schlammabscheider.
- **Brauchwasser:** Der vorhandene Speicher wird über P-BW aus dem gemeinsamen
  Heizkreis geladen, sodass zunächst Ölkessel und Wärmepumpen laden können.
  Eine spätere Brauchwasser-WP bleibt als separate Erweiterung eingezeichnet.
- **Sicherheitsgruppe:** Sicherheitsventil und Manometer hängen gemeinsam an
  genau einem Stichanschluss im Vorlauf. Die Sicherheitsgruppe ist kein
  durchströmtes Bauteil mit zwei Rohranschlüssen.
- **MAG:** Separater, absperr- und entleerbarer Stichanschluss im Rücklauf am
  hydraulisch ruhigen Punkt. Auslegung nach Gesamtwasserinhalt und
  Temperaturbereich.

## Pool-Heizung

Der Pool ist eine Senke am gemeinsamen Wärmekreis. WT-01 trennt Heizungs- und
Poolwasser. Die vorhandene Filterpumpe bewegt das Poolwasser durch den
Wärmetauscher.

Die Regelung ist zweistufig:

1. Der äußere Führungsregler bildet aus einstellbarer Pool-Zieltemperatur und
   Pool-Isttemperatur ein begrenztes dynamisches Vorlauf-Soll.
2. Der innere Folgeregler fährt B2-Pumpe und 3-Wege-Mischer auf dieses
   Vorlauf-Soll.

Primärer Pool-Istwert ist der Bodensensor per ESPHome/MQTT. Ein lokaler
PT1000-Wert bleibt als plausibilisierter Rückfallwert. Bei unplausiblem Pool-
oder Vorlauffühler schließen Mischer und Freigabe, die Pumpe stoppt und eine
Störung wird gemeldet. WT-01 ist für gechlortes Poolwasser und die reale
Übertragungsleistung bei niedrigen WP-Vorlauftemperaturen zu bestätigen.

## Brunnenkühlung und Klimakreis

Offener Brunnenkreis:

```text
Brunnen Ost
  -> vorhandener Schutzfilter
  -> modulierendes Regelventil 0-100 %, 24 V, 2-10 V, stromlos geschlossen
  -> WT-02 Primärseite
  -> Brunnen West
  -> zurück in die Erde
```

Geschlossener Klimakreis:

```text
Pumpe A3 -> WT-02 im Vorlauf -> Kaltwassergeräte OG -> Rücklauf A3
```

Der Wärmetauscher sitzt somit links bzw. vor den Kaltwassergeräten im
Vorlauf. Primär- und Sekundärseite sind hydraulisch getrennt. Kalte Leitungen,
Armaturen und WT-02 werden diffusionsdicht gedämmt; Kondensat wird kontrolliert
abgeführt. Das Brunnenventil regelt den Durchfluss statt pauschal 100 l/min
freizugeben.

## Entlüftung, Entleerung und Service

Im A2-Plan sind zwölf Hochpunkte AV-01 bis AV-12 dargestellt:

- zwei am Dachspitz der 22-m-Verbindung,
- je einer an VB-A, VB-B und VB-C,
- je einer an WP1, WP2, C3, Pool und Nebengebäude,
- zwei am Gewächshausverteiler VB-D.

Anzufragen sind 16 absperrbare automatische Entlüfter inklusive passender
T-Stücke und vier Reservepositionen. Tiefpunkte erhalten FE-/Spülanschlüsse.
Beide Plattenwärmetauscher sind beidseitig absperrbar und spülbar.

## Mess- und Regelwerte

Jede der 14 Pumpengruppen stellt mindestens bereit:

- Vorlauftemperatur,
- Rücklauftemperatur,
- berechnete Mischer-Istposition,
- Mischer-Sollposition,
- Pumpenstatus und Pumpenfreigabe,
- Betriebsart Hand/Automatik,
- Kommunikationsstatus und Sensorplausibilität.

Zusätzlich werden angezeigt: Sammel-VL/RL, Kessel-VL/RL, Brenneranforderung,
Brennerbetrieb, Brennerstörung, Brauchwasser oben/unten, Pooltemperatur,
Pool-WT primär/sekundär, Brunnen vor/nach WT, Klimakreis vor/nach WT sowie
WP-Modbuswerte und Frostschutzstatus.

## Home-Assistant-Hydraulikbild

Seit 10.11.2026 versorgt eine eigene Waermequellenpumpe den Keller-Zulauf.
Die fruehere Sonderregel, bei alleiniger FBH-Anforderung den inaktiven
Heizkoerper-Mischer auf 100 % zu oeffnen, ist entfernt. Beide Keller-Heizkreise
folgen unabhaengig ihrer eigenen Anforderung und Vorlaufregelung. Handbetrieb,
Frostschutz und die Endlagenreferenzierung bei Oeffnungszielen ab 95 % bleiben
unveraendert; diese Referenzierung ersetzt keine eigene Waermeanforderung.

Die Live-Ansicht `dashboard-heizung` verwendet
`homeassistant/www/heizung-hydraulik.svg`. Pumpengruppen, Wärmepumpen,
Ölkessel, Brauchwasser und Abgänge öffnen kompakte Popups mit Messwerten,
Soll/Ist, Hand/Automatik und Reglerparametern. Noch nicht gebaute Gruppen sind
als geplant markiert und referenzieren keine erfundenen Live-Entitäten.

```powershell
py -3 tools/update_ha_heizung_hydraulik.py install
py -3 tools/update_ha_heizung_hydraulik.py verify
```

## Freigaben vor Bestellung und Montage

1. Reale Heizlasten für Gewächshaus D1-D5 und Nebengebäude festlegen.
2. Druckverlustrechnung für C-B, C3, B1, B2 und beide Wärmetauscher erstellen.
3. Pumpenarbeitspunkte und Ventil-Kvs je Gruppe bestätigen.
4. WT-01 mit realer Poolchemie und niedrigen WP-Temperaturen auslegen.
5. WT-02 mit eisenhaltigem Brunnenwasser und Kondensatbetrieb freigeben.
6. MAG, Sicherheitsventil, Fülldruck und Gesamtwasserinhalt nach EN 12828
   auslegen.
7. Rohrwege, Höhen, Wanddurchführungen, Flexschlauchlängen und alle Hochpunkte
   vor Ort aufmessen.
8. Elektrische Schutzmaßnahmen und Not-Aus/Failsafe-Funktionen fachlich
   prüfen.

Der Plan ist die vollständige Anfrage- und Regelungsgrundlage, aber noch kein
Montagefreigabeplan. Maß-, Druckverlust- und Sicherheitsauslegung bleiben vor
der Ausführung verbindlich zu bestätigen.
