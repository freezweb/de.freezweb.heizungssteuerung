# Pool-Prodino: falsche Zieladresse

## Lesend verifiziert am 11.09.2026, ca. 23:00 CEST

- RevPi-Livekonfiguration: `pool_prodino.host: 10.1.1.146`, Modbus TCP 502, Unit 1.
- Diese Adresse antwortet nicht. RevPi meldet `No route to host`; ARP bleibt
  `INCOMPLETE`. Die Route ist direkt ueber bridge0, Quelladresse 10.1.1.159.
- Der vorhandene UniFi-Clientbestand vom 09.09. und die aktuelle historische
  Clientansicht nennen fuer MAC `00:08:dc:53:09:73` die Adresse `10.1.1.128`.
- Aktuelle ARP-Pruefung auf dem RevPi bestaetigt genau diese MAC an 10.1.1.128.
- Eine reine FC03-Leseabfrage an 10.1.1.128:502 liefert Unit 1,
  Firmwareversion 2, Uptime 1826174 Sekunden, Relaismaske 0, Eingangsmaske 15.
  Keine Relais wurden durch die Diagnose geschrieben.
- Historischer Anschluss: Switch-Keller, MAC 74:ac:b9:ae:a4:8b, Port 4.
  Der Switch ist aktuell online und Port 4 meldet Link mit 100 Mbit/s.
- Die Firmware versucht DHCP zuerst; 10.1.1.146 ist nur der Fallback.
  UniFi zeigt keine feste IP-Zuweisung fuer den Client. Das beweist nicht,
  ob auf dem separaten DHCP-Server eine Reservierung existiert.

## Zeitlicher Zusammenhang

- Erster Pool-Kommunikationsfehler im Journal des 09.09.: 03:51:32.
  Das passt zeitlich zur dokumentierten naechtlichen Netzwerkstoerung.
- Entlueftungslogik erst um 09:16:15 eingespielt.
- Der Pool-Konfigurationsblock ist identisch mit dem Backup vor diesem
  Eingriff: /opt/heizung/backups/brunnen-airpurge-20260909-091612/settings.yaml.
- Der aktive Modbus-Client stammt unveraendert vom Juli; die falsche Ziel-IP
  wurde nicht durch den Entlueftungs-Patch gesetzt.
- Die genaue DHCP-Neuvergabe ist ohne DHCP-Protokoll nicht datiert. Bewiesen
  ist die falsche aktuelle Zieladresse, nicht der Mechanismus der Aenderung.

## Umstellung nach ausdruecklichem Benutzerauftrag

Der Benutzer hat danach den Wechsel ins IoT-VLAN, eine feste DHCP-Zuordnung
auf der pfSense und die einmalige Anpassung der Hauptsteuerung beauftragt.

- Switch-Keller (USMINI, 10.1.3.125), Port 4: Name `Pool-Prodino`, untagged
  IoT VLAN 20, tagged VLANs blockiert. Uplink und andere Ports unveraendert.
  UniFi-Netzwerk-ID: `694c50d86ee69349f33dc225`.
- pfSense 10.1.0.1, Interface `opt3` / `ix0.20`, Netz 10.1.20.0/24:
  MAC 00:08:dc:53:09:73 fest auf **10.1.20.46**, Hostname `pool-prodino`.
  Die Adresse liegt ausserhalb des dynamischen Bereichs 10.1.20.100-200.
- PfSense-Konfigurationsvergleich: nur `dhcpd` und `revision` geaendert;
  nach Herausrechnen dieser einen Reservierung ist DHCP exakt unveraendert.
  Der generierte ISC-DHCP-Hostblock enthaelt MAC und fixed-address korrekt.
- RevPi `/opt/heizung/config/settings.yaml`: ausschliesslich
  `pool_prodino.host` von 10.1.1.146 auf **10.1.20.46** geaendert. Strukturierter
  YAML-Vergleich und Vorher-SHA256 verhindern weitere Konfigurationsaenderungen.
  Dienst um 23:10:30 CEST neu gestartet, PID 126671, active, NRestarts 0.
  Keine Codeaenderung, keine geaenderten Reglerwerte oder Handvorgaben.

## Bestaetigte Wiederkehr

- 23:11:07: DHCPREQUEST fuer die alte Adresse auf ix0.20; pfSense antwortet
  DHCPNAK (wrong network), danach DISCOVER/OFFER/REQUEST/ACK fuer 10.1.20.46.
- Aktueller pfSense-ARP-Eintrag bestaetigt die MAC an 10.1.20.46 auf ix0.20.
- Mehrere vollstaendige Modbus-FC03-Antworten direkt vom RevPi: Unit 1,
  Firmware 2, laufende Uptime, Relais 0, Eingaenge 15.
- Home Assistant seit 23:11:10: Prodino online, Schwimmer wieder bekannt,
  Nachspeisegrund `pool_voll`, Ventil-Ist aus, keine Relaisabweichung.
- Kein Vor-Ort-Neustart erforderlich. Der Pool-Switchport hat kein PoE.
  Der spaeter vorgeschlagene Rueckwechsel und die 60-Sekunden-Lease wurden
  nicht ausgefuehrt, da die neue Adresse bereits automatisch uebernommen war.
- Die mitgelieferte Ethernet-DHCP-Bibliothek sendet auch Renew-Anfragen per
  Broadcast. Ein VLAN-Wechsel muss daher nicht bis Lease-Ende warten; die
  angenommene Notwendigkeit einer Stromunterbrechung war nicht bestaetigt.
- Kein absichtlicher Ventil-/Dosierpumpen- oder hydraulischer Lasttest.
  Die Firmware wurde nicht veraendert; ihr DHCP-Fehlerfallback bleibt die
  alte Default-Netz-Adresse und ist im IoT-Netz nicht nutzbar.

## Nachmessung

- Erste passive 75-Sekunden-Messung: Pool-Zeitstempel ueber 75 Sekunden
  fortgeschrieben, zuletzt rund 2,4 Sekunden alt; Online-Status 1, Relais 0,
  Abweichung 0. Seit Wiederkehr keine Pool-Warnung im Dienstjournal.
- Reglerparameter weiterhin Kp 2, Rampe hoch/runter je 6 Prozent/s.
- Sieben frische Druckregler-Zeitfenster: Mittel 101,1-105,7 ms, sechs
  Fenster mit Maximum unter 122 ms; ein einzelner Zyklus 532,5 ms. Damit
  ist keine vollstaendige Aussetzerfreiheit der Gesamtsteuerung bewiesen.
- Rohdaten: `tmp/pool-iot-validation-first-20260911.json`. Im ersten
  Messskript zaehlte `health_samples` nur neue Online-Publikationen. Da
  unveraenderte Werte nicht erneut publiziert werden, ist dessen
  `all_online=false` kein Offline-Nachweis; der enthaltene aktuelle
  Online-Wert und die laufenden Zeitstempel sind massgeblich. Das Skript
  beruecksichtigt fuer die Wiederholungsmessung auch den Retained-Startwert.
- Wiederholungsmessung, ebenfalls 75 Sekunden: Online true, Zeitstempel
  erneut 75 Sekunden fortgeschrieben, keine Relaisabweichung. Acht neue
  Druckregler-Zeitfenster, davon sieben ohne langsamen Zyklus; ein weiterer
  Ausreisser mit 533,7 ms. Die Ursache dieser verbleibenden Verzoegerungen
  ist nicht untersucht; die Pool-Erreichbarkeit ist davon unabhaengig
  wiederhergestellt. Rohdaten `tmp/pool-iot-validation-final-20260911.json`.

## Backups und Zugriff

- pfSense: `/root/pool-iot-20260911-config-before.xml`, Modus 0600.
- RevPi: `/opt/heizung/backups/pool-iot-20260911/settings.yaml`.
- Switch: `tmp/pool-port-before-20260911.json` im Haus-Projekt.
- UniFi- und pfSense-Zugang ueber die vorhandenen Bitwarden-Eintraege und
  Windows Credential Manager; keine neuen Zugangsdaten erzeugt.
- Lokale Hilfen im Haus-Projekt: `tmp/Invoke-PoolUnifi.ps1`,
  `tmp/pool-iot-reservation.php`, bestehend `tmp/pfsense-20260909/Invoke-LanzPfSense.ps1`.
- Live-Modbus jetzt ausschliesslich 10.1.20.46:502, Unit 1, erreichbar vom
  RevPi 10.1.25.10 ueber dessen bestehende Route via 10.1.25.1.
