# Poolheizung ueber den alten Brauchwasserspeicher

## Wiederanschluss an SUNEX, 13.11.2026

Der Nutzer hat den Oelkessel hydraulisch entfernt und den Pool-Ladeweg fuer
SUNEX freigegeben. Der bisherige Druckkontakt bleibt Anlagenschutz:
DI12 / I_12 / oelbrenner_wasserdruck_stoerung, NC_SAFE_HIGH, unveraendert.
Der Komponentenname ist historisch und kein Grund, diesen Eingang zu entfernen.

- Bestehende Ladepumpe DO02 / pumpe_bw_lade ueber Freigabe brauchwasser aktiv.
- Erst Automatik-Ladeanforderung bestaetigt, dann Hand-Ein aufgehoben.
- Poolziel 36.5 Grad C unveraendert; Regelgroesse bleibt Pool-Bodenfuehler.
- Speichermaximum 65 -> 45 Grad C; Kesselreserve 20 -> 5 K.
  Damit fordert diese Senke maximal 50 Grad C an, passend zum unveraenderten
  nativen SUNEX-Heizsoll 50 Grad C (Register 0x0091).
- Oelbrenner bleibt gesperrt. Die noch nicht gebaute Pool-Mischergruppe
  bleibt gesperrt; der spaetere Ventilantrieb wird nicht vorweggenommen.
- Druckschutz, Hysterese, Zeitbestaetigungen, Sensorpruefung, PI-Begrenzung
  und Sicherheitsabschaltungen bleiben unveraendert. Keine Dienstneustarts.

Dies reaktiviert NICHT den entfernten direkten SUNEX-Pool-Supervisor.
Die aktuelle automatische Waermeabnahme wird ueber die Ladepumpe geregelt;
es wurde kein neuer Schreiber auf den nativen SUNEX-Sollwert installiert.
Der globale Routing-Sollwert kann durch andere Heizkreise hoeher liegen
(beim Umschalten 56 Grad C). Routing allein beweist keine Bus-Sollwertnachfuehrung.

Backup: /opt/heizung/backups/pool-wp-reconnect-20261113T175355Z.
Belege im Haus-Arbeitsbereich: tmp/pool-wp-20261113, insbesondere actions.json,
handover-verified.json und remote-after.json. Parameter und Handzustand sind
persistiert; direkter Monitoring-Read ergab O_2=true, O_1=false, I_12=true.
Diese Rueckmeldung bestaetigt die Ansteuerung, nicht den hydraulischen Durchfluss.

Die folgenden Abschnitte enthalten auch historische Parameterstaende.

## Korrektur reiner Maximum-Aenderungen, 12.10.2026

Eine Aenderung ausschliesslich des Speichermaximums loescht den gelernten
I-Anteil nicht mehr. Beim Anheben bleiben I-Anteil, Messwertfilter und
Sollwertrampe erhalten. Beim Absenken werden I-Anteil und Ausgang sofort auf
die neue Grenze begrenzt. Poolziel- oder Verstaerkungsaenderungen sowie
Sicherheits-/Freigaberesets behalten ihr bisheriges Verhalten.

Der seit 09.10. vorhandene JSON-Checkpoint darf nach kurzem Neustart auch
bei ausschliesslich geaendertem Maximum weiterverwendet werden: Validierung
gegen die gespeicherte alte Grenze, anschliessend Begrenzung auf die neue.
Alters-, Temperatur-, Modus- und Schutzpruefungen bleiben erhalten; nach
einem laufenden Grenzwechsel wird der Checkpoint unmittelbar aktualisiert.
Die aeltere Aussage weiter unten, jeder Parameterwechsel und jeder Neustart
beginne ohne I-Anteil, beschreibt damit nicht mehr den aktuellen Stand.

Anlass: Anheben 60 -> 65 Grad C am 12.10. um 00:26:17 MESZ loeste vorher
einen ungewollten Sollsprung 58,56 -> 44,0 Grad C aus. 150 gezielte Tests
bestanden lokal und gegen eine Kopie der installierten Quellen. Nur
`src/heizung/lib/pool_storage.py` wurde ausgetauscht. Live-Belege, begrenzte
Wiederaufnahme eines zuvor direkt gemessenen I-Anteils und Nachkontrolle:
Haus-Arbeitsbereich `tmp/pool-limit-reset-20261012`.
Keine Waermepumpen-Stoergroessenaufschaltung in dieser Korrektur.

Live eingerichtet am 2026-09-09. Diese Kaskade gilt nur fuer den alten, inzwischen
vom Poolwasser durchstroemten Speicher, nicht fuer die aroSTOR und nicht fuer
die zukuenftige eigenstaendige Pool-Mischergruppe.

## Bedienung

Home Assistant: `dashboard-heizung/heizung`, Bereich **Poolheizung · Speicher**.
Die Bedienelemente sind auch im Pool- und im Bestandsspeicher-Popup enthalten.

- Pool-Zieltemperatur: vorhandener Pool-Sollwert, initial 35 Grad C.
- Regelung Auto: berechnet den wirksamen Speicher-Sollwert aus der Pooltemperatur.
- Regelung Hand: verwendet den bisherigen Brauchwasser-Sollwert unveraendert.
- Regelung Aus: keine automatische Speicher-Heizanforderung.
- Physische Handvorgaben an Pumpen bleiben unabhaengig davon erhalten.
- Die Anwesenheitssperre fuer Trinkwarmwasser gilt nicht fuer diesen Poolheizer.

## Kennlinie

Die folgende Kennlinie beschreibt den Ausgangsstand. Seit der Erweiterung vom
05.10.2026 verwendet Auto den unten beschriebenen stetigen PI-Fuehrungsregler;
Hand und Aus bleiben unveraendert.

`Speicher-Soll = min(Maximum, Pool-Soll + Verstaerkung * max(0, Pool-Soll - Pool-Ist))`

Initial: Maximum 55 Grad C, Verstaerkung 10, Pool-Soll 35 Grad C. Damit folgt:

| Pool-Ist | Speicher-Soll |
| --- | --- |
| 33 Grad C oder kaelter | 55 Grad C |
| 34 Grad C | 45 Grad C |
| 34,5 Grad C | 40 Grad C |
| ab 35 Grad C | 35 Grad C |

Bei einem anderen Pool-Soll verschiebt sich die Kennlinie entsprechend. Am Ziel
wird nicht unter Pool-Soll geregelt. Der nachgelagerte Speicherregler behaelt seine
eingestellte Hysterese. Die Kesselreserve kommt weiterhin hinzu: 55 Grad C Speicher
plus aktuell 15 K Reserve ergeben 70 Grad C Kessel-Soll. Andere aktive Heizkreise
koennen weiterhin einen hoeheren gemeinsamen Vorlauf-Sollwert anfordern.

Die Kennlinie ist ein Startwert, keine auf die thermische Traegheit eingemessene
Regelung. Der Poolfuehler liegt am Boden unter der Folie; Nachwaerme und Abweichung
zur frei durchmischten Wassertemperatur bleiben bei der Beobachtung zu beachten.

Seit 2026-09-10 werden im Auto-Modus normale Ein- und Ausschaltbedingungen
jeweils 30 Sekunden lang bestaetigt. Eine Rueckkehr zur bisherigen Bedingung
verwirft die ausstehende Umschaltung. Nach dem Abschalten und nach einem
Dienststart gilt eine Wiederanlaufsperre von 120 Sekunden. Damit loesen kurze
Messwert- oder Sollwertspruenge nicht unmittelbar einen Heizzyklus aus.

Die Einstellungen heissen `pool.speicher_start_bestaetigung_s`,
`pool.speicher_stop_bestaetigung_s` und `pool.speicher_wiedereinschaltsperre_s`.
Aus, Freigabeentzug, ungueltiger Speicherfuehler, fehlende gueltige Poolmessung,
Failsafe und Brennerschutzsignale werden nicht verzoegert. Auch ab 2 K ueber
dem wirksamen Speicher-Sollwert wird sofort abgeschaltet. Dies ersetzt keine
verdrahtete Schutzfunktion. Handbetrieb bleibt unveraendert.

Heizanforderung und Schaltgrund sind im HA-Bereich Poolheizung/Speicher sichtbar.

## Daten und Ausfallschutz

Die vorhandene Pooltemperatur-Auswahl in der Steuerung nutzt den zeitlich gueltigen
MQTT-Poolfuehler und ersatzweise einen plausiblen lokalen Pool-RTD. Einzelne
ungueltige Telegramme loeschen den letzten gueltigen Wert nicht und erneuern
auch dessen Zeitstempel nicht. Nach Ablauf von `pool.temperature_mqtt_max_age_s`
(standardmaessig 120 Sekunden seit dem letzten gueltigen Wert) wird auf den
lokalen RTD zurueckgegriffen. Fehlt auch dort ein plausibler Wert, wird die
automatische Heizanforderung gesperrt und der wirksame Speicher-Sollsensor
nicht verfuegbar. Hand bleibt nutzbar.

Die Alterspruefung erfolgt zum Zeitpunkt der Messwertauswahl nach den
asynchronen Hardwareabfragen, nicht mit dem aelteren Schleifenstart. Beide
Poolregler bekommen innerhalb eines Heiztaktes denselben ausgewaehlten Wert.

Reglerparameter werden ueber `heizung/regler/<name>/set` veraendert und im
bestehenden Regler-StateStore gespeichert:
`pool_speicher_modus`, `pool_speicher_max_c`, `pool_speicher_verstaerkung` sowie
der schon vorhandene `pool_zieltemperatur_c`.

`heizung/pool/speicher/state` enthaelt Modus, Pool-Ist, Pool-Ziel,
wirksamen Speicher-Sollwert, Freigabe und Regelgrund.

## Verifikation

- 224 lokale Tests bestanden; 15 Kaskadentests gegen die Live-Quellen bestanden.
- Live-Funktionstest: Pool-Ziel kurz 31 Grad C, daraus Speicher-Soll 47,2 Grad C;
  anschliessend Pool-Ziel wieder auf 35 Grad C zurueckgestellt.
- Dashboard ueber WebSocket gespeichert und unveraendert zurueckgelesen;
  zehn verwendete Entitaeten auf Existenz geprueft, drei Popups erweitert.
- Keine visuelle Browserpruefung moeglich: Browser zeigte die HA-Anmeldemaske.
- Live-Backup: `/opt/heizung/backups/pool-storage-20260909`.
- Fuer spaetere Dashboard-Anpassungen: `tools/update_ha_pool_storage.py` ergaenzt
  gezielt die bestehende Ansicht, ohne das Hydraulikbild auszutauschen.

## Stetiger Poolregler, 05.10.2026

Der Pool-Speicher-Sollwert wurde bereits ohne eigene Pool-Schalthysterese aus
der Poolabweichung berechnet. Die aktive Einstellung von 1 K gehoert zum
nachgelagerten Speicherthermostaten. Die getrennte Pool-Mischergruppe war bei
der Pruefung nicht freigegeben; ihre Regelung wurde nicht veraendert.

Der neue zustandsbehaftete Fuehrungsregler ergaenzt die Kennlinie um einen
langsamen I-Anteil fuer den laufenden Waermeverlust. Am Poolziel kann dadurch
ein Speicher-Sollwert oberhalb der Pooltemperatur erhalten bleiben, statt den
Waermeuebertrag allein durch bleibende Untertemperatur zu erzeugen.

`Speicher-Soll = begrenzen(Pool-Soll + Kp * (Pool-Soll - Pool-Ist_gefiltert) + I)`

- Begrenzung zwischen Pool-Soll und dem vorhandenen Speichermaximum.
- Vorhandene Verstaerkung bleibt Kp; bei Einspielung 15, Poolziel 37 Grad C,
  Speichermaximum 55 Grad C. Keine Aenderung dieser Bedienwerte.
- I-Nachstellzeit standardmaessig 7200 s, konfigurierbar als
  `pool.speicher_nachstellzeit_s`, mindestens 1800 s.
- Messwertfilter erster Ordnung mit standardmaessig 60 s Zeitkonstante,
  konfigurierbar als `pool.speicher_filterzeit_s`.
- Sollwertrampe maximal +0,5 K/min beziehungsweise -1 K/min im laufenden
  unveraenderten Automatikbetrieb. Der erste Sollwert entspricht der bisherigen
  Kennlinie, sodass der Wechsel bei unveraendertem Zustand keinen Sprung erzeugt.
- I begrenzt auf 0 bis Speichermaximum minus Poolziel; kein weiteres Aufladen
  an der Stellgrenze. Negative Abweichung baut den I-Anteil wieder ab.
- Freigabeentzug, Failsafe, Brennerschutz oder ungueltiger Poolmesswert sperren
  sofort und setzen den PI-Zustand zurueck. Ab Pool-Ist >= Pool-Soll +3 K
  wird ebenfalls sofort gesperrt, ohne Filter- oder Rampenverzoegerung.
- Bedienparameterwechsel, Neustart und Zeitluecken ueber 300 s beginnen ohne
  alten I-Anteil. Der I-Anteil wird nicht dauerhaft gespeichert.
- Die Speicherhysterese, 30-s-Schaltbestaetigungen, 120-s-Wiederanlaufsperre,
  Speicheruebertemperaturgrenze und vorhandenen Brennerschutzfunktionen bleiben
  bestehen. Ein Ein/Aus-Brenner wird dadurch nicht zu einem modulierenden Brenner.
- `heizung/pool/speicher/state` liefert zusaetzlich `control`,
  `filtered_actual_c` und `integral_k`. Sie sind auch Attribute des bestehenden
  HA-Sensors fuer den Pool-Speicher-Regelgrund.

Lokale Verifikation: 333 Tests und vier Subtests bestanden, darunter 20 neue
PI-Tests. Ein synthetisches 17-m3-Modell prueft den Ausgleich konstanter
Waermeverluste, ist jedoch keine Einmessung des realen Waermetauschers.
Live-Belege und Backup-Pfad liegen im Haus-Arbeitsbereich unter
`tmp/pool-pi-20261005`. Erst reale Heizphasen am Sollwert erlauben eine Aussage
ueber die erreichte Temperaturkonstanz; eine Energieeinsparung ist nicht belegt.

Einspielung am 05.10.2026 um 07:00:31 MESZ: 94 passende Tests gegen die
Live-Quellen bestanden. Sieben lokale aroSTOR-Tests betreffen dort noch nicht
eingespielte Arbeit; identische Fehler gegen den unveraenderten Live-Stand
wurden separat belegt. Backup:
`/opt/heizung/backups/pool-pi-block-20261005T050025Z`.
Dienst-PID 238524, keine automatischen Neustarts und keine neuen Fehler im
geprueften Journal. 19 HA-Stichproben bis 07:04:07 MESZ bestaetigten PI-Diagnose,
Messwertfilter und unveraenderte Parameter. Ab 07:02:35 waren Speicherladung
und Ladepumpenausgang nach der bestehenden Schutzpause wieder automatisch an.
Der Pool lag dabei noch etwa 1,9 K unter Soll; Speicheranforderung folgerichtig
55 Grad C, I-Anteil an dieser Stellgrenze null. Brennerrueckmeldung blieb in
diesem kurzen Fenster aus; ein realer Waermeeintrag wurde damit nicht belegt.

## Bediengrenze und Speicherverlauf am 05.10.2026

Die einstellbare Obergrenze von `pool_speicher_max_c` betraegt jetzt 70 statt
60 Grad C, konsistent in Parameterannahme, Kennlinie, PI-Regler und MQTT
Discovery. Der vom Nutzer zuvor eingestellte Wert bleibt 60 Grad C; Poolziel
37 Grad C, Verstaerkung 15 und Kesselreserve 15 K bleiben unveraendert. Die
Speicheranforderung plus Reserve ergibt bei 60 Grad C bis zu 75 Grad C und
bei 70 Grad C bis zu 85 Grad C Erzeugeranforderung. Es wurden keine
Brennerschutzfunktionen oder Geraeteschutzgrenzen angehoben.

Der separate RTD-Anzeigewert `bw_oben` verwendet beim MQTT-Veroeffentlichen
nun dieselben Plausibilitaetsgrenzen wie die bestehende Speicherregelung
(`brauchwasser.sensor_min_c` / `sensor_max_c`, Standard -20 bis 95 Grad C).
Ungueltige oder fehlende Werte ergeben `offline` und einen leeren Zustand,
keinen geklemmten Ersatzwert und kein Halten eines alten Temperaturwerts.
Die Rohmessung und der Abschaltpfad der Regelung bleiben unveraendert.

Der 24-h-Verlauf enthielt einen Messausreisser von 335,7 Grad C. Historische
Daten wurden nicht geloescht oder veraendert. Das Heizungsdashboard besitzt
einen zusaetzlichen 5-Minuten-Mittelwertverlauf fuer Speicher-Ist und -Soll mit
fester Achse 20 bis 80 Grad C. Seine vier Speicher-Ist-Zeilen oeffnen diesen
Verlauf ueber den vorhandenen browser_mod-Popupweg. Das globale HA-Standard-
Mehrinfofenster ausserhalb dieses Dashboards bleibt unveraendert.

83 lokale Tests und 94 Tests gegen die exakten Live-Quellen bestanden.
Einspielung nach ausdruecklicher Neustartfreigabe: 15:34:41 UTC. Backup:
`/opt/heizung/backups/pool-limit-display-20261005T153435Z`.
Quellkopien, Hashes, Dashboard-Backup und API-Nachkontrolle liegen im
Haus-Arbeitsbereich unter `tmp/pool-limit-20261005`.

Elf API-Stichproben von 15:35:33 bis 15:38:05 UTC bestaetigten 60 Grad C
Bedienwert bei Discovery-Maximum 70 Grad C. Speicherladung und zugehoeriger
Pumpenausgang waren ab 15:36:43 UTC automatisch wieder an; Erzeugeranforderung
75 Grad C. Die Brennerrueckmeldung blieb in diesem Fenster aus, daher kein
Nachweis erneuten realen Waermeeintrags. PID 241214 ohne automatische Neustarts,
Quellhashes nach Neustart erneut geprueft. Dashboard per API zurueckgelesen;
visuelle Browserpruefung wegen fehlender Anmeldung nicht abgeschlossen.
Telegram-Mitteilung an die bestehende Hausgruppe: Versandbestaetigung 5914.

## Pool-Uebertemperaturgrenze, 07.10.2026

Auf ausdruecklichen Nutzerwunsch wurde die harte Pool-Abschaltung von Soll
+0,5 K auf Soll +3 K angehoben. Bei Poolziel 36 Grad C greift sie damit ab
39 Grad C. Unterhalb dieser Grenze regelt der PI-Regler normal weiter;
negative Regelabweichung reduziert Speicheranforderung und I-Anteil stetig,
ohne den PI-Zustand beim Ueberschreiten von +0,5 K zu loeschen.

Ab +3 K bleibt die Abschaltung unmittelbar anhand des ungefilterten,
gueltigen Poolmesswerts wirksam; der PI-Zustand wird dann wie bisher
zurueckgesetzt. Es wurde weder ein Aufheiztest erzwungen noch die
Speicheruebertemperaturgrenze, Sensorpruefung, Wiederanlaufsperre oder ein
Brenner-/Geraeteschutz gelockert. Normales Abschalten des nachgelagerten
Speicherthermostaten bleibt moeglich. Reglerverstaerkung, Nachstellzeit,
Poolziel und Speichermaximum werden durch diese Aenderung nicht angepasst.

Belege zu Tests, Einspielung und Live-Nachkontrolle stehen im Haus-Arbeitsbereich
unter `tmp/pool-recovery-20261007`. Die neue Grenze ist kein Nachweis dafuer,
dass der reale Pool bereits dauerhaft ohne Ueber-/Unterschwingen geregelt wird.
