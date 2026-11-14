# Automatische Entlüftung über den Poolzulauf

Die Brunnenpumpe entlüftet bei Luftblasenverdacht über das bestehende
Pool-Nachfüllventil. Der Stadtwasserzähler ist daran nicht beteiligt.

## Nachgewiesener Verlauf am 09.09.2026

- 08:58:59: Bewässerungsventil manuell geöffnet, vorher rund 0,9 bar.
- 08:59:13: Druck zunächst auf 0,14 bar gefallen.
- 08:59:25: Druck auf 1,53 bar gestiegen.
- 08:59:37: Bewässerungsventil geschlossen.
- 09:00:04: 3,70 bar, anschließend normale Pumpenabschaltung.

## Ablauf

Aktivierung über `brunnen.entlueftung.enabled` in `config/settings.yaml`.
Bei mindestens 15 Sekunden mit Druck <= 1 bar, FU >= 80 Prozent und
Durchfluss <= 2 L/min wird das Poolventil zusätzlich automatisch angefordert.
Pool-Modbus und Durchflussdaten müssen aktuell sein. Handbetrieb an Ventil
oder Brunnenpumpe verhindert bzw. beendet den Eingriff; Handwerte werden nicht
verändert.

Bei mehr als 1 bar über drei Sekunden endet die zusätzliche Ventilanforderung.
Eine reguläre Poolnachfüllung bleibt davon unabhängig. Nach maximal 60 Sekunden
oder bei Kommunikations-/Sensorfehler wird abgebrochen und die Pumpe mit der
konfigurierten Stopprampe heruntergefahren. Die bestehende Fehlerbehandlung
wartet danach standardmäßig fünf Minuten vor einem Wiederanlauf.

Entlüftungsversuche erfolgen frühestens nach fünf Minuten erneut, maximal drei
Mal innerhalb einer Stunde. Versuchszeitpunkte und Wartezeit werden in
`state/brunnen_entlueftung.json` gespeichert und überstehen einen Neustart.
Ein Neustart setzt keine laufende Ventilanforderung fort.

Das tatsächliche Poolventil wird weiterhin vom PoolController ausgewertet:
eingefülltes Brunnenwasser wird wie eine externe Nachfüllung gezählt und bei
der Flockungsmittelnachdosierung berücksichtigt. Start, Erfolg und Abbruch
verwenden die bestehende Telegram-Meldung über `heizung/brunnen/event`.
Während des Versuchs lautet der Regelgrund `entlueftung_poolventil`.

Die bisherige Fehlerabschaltung ist jetzt bis zum Stillstand verriegelt:
Das Unterschreiten der 80-Prozent-Erkennungsschwelle beim Herunterfahren hebt
den Fehler nicht mehr auf. Einzelne Durchflussimpulse bei Druck <= 1 bar gelten
nicht mehr als erfolgreiche Wiederherstellung.

## Einspielung 09.09.2026

Auf RevPi107273 aktiviert um 09:16:15. Nur der Entlüftungs-Patch am laufenden
Hauptprogramm und das neue Modul wurden eingespielt; abweichende lokale
Brauchwasser-Änderungen wurden nicht mit ausgerollt. Backup:
`/opt/heizung/backups/brunnen-airpurge-20260909-091612`.

53 gezielte Tests lokal und 18 Tests gegen die vorbereitete Live-Version auf
dem RevPi bestanden. Dienst nach Neustart aktiv, keine automatischen Neustarts.
Die abschließende physische Poolventilprüfung war wegen der vom Betreiber
gemeldeten Switch-Updates nicht möglich: Pool-Prodino `10.1.1.146:502` antwortete
noch nicht. Die Entlüftung bleibt bei fehlender Verbindung gesperrt und wird
nach Wiederkehr aktueller Modbus-Daten automatisch verfügbar.
