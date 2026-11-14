# Heizungsdruck, Handbetrieb und MQTT-Anzeigen

Stand: 2026-09-09, nach Live-Einspielung.

## Verbindliche Bedienprioritaet

- Fehlender Heizungswasserdruck schaltet die Heizwasserpumpen im Automatikpfad aus.
- Eine ausdrueckliche Handvorgabe hat fuer diese Pumpen Vorrang: Hand Ein bleibt Ein,
  Hand Aus bleibt Aus. Die Drucksperre loescht keine Handvorgabe.
- Bei Rueckkehr zu Auto greift ein weiterhin bestehender Druckmangel sofort wieder.
- Dies ist kein Trockenlaufschutz im Handbetrieb. Die Bedienperson muss dort den
  Wasserstand bzw. Druck selbst beruecksichtigen.
- Die bestehende harte Brenner-Sicherheitskette (Wasserdruck/STB) bleibt unveraendert.
- Brunnen- und Poolfilterpumpen liegen in anderen Wasserkreisen und werden nicht
  durch den Heizungsdruckkontakt gesperrt.

Erfasst werden die vorhandenen Lade-, Neben-, Poolheizungs-, FBH-, Klima- und
Backup-Heizwasserpumpen sowie die Pumpenkomponenten der aktiv konfigurierten
dezentralen Pumpengruppen und Keller-Relaisgruppen. Zukuenftige Gruppen muessen
mit korrekter Pumpenkomponente im I/O-Mapping und in der Gruppenkonfiguration
angelegt werden. Eine Netzwerkstoerung kann das Abschalttelegram verhindern;
Software-Ausgaenge sind keine unabhaengige, verdrahtete Sicherheitskette.

## Nachgewiesener MQTT-Fehler

`MqttBridge.publish()` hatte Werte bereits vor dem Versand im Duplikatcache
gespeichert, auch bei fehlender Verbindung oder fehlgeschlagenem Versand.
Nach Wiederverbindung blieb dieser Cache erhalten. Der Broker konnte dadurch
alte Retain-Werte fuer Betrieb und Stoerungen behalten, waehrend sich laufend
aendernde Temperaturwerte wieder aktualisierten.

Korrektur:

- Keine Sendung und kein Duplikatcache-Eintrag ohne Verbindung.
- Cache nur bei erfolgreichem Paho-Publish-Aufruf aktualisieren.
- Cache bei Verbindungsabbruch und erfolgreicher Wiederverbindung ersetzen.
- Ein gleichzeitig laufender Publish-Aufruf darf den neuen Cache nicht befuellen.
- Aktuelle zyklische Zustaende werden nach Wiederverbindung erneut veroeffentlicht.

## Beobachtungen

- Vor der Netzunterbrechung gegen 03:52 Uhr taktete der Kessel etwa zwischen
  44 und 56 Grad C.
- Nach der Datenluecke fiel der aufgezeichnete Kesselvorlauf von etwa 50,4 Grad C
  gegen 06:56 Uhr auf rund 43 Grad C gegen 09:30 Uhr. Die Anzeige eines
  durchgehend laufenden Brenners war deshalb nicht verlaesslich.
- Um 09:30 Uhr direkt aus dem RevPi-Prozessabbild: I_12 (Druck OK) aus,
  I_13 (Brennerbetrieb) aus. Auch HA meldete inzwischen Druckstoerung.
- Um 09:35:00 Uhr meldete HA wieder Druck OK und Brenneranforderung; das war
  vor dem MQTT-Fix-Dienstneustart gegen 09:35:43 Uhr.
- Danach direkte Betriebsmeldung wieder ein. Kesselvorlauf 40,4 Grad C um
  09:38:09 Uhr, 41,4 Grad C um 09:38:39 Uhr, 63,7 Grad C um 09:44:17 Uhr.
- Ein genauer Beginn und die physische Ursache der Druckstoerung sind aus der
  lueckenhaften Historie nicht bewiesen. Manometer, Druckkontakt und Verdrahtung
  muessen bei erneutem Auftreten gegengeprueft werden. Keine Schutzkontakte
  wurden ueberbrueckt und keine Sollwerte geaendert.

## Pruefung und Einspielung

- Vier neue MQTT-Regressionstests scheitern mit dem alten Live-Modul.
- Korrigiertes Live-Staging: 21 MQTT/Oelzaehler-Tests bestanden.
- Pumpenregel-Staging gegen die Live-Quellen: 10 gezielte Tests bestanden.
- Vollstaendige lokale Testsuite nach beiden Korrekturen: 209 bestanden.
- Live-Dienst nach letzter Einspielung aktiv, MainPID 112783, NRestarts 0.
- Backups auf dem RevPi:
  `/opt/heizung/backups/mqtt-reconnect-20260909-0938` und
  `/opt/heizung/backups/pump-pressure-auto-20260909`.
- Nur MQTT-Modul und gezielter Pumpen-Prioritaets-Patch eingespielt. Andere lokale
  Aenderungen an der Hauptsteuerung wurden nicht mit ausgerollt.
- Kein realer Druckmangel und kein Pumpen-Handstart fuer Tests ausgeloest.
