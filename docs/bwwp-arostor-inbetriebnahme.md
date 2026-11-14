# Vaillant aroSTOR VWL BM 290/4 - Anschluss und Inbetriebnahme

## Sichere Uebergangsphase

Bis zum hydraulischen Umschluss bleibt `brauchwasser.system: bestand` aktiv.
Die bestehende Speicherladung ueber DO02 und den gemeinsamen Waermekreis wird
dabei nicht veraendert. Die aroSTOR-Ausgaenge bleiben durch zwei unabhaengige
Software-Gates aus:

1. `brauchwasser.system: bwwp`
2. `brauchwasser.bwwp.inbetriebgenommen: true`

Beide Werte werden erst nach abgeschlossener Verdrahtungs-, Sensor- und
Hydraulikpruefung gesetzt.

## Elektrischer Anschluss

Die beiden externen Vaillant-Eingaenge verlangen potentialfreie Kontakte.
24 V von der RevPi-Steuerung duerfen dort nicht direkt eingespeist werden.

| Steuerung | Zwischenstufe | aroSTOR | Funktion |
|---|---|---|---|
| DO05 | K-BWWP1, Spule 24 VDC | Eingang 1 | `PV WP`: Waermepumpe anfordern |
| DO22 | K-BWWP2, Spule 24 VDC | Eingang 2 | `PV WP+EL`: Waermepumpe und Heizstab anfordern |
| +24 V Steuerung | Vaillant Kontakt 14/15 | DI16 | externe Heizgeraeteanforderung, nur Diagnose |
| RTD02 | PT1000 oben | neuer Speicher oben | fuehrender Speicherfuehler |
| RTD04 | PT1000 unten | neuer Speicher unten | Schichtung und Diagnose |
| DO02 | Koppelrelais/Schuetz nach Pumpentyp | Ladepumpe Waermetauscher | Zentralheizungsunterstuetzung |

Empfohlen sind schmale Koppelrelais mit 24-VDC-Spule, Freilaufbeschaltung und
mindestens einem galvanisch getrennten Schliesser. Die Relaisspulen erhalten
ihre Versorgung aus der Steuerung; nur die potentialfreien Schliesserkontakte
werden mit den Vaillant-Eingaengen verbunden. Auf den Steuereingangsklemmen
darf weder 24 V noch 230 V anliegen.

## Fuehrende Regelung

Unsere PT1000-Fuehler und Sollwerte sind fuehrend. Die aroSTOR-Elektronik bleibt
fuer Kompressorschutz, Mindeststillstandszeiten, Heizstab-STB und interne
Temperaturgrenzen verantwortlich.

- Unter Brauchwasser-Soll: Kontakt 1 fordert die BWWP an.
- Unter `zentral_start_c`: Zentralheizung und Ladepumpe unterstuetzen.
- Die Zentralunterstuetzung bleibt bis `zentral_stop_c` aktiv.
- Unter `heizstab_start_c` und bei PV-Ueberschuss: Kontakt 2 fordert den
  Heizstab zusaetzlich an.
- Ohne PV bleibt der Heizstab standardmaessig gesperrt. Eine thermische
  Notfallgrenze kann bewusst aktiviert werden.
- Ausgang 14/15 der aroSTOR wird nur angezeigt und beeinflusst die fuehrende
  Regelentscheidung nicht.
- Bei unplausiblem oberen Speicherfuehler fallen beide aroSTOR-Anforderungen
  und die Zentralunterstuetzung ab.

## Vaillant-Einstellungen

Am Geraet muss die PV-Funktion fuer beide potentialfreien Eingaenge aktiviert
und deren Zieltemperatur sinnvoll begrenzt werden. Kontakt 1 ist fuer normalen
Waermepumpenbetrieb vorgesehen, Kontakt 2 fuer Waermepumpe plus Elektroheizung.
Die eingestellten Vaillant-Grenzen muessen oberhalb unserer normalen Sollwerte
liegen, damit unsere Steuerung fuehrt, aber weiterhin als harte Obergrenze
wirken kann.

Offizielle Unterlage:
[Vaillant Installations- und Wartungsanleitung aroSTOR](https://kontakt.vaillant.de/downloads-1/anleitungen-1/arostor-2/0020213087-03-1443099.pdf)

## Interne Konsole passiv untersuchen

Die offizielle Dokumentation nennt keinen externen eBUS-, Modbus- oder
RS485-Anschluss. Der interne Anschluss zwischen Hauptplatine und Bedienkonsole
wird daher erst nach dem Einbau passiv untersucht:

1. GND, Versorgung und Logikpegel bei ausgeschaltetem und eingeschaltetem
   Geraet bestimmen.
2. Alle Signalleitungen hochohmig mit Logikanalysator mitschneiden, ohne sie zu
   treiben.
3. Aufzeichnungen fuer Standby, Temperaturanzeige, Sollwertaenderung,
   Kompressor, Heizstab und Fehlerzustand vergleichen.
4. Framing, Richtung, Pruefsumme und Skalierung reproduzierbar dekodieren.
5. Nur gelesene Werte in MQTT veroeffentlichen.
6. Schreibzugriffe erst nach separater Risikopruefung und hinter einem
   standardmaessig deaktivierten Feature-Flag testen.

Vor der Pegelmessung darf weder ein USB-UART noch ein ESP direkt an den
Konsolenanschluss angeschlossen werden.

## Umschaltpruefung

1. Relais bei abgezogenen Vaillant-Steckern einzeln per Handbetrieb pruefen.
2. An jedem Relaiskontakt mit Ohmmeter potentialfreies Oeffnen/Schliessen
   bestaetigen.
3. PT1000 oben und unten auf plausible Werte und richtige Zuordnung pruefen.
4. Kontakt 1 anschliessen und einen reinen BWWP-Testlauf ausloesen.
5. Kontakt 2 nur mit deaktivierter Heizstab-Leistung bzw. kontrollierter
   Lastaufnahme pruefen.
6. Ausgang 14/15 auf DI16 pruefen; er darf keinen Regelbefehl ausloesen.
7. Zentralheizungsunterstuetzung und DO02 separat pruefen.
8. Erst danach beide Software-Gates auf BWWP-Betrieb setzen.
