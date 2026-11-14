# MQTT-Topic-Struktur

Broker: `mqtt.esrv.center` mit User `vbnet`/`vbnet`. Basis-Pfad: `heizung/...`

## Status & Heartbeat
| Topic | Richtung | Payload | Retain |
|---|---|---|---|
| `heizung/status` | RevPi -> | `online` / `offline` (LWT) | yes |
| `heizung/heartbeat` | RevPi -> | `<sec_uptime>` (alle 30 s) | no |
| `heizung/ha/heartbeat` | HA -> RevPi | beliebig, z.B. Unix-Timestamp (Automation alle 60 s) | no |
| `heizung/failsafe/active` | RevPi -> | `0` / `1` | yes |
| `heizung/failsafe/grund` | RevPi -> | `mqtt_timeout` / `sensor_loss` / ... | yes |
| `heizung/gesamt/active` | RevPi -> | `0` / `1` | yes |
| `heizung/gesamt/vl_soll/state` | RevPi -> | Gemeinsamer Soll-Vorlauf fuer WP1/WP2 | yes |
| `heizung/routing/state` | RevPi -> | JSON mit aktiven Senken, Quellenanzahl, Pool/BWWP-Status | yes |
| `heizung/brauchwasser/ladung_aktiv` | RevPi -> | `0` / `1`, aktuelle Speicherladung ueber gemeinsamen Waermekreis + BW-Ladepumpe | yes |
| `heizung/brauchwasser/grund` | RevPi -> | Regelgrund, z.B. `unter_einschaltschwelle`, `soll_erreicht`, `sensor_bw_oben_ungueltig` | yes |
| `heizung/brauchwasser/state` | RevPi -> | JSON mit Freigabe, Aktivstatus, Temperaturen, Sollwert, Hysterese und Grund | yes |
| `heizung/brauchwasser/system` | RevPi -> | `bestand` oder `bwwp`; Umschaltung erst beim hydraulischen Umschluss | yes |
| `heizung/bwwp/inbetriebgenommen` | RevPi -> | Zweites Sicherheits-Gate fuer die aroSTOR-Ansteuerung | yes |
| `heizung/bwwp/wp_anforderung` | RevPi -> | Sollzustand des potentialfreien Vaillant-Kontakts 1 `PV WP` | yes |
| `heizung/bwwp/heizstab_anforderung` | RevPi -> | Sollzustand des potentialfreien Vaillant-Kontakts 2 `PV WP+EL` | yes |
| `heizung/bwwp/heizgeraet_anforderung` | RevPi -> | Diagnose vom potentialfreien Vaillant-Ausgang 14/15; leer bei fehlendem Eingangswert | yes |
| `heizung/anwesenheit/zuhause/state` | HA -> RevPi | `0` / `1`, aggregierte Haus-Anwesenheit aus HA, retained | yes |
| `heizung/anwesenheit/zuhause_steuerung/state` | RevPi -> | Von der Steuerung zuletzt uebernommene Anwesenheit, leer bei unbekannt | yes |
| `heizung/brauchwasser/abwesenheit/mode/set` | HA -> RevPi | `auto`, `force_on`, `force_off` fuer Brauchwasser-Abwesenheitsfreigabe | yes |
| `heizung/brauchwasser/abwesenheit/mode/state` | RevPi -> | Aktiver Modus der Brauchwasser-Abwesenheitsfreigabe | yes |
| `heizung/brauchwasser/abwesenheit/blockiert` | RevPi -> | `1`, wenn die Abwesenheitslogik die Brauchwasserladung sperrt | yes |
| `heizung/brauchwasser/abwesenheit/grund` | RevPi -> | Begruendung, z.B. `anwesend`, `abwesend`, `fest_ein`, `fest_aus` | yes |
| `heizung/brunnen/active` | RevPi -> | `0` / `1`, Brunnenpumpe/FU aktiv | yes |
| `heizung/brunnen/druck_bar/state` | RevPi -> | Leitungsdruck in bar vom 4-20-mA-Sensor | yes |
| `heizung/brunnen/fu_soll_pct/state` | RevPi -> | Drehzahlsollwert an den FU in Prozent | yes |
| `heizung/brunnen/fluss_l_min/state` | RevPi -> | Momentaner Durchfluss vom Modbus-Flowmeter in L/min | yes |
| `heizung/brunnen/kein_durchfluss_s/state` | RevPi -> | Sekunden seit letztem echten Durchfluss, leer wenn kein frischer Modbuswert vorliegt | yes |
| `heizung/brunnen/abschaltung_in_s/state` | RevPi -> | Restzeit bis Flow-basierter Abschaltung in Sekunden, leer wenn Timer nicht laeuft | yes |
| `heizung/brunnen/grund` | RevPi -> | Regelgrund, z.B. `bereit`, `minderdruck_start`, `regelt`, `maxdruck_erreicht`, `sensor_unplausibel` | yes |
| `heizung/brunnen/state` | RevPi -> | JSON mit Aktivstatus, Druck, FU-Sollwert, Flow, Min/Max/Regeldruck und Grund | yes |
| `heizung/keller_relais/online` | RevPi -> | `1` wenn der zyklische R421B16-Modbus-FC03-Statuspoll erfolgreich ist, sonst `0` | yes |
| `heizung/keller_relais/stoerung` | RevPi -> | `1` bei R421B16-Modbus-Ausfall; HA-Problem-Sensor und Telegram-Trigger | yes |
| `heizung/keller_relais/last_ok_ts` | RevPi -> | Unix-Timestamp des letzten erfolgreichen R421B16-Statuspolls | yes |
| `heizung/keller_relais/error` | RevPi -> | Letzte Fehlermeldung des R421B16-Statuspolls, leer bei OK | yes |
| `heizung/pv/ueberschuss/state` | RevPi -> | `0` / `1`, von HA empfangenes PV-Ueberschuss-Signal | yes |
| `heizung/pv/mangel/state` | RevPi -> | `0` / `1`, von HA empfangenes PV-Mangel-Signal | yes |
| `heizung/freigabe/state` | RevPi -> | JSON mit allen Quellen-/Senkenfreigaben | yes |
| `heizung/freigabe/quellen/<quelle>/state` | RevPi -> | `0` / `1` fuer `oelbrenner`, `wp1`, `wp2`, `bwwp` | yes |
| `heizung/freigabe/senken/<senke>/state` | RevPi -> | `0` / `1` fuer `brauchwasser`, `fbh_eg`, `klima_og`, `nebengeb`, `hk_backup`, `pool` | yes |
| `heizung/regler/<name>/state` | RevPi -> | Reglerparameter, z.B. `mischer_reserve_k` | yes |

## Komponenten-State (RevPi publisht)
| Topic | Payload | Beispiel |
|---|---|---|
| `heizung/wp1/state` | JSON | `{"freigabe": true, "vl_soll": 38.0, "vl_ist": 37.5, "rl_ist": 32.0, "leistung_pct": 65, "modus": "heizen", "stoerung": false}` |
| `heizung/wp2/state` | JSON | s.o. |
| `heizung/bwwp/state` | JSON | s.o. |
| `heizung/mischer/fbh/state` | JSON | `{"position_pct": 60, "vl_soll": 35.0, "vl_ist": 34.8, "hand": false}` |
| `heizung/mischer/klima_og/state` | JSON | s.o. |
| `heizung/pumpe/<name>/state` | JSON | `{"an": true, "hand": false}` |
| `heizung/do/<komponente>/state` | `0` / `1` | Tatsachlich geschriebener Digitalausgang |
| `heizung/klima_og/kuehlung_aktiv` | `0` / `1` | Klima OG laeuft im Brunnen-/Waermetauscher-Kuehlmodus |
| `heizung/di/oelbrenner_wasserdruck_stoerung/state` | `0` / `1` | DI12, Wasserdruckwachter Oelbrenner, NC: `0` = Stoerung |
| `heizung/di/brenner_stoerung/state` | `0` / `1` | DI14, Oelbrenner Stoermeldung; `1` triggert HA-Telegram |
| `heizung/di/brenner_betrieb/state` | `0` / `1` | DI13, Oelbrenner Betriebsmeldung |
| `heizung/di/oelbrenner_stb_stoerung/state` | `0` / `1` | DI15, Sicherheitstemperaturbegrenzer Oelbrenner, NC: `0` = Stoerung |
| `heizung/oelverbrauch/liter/state` | Liter | HA-Energiequelle fuer Oel/Gas-Tab, geschaetzt aus DI13 Betriebsmeldung, 25 kW / 10 kWh/l = 2,5 l/h |
| `heizung/oelverbrauch/kwh/state` | kWh | Energetisches Aequivalent des geschaetzten Oelverbrauchs |
| `heizung/oelverbrauch/aktuell_l_h/state` | L/h | Momentaner Oelverbrauch als HA-Rate-Wert mit `device_class: volume_flow_rate` |
| `heizung/oelverbrauch/aktuell_kw/state` | kW | Momentane Brennerleistung: `25` bei Betriebsmeldung, sonst `0` |
| `heizung/oelverbrauch/aktuell_eur_h/state` | EUR/h | Momentane Kosten auf Basis des aktuellen Dieselpreises |
| `heizung/oelverbrauch/dieselpreis_eur_l/state` | EUR/l | Automatisch aktualisierter Dieselpreis der WEZ/E-Center-Tankstelle Wittenberge als Kostenbasis |
| `heizung/pool/nachspeisung/aktuelle_liter/state` | L | Aktuell gezaehlte Nachfuellmenge waehrend offenem Poolventil |
| `heizung/pool/nachspeisung/letzte_liter/state` | L | Letzte abgeschlossene Pool-Nachfuellmenge |
| `heizung/pool/flockung/kanister/rest_l/state` | L | Restmenge im aktuellen Flockungsmittelkanister |
| `heizung/pool/flockung/kanister/rest_pct/state` | % | Restmenge relativ zur eingestellten Kanistergroesse |
| `heizung/pool/flockung/kanister/verbrauch_ml/state` | ml | Seit letztem Kanisterreset dosierte Menge |
| `heizung/pool/flockung/verbrauch_heute_ml/state` | ml | Heute dosierte Menge |
| `heizung/pool/flockung/verbrauch_tag_ml/state` | mL/d | Rollierender Tagesverbrauch aus den letzten Dosiervorgaengen |
| `heizung/pool/flockung/kanister/reichweite_tage/state` | d | Prognose, wie lange der aktuelle Kanister bei aktuellem Verbrauch reicht |
| `heizung/pool/flockung/kanister/voraussichtlich_leer/state` | Timestamp | Erwartetes Leer-Datum auf Basis des Tagesverbrauchs |
| `heizung/pool/flockung/kanister/warnung` | `0` / `1` | Restmenge unter Warnschwelle; triggert Telegram einmalig |
| `heizung/pool/flockung/kanister/kritisch` | `0` / `1` | Restmenge unter kritischer Schwelle |
| `heizung/pool/heizung/aktiv` | `0` / `1` | Fuehrungs-/Folgeregler fordert die Pool-Pumpengruppe an |
| `heizung/pool/heizung/zieltemperatur/state` | C | Einstellbare Pool-Zieltemperatur |
| `heizung/pool/heizung/isttemperatur/state` | C | Gemessene Pool-Wassertemperatur |
| `heizung/pool/heizung/vl_soll/state` | C | Vom Fuehrungsregler berechnetes Vorlaufsoll |
| `heizung/pool/heizung/regelabweichung/state` | K | Pool-Ziel minus Pool-Ist |
| `heizung/pool/heizung/grund` | Text | Aktueller Regelgrund wie `heizen`, `ziel_erreicht` oder `sensor_unplausibel` |
| `heizung/pool/temperatur/state` | °C | Pooltemperatur am Beckenboden, direkt retained vom ESPHome-Sensor; wird nach 120 s ohne Aktualisierung verworfen |
| `heizung/ao/<komponente>/state` | float | Tatsachlich geschriebener Analogausgang |
| `heizung/<komponente>/hand/mode/state` | `0` / `1` | Handbetrieb aktiv |
| `heizung/<komponente>/hand/value/state` | bool/float | Aktueller Handwert |
| `heizung/temp/<sensorname>/state` | float | `45.2` |
| `heizung/tor/status` | string | Virtueller, kamerabestaetigter Status (`Tor Geschlossen`, `Tor Oeffnet`, `Tor Offen`, `Tor Schliesst`, `Kamerapruefung ausstehend`) |
| `heizung/tor/state` | JSON | Persistenter Torzustand, Ziel, Sperrzeit und letzte Kamerabestaetigung |
| `heizung/tor/gesperrt` | bool | `1` bis die 30-s-Fahrt abgelaufen und die Position per Kamera bestaetigt ist |
| `heizung/anforderung/<kreis>/aktuell` | JSON | `{"vl_soll": 42, "aktiv": true, "quelle": "ha"}` (vom RevPi rueckgespiegelt) |

Wichtig: `fbh_eg`, `klima_og`, `nebengeb`, `hk_backup` und `pool` sind Senken
am gemeinsamen Gesamtwaermekreis. WP1/WP2 werden nicht fest einer Senke
zugeordnet; beide koennen jede aktive Senke bedienen.

## Command-Topics (HA -> RevPi)
| Topic | Payload | Aktion |
|---|---|---|
| `heizung/anforderung/fbh_eg/set` | JSON `{"vl_soll": 42, "aktiv": true}` | Anforderung von HA |
| `heizung/anforderung/klima_og/set` | JSON | dito |
| `heizung/anforderung/nebengeb/set` | JSON | dito |
| `heizung/anforderung/hk_backup/set` | JSON | Heizkoerper-Backup OG als Senke am Gesamtwaermekreis |
| `heizung/anforderung/pool/set` | JSON | Pool als Senke am Gesamtwaermekreis |
| `heizung/anforderung/bwwp/set` | JSON | dito |
| `heizung/anforderung/<kreis>/aktiv/set` | `0` / `1` | Direkter HA-MQTT-Switch fuer Anforderung |
| `heizung/anforderung/<kreis>/vl_soll/set` | Zahl | Direkter HA-MQTT-Number fuer Sollwert |
| `heizung/<komponente>/hand/set` | JSON `{"hand": true, "wert": 80}` | Hand-Modus aktivieren mit Wert |
| `heizung/<komponente>/hand/auto` | leer | Hand-Modus deaktivieren |
| `heizung/freigabe/quellen/<quelle>/set` | `0` / `1` | Waermequelle erlauben/sperren |
| `heizung/freigabe/senken/<senke>/set` | `0` / `1` | Heizkreis/Senke erlauben/sperren |
| `heizung/regler/mischer_reserve_k/set` | Zahl `0..15` | Aufschlag auf hoechste Senkenanforderung |
| `heizung/regler/wp_parallel_ab_aktive_kreise/set` | Zahl `1..10` | Fallback: ab wie vielen aktiven Senken beide WPs laufen duerfen, falls keine kW-Anforderung vorliegt |
| `heizung/regler/brauchwasser_soll_c/set` | Zahl `30..70` | Abschalttemperatur der aktuellen Brauchwasserladung |

Home Assistant schaltet die Gebaeudeanforderungen automatisch ueber die
MQTT-Discovery-Schalter der RevPi-Steuerung:
`sensor.heizanforderung_eg_prozent` und `sensor.heizanforderung_og_prozent`
werden in HA in eine JSON-Anforderung umgerechnet. Neben `aktiv` und
`vl_soll` wird `leistung_kw` uebertragen. Der RevPi entscheidet damit anhand
der aktuellen Aussentemperatur und der WP-Leistungskurve, ob eine oder beide
Waermepumpen freigegeben werden.

Beispiel:

```json
{"aktiv":true,"vl_soll":30,"leistung_kw":6.7,"quelle":"ha_leistungsbedarf"}
```

Rueckmeldungen:

| Topic | Einheit | Bedeutung |
|---|---:|---|
| `heizung/anforderung/<kreis>/leistung_kw/state` | kW | aktuell uebernommene Leistungsanforderung dieses Kreises |
| `heizung/gesamt/waermebedarf_kw/state` | kW | Summe der aktuell freigegebenen aktiven Senken |
| `heizung/gesamt/wp_einzelleistung_kw/state` | kW | interpolierte Leistung einer WP bei aktueller Aussentemperatur |
| `heizung/gesamt/wp_parallel_schwelle_kw/state` | kW | Schaltschwelle fuer Parallelbetrieb aus `parallel_ab_pct` |
| `heizung/regler/brauchwasser_hysterese_k/set` | Zahl `1..20` | Einschaltdifferenz unterhalb des Sollwerts |
| `heizung/regler/brauchwasser_kessel_reserve_k/set` | Zahl `0..30` | Kessel-/Vorlaufaufschlag fuer schnelle Oelbrenner-Brauchwasserladung |
| `heizung/regler/brunnen_min_druck_bar/set` | Zahl `0..9.5` | Unterschreiten startet Brunnenpumpe/FU |
| `heizung/regler/brunnen_max_druck_bar/set` | Zahl `0.2..10` | Ueberschreiten stoppt Brunnenpumpe/FU |
| `heizung/regler/brunnen_regeldruck_bar/set` | Zahl `0..10` | Konstantdruck-Sollwert bei offenem Verbraucher |
| `heizung/regler/brunnen_fu_start_pct/set` | Zahl `0..100` | Start-Sollwert beim Anlaufen der Brunnenpumpe |
| `heizung/regler/brunnen_fu_max_pct/set` | Zahl `0..100` | Obere FU-Grenze fuer Inbetriebnahme/Leistungsschutz |
| `heizung/regler/brunnen_kp_pct_pro_bar/set` | Zahl `0..200` | Proportionalverstaerkung in Prozent je bar Druckabweichung |
| `heizung/regler/brunnen_fu_ramp_up_pct_s/set` | Zahl `1..500` | Maximale Erhoehung des FU-Sollwerts pro Sekunde |
| `heizung/regler/brunnen_fu_ramp_down_pct_s/set` | Zahl `1..1000` | Maximale Reduzierung des FU-Sollwerts pro Sekunde |
| `heizung/regler/brunnen_fu_stop_ramp_down_pct_s/set` | Zahl `1..500` | Sanfte Abschaltrampe in Prozent pro Sekunde, bevor die FU-Freigabe weggenommen wird |
| `heizung/regler/brunnen_flow_min_l_min/set` | Zahl `0..20` | Darunter gilt der Flowmeter als kein echter Durchfluss |
| `heizung/regler/brunnen_flow_timeout_s/set` | Zahl `10..1800` | So lange kein Durchfluss -> Brunnenpumpe/FU stoppt |
| `heizung/regler/brunnen_flow_stop_tolerance_bar/set` | Zahl `0..2` | Flow-Stop-Timer erst ab Regeldruck minus Toleranz |
| `heizung/regler/pool_flockung_nachdosierung_min_l/set` | Zahl `1..10000` | Mindestmenge fuer laufende Flockungs-Nachdosierintervalle beim Pool-Nachfuellen |
| `heizung/regler/pool_flockung_kanister_ml/set` | Zahl `100..50000` | Kanistergroesse fuer den Flockungsmittel-Restzaehler |
| `heizung/regler/pool_flockung_warnung_ml/set` | Zahl `0..50000` | Warnschwelle fuer Telegram und HA-Problem-Sensor |
| `heizung/regler/pool_flockung_kritisch_ml/set` | Zahl `0..50000` | Kritische Schwelle fuer HA-Problem-Sensor |
| `heizung/pool/flockung/kanister/reset` | leer/`1` | Kanisterzaehler nach Wechsel auf eingestellte Kanistergroesse zuruecksetzen |
| `heizung/pv/ueberschuss/set` | `0` / `1` | HA setzt PV-Ueberschuss; kein physischer RevPi-DI |
| `heizung/pv/mangel/set` | `0` / `1` | HA setzt PV-Mangel; kein physischer RevPi-DI |
| `heizung/tor/oeffnen_ganz/cmd` | leer | Oeffnen ueber den angeschlossenen Ganz-Taster, sofern die letzte Kamerabestaetigung nicht bereits `offen` lautet |
| `heizung/tor/oeffnen_halb/cmd` | leer | Derzeit gesperrt, weil das Halb-Relais nicht angeschlossen ist |
| `heizung/tor/schliessen/cmd` | leer | Schliessen ueber denselben Ganz-Taster, sofern die letzte Kamerabestaetigung nicht bereits `geschlossen` lautet |
| `heizung/tor/position_bestaetigt/cmd` | `offen` / `geschlossen` | Position nach visueller Pruefung bestaetigen; waehrend der 30-s-Fahrt unzulaessig |
| `heizung/tor/ganz/cmd` | leer | Legacy-Alias fuer `oeffnen_ganz` |
| `heizung/tor/halb/cmd` | leer | Legacy-Alias fuer `oeffnen_halb` |
| `heizung/heizkurve/set` | JSON `{"stuetzpunkte":[{"aussen":-12,"vl":45}, ...]}` | Heizkurve aktualisieren |
| `heizung/failsafe/force` | `0`/`1` | Failsafe manuell forcieren (Test) |

Freigabe-Regel: Eine HA-Anforderung wird nur verarbeitet, wenn die zugehoerige
Senke freigegeben ist. Eine Waermequelle wird nur verwendet, wenn ihre Freigabe
gesetzt ist. Startdefaults: Oelbrenner und FBH-EG erlaubt, WP1/WP2/BWWP/Pool
gesperrt bis zum bewussten Haken in HA.

Brauchwasser-Regel: Die aktuelle Speicherladung ist keine HA-Anforderung,
sondern ein eigener Regler. Wenn `freigabe/senken/brauchwasser` gesetzt ist,
der obere Speicherfuehler plausibel ist und unter
`brauchwasser_soll_c - brauchwasser_hysterese_k` faellt, erzeugt die Steuerung
eine interne Waermeanforderung am gemeinsamen Waermekreis. Dadurch koennen
Oelbrenner und/oder freigegebene Haupt-WPs die Ladung bedienen. `DO02`
Ladepumpe Brauchwasser laeuft nur, wenn mindestens eine Quelle den gemeinsamen
Waermekreis bedient; `DO01` Brenner wird nur bei freigegebenem Oelbrenner
temperaturgefuehrt angefordert. Nach dem Umschluss fuehrt unsere Steuerung die
aroSTOR ueber zwei potentialfreie Kontakte auf DO05/DO22 und die externen
Speicherfuehler. AO03 bleibt Reserve. Die Zentralheizung unterstuetzt bei
Unterschreiten der konfigurierten Speichertemperatur; der Heizstab wird
standardmaessig nur bei PV-Ueberschuss angefordert. Bei unplausiblem Fuehlerwert
fallen alle BWWP-Anforderungen ab.

Brunnen-Konstantdruck: Die Brunnenpumpe sitzt im Keller und wird lokal ueber
FU geregelt. Ein 4-20-mA-Drucksensor 0-10 bar liefert `brunnen_druck`; der
FU bekommt `brunnen_fu_soll` als Analogausgang; der FU ist so skaliert, dass
`0 %` den FU stoppt. `brunnen_pumpe_freigabe` ist eine optionale zusaetzliche
Run-/Sicherheitsfreigabe. Sinkt der Druck unter
`brunnen_min_druck_bar`, startet die Pumpe. Im Betrieb regelt der FU-Sollwert
auf `brunnen_regeldruck_bar`. Steigt der Druck ueber
`brunnen_max_druck_bar`, wird ueber `brunnen_fu_stop_ramp_down_pct_s` weich
bis auf `0 %` heruntergefahren und erst dann die FU-Freigabe abgeschaltet,
weil kein Verbraucher mehr offen ist und der 100-l-Druckspeicher gefuellt ist.
Zusaetzlich liest die Hauptsteuerung den ESPHome-Wasserzaehler lokal per
Modbus. Wenn der Momentandurchfluss laenger als
`brunnen_flow_timeout_s` unter `brunnen_flow_min_l_min` bleibt, wird mit
Regelgrund `kein_durchfluss_stop` ebenfalls weich heruntergefahren, auch wenn
der Druck den Maxdruck nicht erreicht.
Ein eigener Laufzeitfehler greift, wenn die Pumpe bereits hoch geregelt ist,
der Druck aber trotzdem unter `brunnen.low_pressure_no_flow_max_pressure_bar`
liegt und gleichzeitig kein Durchfluss erkannt wird. Das ist der Fall
"Wassersaeule abgebrochen"; die Steuerung faehrt den FU weich herunter,
sperrt fuer `brunnen.low_pressure_no_flow_retry_interval_s` und versucht danach
automatisch einen Wiederanlauf.

## Klima OG Kuehlmodus

Wenn `klima_og.kuehlung_enabled` aktiv ist, die Senke `klima_og` freigegeben
ist und eine Klima-OG-Anforderung mit VL-Soll unter
`klima_og.kuehlung_max_vl_soll_c` anliegt, vergleicht die Steuerung
`klima_og_vl` mit dem Sollwert. Liegt der Vorlauf trotz geschlossenem
Heizmischer ueber Soll plus Hysterese, wird Klima OG aus dem Heizrouting
genommen und stattdessen der Brunnen-/Waermetauscher-Kreis aktiviert:

- `mischer_klima_og_pct` wird auf `0 %` gesetzt.
- `pumpe_klima_og`, `brunnen_mv` und `brunnen_pumpe_freigabe` werden aktiv.
- `brunnen_fu_soll` bekommt mindestens den Brunnen-Startwert, danach regelt die
  Brunnenlogik den Druck weiter.

Der Default ist absichtlich `kuehlung_enabled: false`, damit beim ersten
Deployment nicht ungewollt der volle Brunnenstrang oeffnet. Fuer ein spaeteres
Regelventil kann statt des reinen Magnetventils ein eigener Stellwert ergaenzt
werden.

Der RevPi publiziert die Direktzustande zurueck:

- `heizung/anforderung/<kreis>/aktiv/state`
- `heizung/anforderung/<kreis>/vl_soll/state`

## WLAN-Aussentemperatur aus Home Assistant

Die HA-Automation `heizung_aussentemperatur_wlan_an_revpi` sendet den Wert von
`sensor.terasse_aussentemperaturwlan_temperatur` bei Aenderung, HA-Start und
minuetlich auf `heizung/ha/aussentemperatur/state` (QoS 1, retained). Vorlage:
`homeassistant/automations/aussentemperatur_wlan.yaml` (einzelne Automation,
nicht zusaetzlich zur bereits installierten Automation laden).

```json
{"temperature_c":15.2,"observed_at":1790837762.925116,"sent_at":1790838452.275598}
```

Zeitstempel sind UTC-Unixsekunden. `observed_at` bleibt der urspruengliche
HA-Meldezeitpunkt; erneutes Senden verjuengt den Messwert nicht. Zulaessig sind
-40 bis +60 Grad Celsius, maximal sechs Stunden Messwertalter und drei Minuten
Transportalter. Die getrennte Sendezeit verhindert, dass eine alte retained
Nachricht nach RevPi-Neustart als frischer Transport gewertet wird. Explizit
ungueltige HA-Werte werden als `{"available":false}` gesendet. Andere fehlerhafte
Nachrichten erneuern den letzten gueltigen Wert nicht.

Der RevPi verwendet gueltige HA-Werte fuer die Heizkurven-/Failsafe-Auswertung
und die aussentemperaturabhaengige Waermepumpen-Leistungsberechnung. Bei Ausfall
bleibt der bisherige lokale Aussenfuehler der Rueckfall; fehlen beide Quellen,
gelten die unveraenderten vorhandenen Fallback-Einstellungen.

Rueckmeldungen kommen ausschliesslich vom RevPi:

- `heizung/temp/aussen/state`: tatsaechlich verwendeter Wert.
- `heizung/temp/aussen/availability`: `online` oder `offline`.
- `heizung/temp/aussen/quelle`: `ha_wlan`, `lokal` oder `ungueltig`.
- `heizung/temp/aussen/diagnose`: Wert, Quelle und urspruenglicher HA-Meldezeitpunkt.

Der physische RTD-Snapshot wird nicht veraendert. Sender und Rueckmeldung
verwenden getrennte Topics, damit keine Rueckkopplung entsteht.

## Home Assistant Auto-Discovery
Der Service publisht beim Start unter `homeassistant/...` die Discovery-Configs
mit `retain=true`. Bei Topic-Aenderungen alte Discovery zuerst raeumen
(`MQTT Explorer` oder via Code-Migration).

Beispiel `homeassistant/sensor/heizung_aussen/config`:
```json
{
  "device": {"identifiers": ["heizung-haupt"], "name": "Heizung Hauptsteuerung"},
  "name": "Aussentemperatur",
  "unique_id": "heizung_aussen",
  "state_topic": "heizung/temp/aussen/state",
  "unit_of_measurement": "C",
  "device_class": "temperature",
  "expire_after": 120
}
```

## CPU-LEDs

Die RevPi-Connect-4-internen LEDs werden direkt ueber `RevPiLED`/`core.A1..A5`
gesetzt:

| CPU | LED | Bedeutung |
|---|---|---|
| Haupt + Keller | A1 | Heartbeat: wechselt pro Zyklus blau/gelb |
| Haupt + Keller | A2 | Verbindung zur anderen CPU: gruen ok, gelb Start/Warten, rot kein aktueller Modbus-Watchdog |
| Haupt | A3 | MQTT-Broker verbunden: gruen/rot; bei aktivem `keller_relais`: R421B16-Modbus-Verbindung gruen/rot |
| Haupt | A4 | Home-Assistant-Heartbeat: gruen ok, gelb optional/fehlt, rot wenn als Pflicht konfiguriert und fehlt |
| Haupt | A5 | Failsafe: gruen normal, rot aktiv |
| Keller | A3-A5 | aus |

Der Keller-RevPi publiziert keine eigenen MQTT-Regelwerte. Er laeuft als
Modbus-TCP-I/O-Slave; alle MQTT-Status-/Reglerwerte kommen von der
Hauptsteuerung.
