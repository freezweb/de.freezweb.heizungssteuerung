# Poolkanister aus Grocy uebernehmen

Stand: 03.10.2026. Produkt 170, `Flockungsmittel Superflock 10 l`.

## Ablauf

Der HWR-Pi prueft neue Grocy-Ausbuchungen etwa jede Minute. Ein nicht storniertes,
nicht verdorbenes `consume` von genau einer Einheit aktiviert einen neuen
10-Liter-Kanister in der Heizungssteuerung. Dies ersetzt den dortigen
Kanisterbestand durch 10000 ml; es addiert keine zweite Dose und startet keine
Pumpe. Bestehende Tagesdosierung, Sollwerte und Zeitplaene bleiben unveraendert.

Die Uebernahme wartet, bis die Dosierpumpe erreichbar und aus ist. Sie verwendet
die vorhandenen HA-Dienste fuer Kanistergroesse und Kanisterreset. Wie beim
manuellen Kanisterwechsel beginnt damit ein neuer kanisterbezogener
Verbrauchszaehler. Die Historie in HA bleibt erhalten.

Die Waschmittelstation wurde zuvor live geprueft: Deren Scanner aktiviert den
angebrochenen Kanister direkt; dort bleibt der Bestand in Grocy in Millilitern
und wird erst pro Dosierung verbraucht. Beim Pool bleibt hingegen die bereits
bestehende vollstaendige Ausbuchung in Grocy erhalten. Der neue Dienst liest
Grocy ausschliesslich und bucht dort niemals ein zweites Mal ab. Er erfasst
sowohl Scanner-Ausbuchungen als auch direkte Ausbuchungen in der Grocy-UI.

## Schutz vor Doppelbuchungen

- Grocy-Log-ID und unveraenderte Stock-ID werden gespeichert.
- Vor dem nicht idempotenten Reset wird dessen Versuch atomar und mit fsync
  protokolliert. Nach Timeout oder Prozessabbruch wird nur die Rueckmeldung
  abgeglichen; ein unklarer Reset wird nicht wiederholt.
- Storno vor Uebernahme: keine Uebernahme. Storno nach Uebernahme: Prueffall,
  Telegram-Meldung und Pause weiterer Bestandsuebernahmen. Bereits dosierte
  Fluessigkeit wird nicht rechnerisch durch einen blinden Reset rueckgebucht.
- Mehrere neue Kanister, Mengen ungleich einer Einheit, wiederholte Stock-ID
  oder mehr als 24 Stunden alte neue Buchungen erfordern eine Pruefung.
- Ein fehlendes/ungueltiges Journal fuehrt zum Abbruch, nie zum Replay der
  gesamten Grocy-Historie.
- Uebernahme oder Kommunikation laenger als 15 Minuten blockiert: Telegram.
- Keine SQLite-Datenbank angelegt oder benutzt. Der Dienst nutzt HA/Grocy-APIs
  und ein kleines atomares JSON-Ausfuehrungsjournal, keine eigene Bestands-DB.

## Bereits erledigte Buchung

Grocy-Log 4518, Stock-ID `x6a90072c6bb51`, vom 02.10.2026 wurde vor Installation
bereits manuell uebernommen. Diese Buchung ist als erledigt importiert und darf
nicht erneut zuruecksetzen. Die 300-ml-Leitungsbefuellung ist bereits vom
10-Liter-Kanister abgezogen; danach erfolgte normale automatische Dosierung.

## Installation und Zugang

- Host: HWR-Raspberry, 10.1.20.158, vorhandener Scanner-Pi.
- SSH: Bitwarden-Eintrag `f9458bdc-2b5b-4e2f-a500-b4b0008f75c4`; aktuellen
  Benutzernamen aus dem Eintrag verwenden, nicht den alten Anzeigenamen.
- Hostkey: `SHA256:Tn0n8Y1NQ3mqGFCAgCPUU3mJhewk9tPZkVGkBgtU1QY`.
- Programm: `/usr/local/bin/pool_grocy_sync.py`.
- Systemd: `pool-grocy-sync.service` und `pool-grocy-sync.timer`.
- Journal: `/var/lib/pool-grocy-sync/state.json`, Verzeichnis 0700, Dateien 0600.
- HA-Zugang: `/etc/pool-grocy-sync.json`, 0600; Token nur zur Laufzeit aus der
  vorhandenen HomeAssistant-Konfiguration uebertragen, keine Secrets im Repo.
- Grocy-Zugang wird ohne Ausfuehrung des Scanners aus dessen vorhandenen
  Konstanten geladen. Die Quelle bleibt `/usr/local/bin/grocy-scanner.py`.
- HA: `http://10.1.20.2:8123`; Grocy: `http://10.1.200.101:9283`.
- Telegram-Pruefmeldungen: bestehende HA-Anbindung, Gruppe `-4649956506`.
- Kein Neustart von Scanner oder Heizungsdienst erforderlich.

## Pruefung und Betrieb

Tests: `python -m unittest discover -s tests -p test_pool_grocy_sync.py -v`.
20 Tests lokal und auf dem HWR-Pi bestanden, einschliesslich dessen Python 3.7.
Die initiale Python-3.7-Inkompatibilitaet beim Lesen von AST-Konstanten wurde
vor Aktivierung des Timers korrigiert; dabei fand kein Bestandsreset statt.

Bei Inbetriebnahme wurde der echte HA-Zugriff geprueft und nach dem ersten
Dienstlauf gleicher Kanisterbestand und gleicher Reset-Zeitpunkt bestaetigt.
Ein echter neuer Kanister wurde fuer den Test weder ausgebucht noch fingiert.
Die erste kuenftige echte Ausbuchung bleibt der reale End-to-End-Abnahmepunkt.

Status: `systemctl status pool-grocy-sync.timer` und
`journalctl -u pool-grocy-sync.service --since today`.
Zum Abschalten ausschliesslich `systemctl disable --now pool-grocy-sync.timer`;
das veraendert weder Bestand noch laufende Dosierung. Journal niemals loeschen,
um Fehler zu beheben. Prueffaelle mit Grocy-Log, aktuellem HA-Reset-Zeitpunkt und
Kanisterbestand abgleichen, sichern und gezielt aufloesen.

Belege im Haus-Projekt unter `tmp/pool-grocy-auto-20261003/`, inklusive
Live-Scannervergleich, Deployment, Testergebnissen und wiederholter Timerpruefung.
