# Kurze Heizunterbrechungen am Pool

## Befund

HA-Historie 2026-09-10, 06:03:15 bis 12:03:15 MESZ: 540 Folgen Ein-Aus-Ein
der Speicher-Heizanforderung mit einer Auszeit von hoechstens 5 Sekunden.
In den zuletzt ausgewerteten Faellen wechselte der Ladegrund dabei auf
`pool_speicher_poolmesswert_fehlt`. Der direkte ESPHome-Poolfuehler meldete
weiter plausible 34,5 bzw. 34,5625 Grad C.

Beispiel: 12:01:45 bis 12:01:48, Dauer 3,20 Sekunden; Speicher-Ist etwa
38,4 Grad C, wirksamer Speicher-Sollwert zuvor 39,4 Grad C. Kein regulaeres
Erreichen des Speicher-Sollwerts, sondern eine kurzzeitige Messwertsperre.

## Ursache und Korrektur

Der Schleifenzeitpunkt `now_ts` wurde vor mehreren asynchronen Hardwareabfragen
erfasst. Traf waehrend dieser Abfragen eine MQTT-Messung ein, war ihr Zeitstempel
neuer als `now_ts`. Die Pruefung `0 <= now_ts - last_seen <= max_age` verwarf
ausgerechnet diesen frischen Wert fuer einen Takt. Der fehlende RTD-Ersatzwert
fuehrte anschliessend direkt zur Unterbrechung der Heizanforderung.

- Messwert und Zeitstempel werden jetzt bei der Auswahl gelesen und erst danach
  mit der aktuellen Zeit verglichen. Beide Poolregler nutzen denselben Wert.
- Ungueltige MQTT-Telegramme ueberschreiben den letzten gueltigen Wert nicht.
- Solche Telegramme erneuern die 120-Sekunden-Gueltigkeitsfrist nicht.
- Dauerhafter Ausfall ohne gueltigen RTD-Ersatz sperrt die Heizung weiterhin.
- Kein Mindestlaufzeit-Zwang, keine Schutzueberbrueckung, keine Veraenderung von
  Sollwert, Verstaerkung, Speicherhysterese oder Handvorgaben.
- Der Befund beweist keinen Defekt am physischen Poolfuehler. Kleine regulare
  Temperaturschritte werden weiterhin durch die vorhandene Kennlinie verarbeitet.

## Einspielung

Gezielter Patch nur an `src/heizung/__main__.py` und `src/heizung/lib/mqtt_bridge.py`.
Andere lokale Arbeiten an der Hauptsteuerung wurden nicht mit ausgerollt.
Backup: `/opt/heizung/backups/pool-continuity-20260910`.
Dienstneustart: 2026-09-10, 12:06:35 MESZ, PID 118282.

235 lokale Tests bestanden, davon elf neue Tests fuer die Messwertkontinuitaet.
28 gezielte Tests gegen die gepatchten Live-Quellen bestanden. Geprueft wurden
frische Messungen waehrend der Hardwareabfragen, kurze Aussetzer, wiederholte
ungueltige Telegramme, Fristablauf, RTD-Ersatz, Start ohne Messwert und Erholung.

Der Zeitfehler wurde zusaetzlich mit dem gesicherten alten Live-Modul reproduziert:
Schleifenstart 1000, MQTT-Empfang 1001, Auswahlzeit 1002 ergaben vorher `None`,
mit der Korrektur den gueltigen Messwert 34,5625 Grad C.

HA-Live-Nachkontrolle 12:07:00 bis 12:12:01 MESZ: Heizanforderung und
Ladepumpen-Ausgang durchgehend Ein, keine kurze Unterbrechung und kein
`poolmesswert_fehlt`. 14 Historieneintraege der Pooltemperatur und des abgeleiteten
Speicher-Sollwerts zeigen, dass Messwertwechsel weiterhin verarbeitet wurden.
Der Dienst blieb aktiv ohne automatischen Neustart (`NRestarts=0`).
Dies ist eine fuenfminuetige Nachkontrolle, noch keine Langzeitmessung.

## Zweiter Befund am Nachmittag

Der Nutzer meldete erneut kurze Ein-/Ausphasen. Historie 14:30 bis 15:00 MESZ:
27 Starts der Speicher-Heizanforderung, viele Heizanforderungen nur etwa
16 Sekunden lang. Die Messwertsperre blieb durchgehend aufgehoben; diesmal
lautete die Abschaltursache `soll_erreicht`.

Der Sollwert pendelte durch die Pool-Messstufen zwischen 37,5 und 38,1 Grad C.
Zusaetzlich sprangen Speicher-Ist und Kesselvorlauf synchron zur tatsaechlichen
Brennerrueckmeldung. Beispiel 14:58:26: Speicher 37,0 -> 37,8 Grad C,
Kesselvorlauf 45,9 -> 46,8 Grad C, Brennerbetrieb Ein. Um 14:58:29 waren beide
Werte wieder bei 37,0 bzw. 45,9 Grad C und der Brennerbetrieb Aus.
Eine elektrische Beeinflussung ist damit plausibel, aber ohne physische
Messung nicht bewiesen. Sensorverdrahtung, Versorgung und Bezugspotentiale
bleiben als Hardware-Pruefpunkt offen; es wurde kein Sensorwert kompensiert.

## Zeitliche Schaltbestaetigung

Gezielte Ergaenzung `PoolStorageCycle`, ausschliesslich fuer den Pool-
Bestandsspeicher in Auto: je 30 Sekunden stetige Ein-/Ausschaltbedingung,
120 Sekunden Wiederanlaufsperre nach Aus bzw. Dienststart. Gegenlaeufige
Bedingungen verwerfen die ausstehende Umschaltung. Normales Halten nutzt
weiterhin die vorhandene Speicherhysterese und den aktuellen Sollwert.

Schutzsignale, Freigabeentzug, Aus, ungueltiger Speicherfuehler und abgelaufene
Poolmessung stoppen unverzoegert. Ab 2 K ueber dem wirksamen Sollwert wird
ebenfalls sofort gestoppt. Es gibt keine erzwungene Mindestlaufzeit gegen
Schutzabschaltungen. In Hand greift die neue Automatik nicht ein.

Einspielung am 2026-09-10 um 15:06:53 MESZ, PID 119267.
Backup `/opt/heizung/backups/pool-cycle-20260910`.
253 lokale Tests sowie 18 neue Tests gegen die gepatchten Live-Quellen bestanden,
einschliesslich Integration in Heizanforderung und Pumpenausgang sowie
sofortiger Sperrung bei Druck/STB/Failsafe/Freigabe/Aus/Messwertausfall.
Dashboard um Heizanforderung und Schaltgrund erweitert, zwoelf verwendete
Entitaeten geprueft und die gespeicherte Konfiguration zurueckgelesen.

Nachkontrolle 15:09:00 bis 15:13:17 MESZ, nach Ende der Start-Sperrzeit:
Wiederholte kurze Startbedingungen wurden ueber `einschalt_bestaetigung` und
anschliessendes `warte` verworfen. Heizanforderung, Ladepumpenausgang und
Brennerrueckmeldung blieben dabei durchgehend Aus. Poolmesswert und Sollwert
wechselten weiter (23 Historieneintraege). Ein vollstaendiger neuer Heizzyklus
wurde in diesem Zeitraum noch nicht beobachtet; die Live-Pruefung belegt hier
das Abfangen der kurzen Startimpulse, nicht bereits einen stabilen Langzeitbetrieb.
