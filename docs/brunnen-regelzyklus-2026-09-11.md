# Traege Brunnenregelung am 2026-09-11

## Befund

Der Nutzer meldete ueber 5 bar und verzoegertes Herunterregeln. HA-Historie:
Spitze 5,01 bar um 22:20:57 MESZ. Bei etwa 3,7 bar um 22:20:39 begann der
Regler bereits zu reduzieren. Der Sollwert sank bis zur Druckspitze von
99,9 auf 60,6 Prozent, jedoch mit deutlichen Pausen im schnellen Ablauf.
Das Ausgangs-HA-Signal wird nur im Heiztakt publiziert und darf nicht allein
als Zeitmessung der physischen Ausgangsschreibvorgaenge interpretiert werden.

Wirksame, persistierte Parameter vor und nach der Korrektur:

- Einschaltgrenze 3,3 bar, Regeldruck 3,7 bar, Maximaldruck 5,5 bar.
- Kp 2, Rampe auf/ab je 6 Prozent pro Sekunde, Abschaltrampe 25 Prozent/s.
- Keine dieser Vorgaben und keine Handvorgabe wurde veraendert.

Die abweichenden Werte in settings.yaml sind nicht die wirksamen Werte, weil
der bestehende Regler-StateStore die gespeicherten Bedienparameter einliest.

Die Hauptschleife wartete seriell auf Pool-Prodino und Pumpengruppen-I/O.
Beide Pfade meldeten wiederholte Netzwerkfehler. Die Wartezeiten hielten auch
die schnelle Brunnenregelung an. Die Pool-Speicher-Schaltbestaetigung vom
Vortag selbst verwendet Zeitstempel, keine blockierenden Wartebefehle.
Die blockierenden I/O-Aufrufe standen bereits in der gesicherten Live-Datei
vor den Pool-Messwert- und Taktschutzkorrekturen.

## Korrektur

Pool-Prodino sowie Pumpengruppen schreiben und lesen jetzt in jeweils einem
separaten asyncio-Task. Pro Pfad gibt es hoechstens einen laufenden Auftrag,
keine anwachsende Warteschlange und keine parallelen Zugriffe auf denselben
Client. Neue Auftraege erhalten Kopien der jeweils aktuellen Ausgangswerte.
Fertige Ergebnisse werden im schnellen Ablauf uebernommen. Ungueltige oder
abgelaufene Pool-Eingangsdaten werden nicht als frisch weiterverwendet.

Beim Beenden werden die Tasks zuerst abgebrochen und vollstaendig abgewartet,
bevor die vorhandenen all-off-Befehle ausgefuehrt werden. Keine Pumpenfreigabe,
kein Sicherheitskontakt und kein Entlueftungsventil wurde fuer Tests erzwungen.
Andere Netzpfade, insbesondere der fuer die Brunnenpumpe erforderliche
Keller-I/O-Pfad, wurden nicht blind umgebaut.

Zusaetzlich publiziert `heizung/brunnen/zyklus/state` alle zehn Sekunden
Sollzyklus, Mittelwert, Maximum, Anzahl und Anzahl langsamer Zyklen. Die
Statistik misst den echten Abstand zwischen den Brunnen-Regelberechnungen,
vor der Begrenzung des Regel-dt.

## Einspielung und Nachweis

- Nur gezielter Patch der Live-Hauptdatei, keine Vollsynchronisierung des
  umfangreich geaenderten lokalen Repositories.
- Backup: `/opt/heizung/backups/brunnen-fastlane-20260911`.
- Dienstneustart am 2026-09-11 um 22:30:43 MESZ, PID 125695, NRestarts 0.
- 259 lokale Tests bestanden, davon sechs neue Hintergrund-I/O-Tests.
- 43 gezielte Tests gegen die gepatchten Live-Quellen bestanden, einschliesslich
  Brunnen-Handbetrieb, Anlauf-/Fehlerschutz und Entlueftung. Im Staging wurde
  wie im Projekt `asyncio_mode=auto` gesetzt.
- Erste vier Live-Messfenster: Mittel 101,3 bis 101,4 ms, Maximum 119,0 bis
  126,2 ms, jeweils 99 Zyklen und keine Zyklen ueber 200 ms. Die Netzwerkfehler
  der Nebenmodule bestanden gleichzeitig weiter.
- In dieser Messung stand die Brunnenpumpe. Sie belegt die beseitigten
  Blockaden, noch nicht das hydraulische Verhalten bei einem neuen Lastsprung.
- Weitere passive Beobachtung 22:32:55 bis 22:34:35: zehn neue 10-Sekunden-
  Fenster plus letzter Retain-Wert, Mittel 101,2 bis 101,4 ms, Maximum
  120,2 ms, keine langsamen Zyklen. Druck 3,475 bis 3,544 bar, FU durchgehend
  0 Prozent. Rohdaten: `tmp/brunnen-timing-after-20260911.json`.

## Verbleibende Halbe-Sekunde-Aussetzer und zweite Korrektur

Nach der Pool-Netzmigration wurden erneut einzelne Zyklen von 532-534 ms
beobachtet. Die neue Abschnittsmessung `CycleTiming` protokolliert nur
langsame Durchlaeufe, einschliesslich eventueller Verzoegerungen waehrend
des Wartens auf den naechsten Zyklus.

Messbelege auf der laufenden Steuerung:

- 23:24:13: Startinitialisierung 725,0 ms, davon Keller-Relais-Schreiben
  513,1 ms. Das ist ein bestaetigter weiterer Wartepfad, aber fuer sich
  kein Nachweis fuer die spaeteren periodischen Aussetzer.
- 23:29:45: regulaerer Durchlauf 531,1 ms, davon **Rasen-Statusabfrage
  504,5 ms**. Das ist der direkte Beleg fuer einen gemeldeten Aussetzer.
- Die Bewaesserungs-Statuspruefung ist bei diesem Board ein bestaetigtes
  Schreib-Echo des aktuellen Zustands, keine separate Sensorabfrage.

Auch Keller-Heizungsrelais und Rasenbewaesserungs-I/O laufen jetzt als je
ein begrenzter Hintergrundauftrag. Pro Client keine parallelen Auftraege
und keine wachsende Warteschlange. Keller schreibt und liest sequenziell;
der Gesundheitszeitstempel stammt vom abgeschlossenen Statuslesen.
Rasen schreibt zuerst den angewandten Ausgangswert und fuehrt danach
Blink-/Statuspruefung aus. MQTT-Start und -Stopp setzen im Hauptprogramm
nur den persistierten Laufzustand; physische Schreibbefehle gehen ueber
denselben I/O-Auftrag. Damit kann kein konkurrierender alter Statusbefehl
einen spaeter abgeschlossenen Stopp ueberschreiben.

Alle vier Hintergrundauftraege werden beim Beenden zuerst abgebrochen und
vollstaendig abgewartet. Die bisherigen Abschaltbefehle folgen danach.
Der direkte Keller-RevPi-Pfad fuer Brunnen-Sensorik und FU bleibt bewusst
unveraendert. Pool-Zieladresse 10.1.20.46, Sicherheitsgrenzen, Reglerwerte
und Handvorgaben ebenfalls unveraendert; settings.yaml bytegleich zum Backup.

- 271 lokale Tests bestanden, einschliesslich verzogerter Statusabfragen,
  Schreib-/Lesefehler, Stopp waehrend Statusabfrage und geordneter Beendigung.
- 75 gezielte Tests gegen die final vorbereiteten Live-Quellen bestanden.
- Finaler Dienststart 23:36:21 CEST, PID 127180, active, NRestarts 0.
- Backups unter /opt/heizung/backups/cycle-trace-20260911,
  /opt/heizung/backups/keller-background-20260911 und
  /opt/heizung/backups/rasen-background-20260911.
- Nur passende Patches auf den Live-Stand angewandt; keine komplette
  Synchronisierung des umfangreich abweichenden lokalen Repositories.
- Ein erster Beobachter wurde vor der finalen Nachmessung verworfen;
  nur die Messung nach dem letzten Dienststart gilt als Abschlussnachweis.

### Finale Live-Messung 23:36:47 bis 23:41:48 CEST

- 300,6 Sekunden passive Beobachtung, 29 vollstaendige frische
  Zehn-Sekunden-Fenster mit insgesamt 2890 Regelzyklen.
- Mittelwerte 100,8-101,1 ms, absolutes Maximum **111,1 ms**,
  **kein Zyklus ueber 200 ms**. Auch kein langsamer Durchlauf im
  Abschnittsprotokoll seit dem finalen Dienststart.
- Zwei Bewaesserungs-Timeouts wurden im Hintergrund protokolliert. Sie
  blockierten die schnelle Regelung nicht mehr. Die Ursache der gelegentlich
  fehlenden Relaisantwort ist damit nicht als repariert behauptet.
- 552 Brunnen-Zustandsmeldungen: realer automatischer Pumpenstart 23:37:36
  bei 3,3 bar, Ende 23:38:25 bei rund 3,72 bar wegen fehlendem Durchfluss.
  Beobachteter Druckbereich 3,29375-3,88125 bar, maximale FU-Vorgabe 50,59
  Prozent. Keine Ventile fuer einen Test geoeffnet, kein Hochlasttest.
- Pool und Keller-Relais am Messende online, letzte Rueckmeldungen rund
  1,2 bzw. 2,2 Sekunden alt. Dienst aktiv, keine automatischen Neustarts.
- Rohdaten: `tmp/fast-loop-final-20260911.json`; reproduzierbarer passiver
  Beobachter `tmp/probe_fast_loop_final.py`.
