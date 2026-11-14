# Raumgeführte Heizkreis-Kaskade

Stand: 21.10.2026. Die bisherige reine Außentemperatur-Heizkurve ist ersetzt.
Die bestehende Automation-ID bleibt erhalten:
`heizung_heizkreise_witterungsgefuehrte_vorlaufanforderung`.
Alias: **Heizung Heizkreise Raumgeführte Kaskade**. Keine zweite Schreibinstanz.

## Zuständigkeit

1. Vier EG-Raum-PIDs und sechs native OG-Regler bleiben unverändert und führen
   ihre Raumventile. Ihre eigenen Sollwerte werden nicht geändert.
2. Der langsame HA-Führungsregler bewertet Raumfehler und Ventilauslastung.
   Er verändert nur `input_number.heizung_vl_fbh_eg` und
   `input_number.heizung_vl_hk_backup`.
3. Der vorhandene Anforderungssender überträgt diese Werte wie bisher an RevPi.
   Der schnellere vorhandene Mischerregler ist der Folgeregler; Wärmequellenwahl,
   Reserve, Brennerschutz und Freigaben bleiben in der Hauptsteuerung.

Der Führungsregler ist ein begrenzter schrittweiser Integralregler
(Trim/Respond), kein zusätzliches schnell wirkendes Raum-PID.
Er erhöht nicht einfach den Vorlauf auf die höchste Raumtemperatur.

## Regelverhalten

| Kreis | Arbeitsbereich | Schritt | Durchgehend bestätigte Bedingung |
|---|---|---|---|
| FBH EG | 25–35 °C | 0,5 K | 10 Minuten |
| Heizkörper OG | 30–55 °C | 0,5 K | 5 Minuten |

- Anheben: mindestens ein aktiver Raum mehr als 0,3 K zu kalt und dessen
  gemeldetes Ventil mindestens 85 % offen.
- Absenken: alle aktiven Räume höchstens 0,2 K unter Soll und das weiteste
  Ventil unter 60 %, oder alle aktiven Räume mehr als 0,3 K über Soll.
- Dazwischen halten. Geschlossene, kalte Räume erzwingen allein keine Anhebung.
- Anhebung nur bei aktivem Heizkreis und Pumpen-Ausgangsbefehl EIN, einem
  Folgeregler-Istwert mindestens Soll minus 1 K und Keller-Zulauf mindestens
  Soll plus 2 K. Andernfalls steht die Ursache im Status; es wird kein
  aufgestauter Integralbedarf gesammelt.
- Bei Zieländerung, Richtungswechsel, Messlücke oder Neustart beginnt die
  Bestätigungszeit erneut. Keine nachgeholten Schritte nach Unterbrechungen.
- Die Obergrenzen 35/55 °C entsprechen den bisherigen konservativen Kurven.
  Unterhalb des Arbeitsbereichs erfolgt keine sprunghafte Anhebung.
  Im Automatikbetrieb wird ein Wert oberhalb der Obergrenze auf diese begrenzt.
- Kein Zwangsöffnen von Raumventilen, keine Pumpen- oder Brennerbefehle aus HA.
  Warmwasser/Zirkulation dienen weiterhin der Gesamtdiagnose, nicht als
  Ersatz-Speicherfühler oder als zusätzlicher Raumheizungsregler.

## Messbasis und Ausfallverhalten

`sensor.heizung_kaskade_eingang` übernimmt das geprüfte Paket
`heizung/anlage/state` mit ursprünglichen Quellaltern. Paketablauf nach 90 s;
die bereits geltenden Einzelmesswert-Fristen bleiben bestehen.
Ein gleichbleibender Mischerwert ist allein kein Nachweis frischer Kommunikation.

Ungültige Raum-/Ventil-/Rohrwerte, unbekannte Freigaben und nicht bestätigte
Ventilbefehle sperren die Anpassung; der vorhandene Vorlauf-Sollwert bleibt
erhalten. Keine Ersetzung fehlender Werte durch Null. Ein HA-Ausfall bleibt
Aufgabe des bestehenden RevPi-Failsafes.

Aktive Handvorgaben an Mischer/Pumpen/Relais und pausierte EG-Raumwriter sperren
die gemeinsame Anpassung. Ausgeschaltete native Raumregler sind ausgeschlossen;
unbekannte Betriebszustände gelten als Datenlücke.

## Bedienung und Rückfall

Die Automation läuft jede Minute zur Sekunde 15. Der bisherige
Außentemperatur-Trigger ist entfernt; Außentemperatur ist nicht mehr der
alleinige oder parallele Vorlauf-Schreiber.

Für manuelle Vorlaufwerte diese Automation ausschalten; Anforderungssender und
Raumregler eingeschaltet lassen. Der verbleibende Vorlaufwert bleibt bestehen.
Die Diagnose-Entitäten melden nach 180 s ohne Aktualisierung nicht verfügbar.

Die Gesamtanlagenansicht zeigt pro Kreis Führungsstatus, größte Raumabweichung
und weitestes Raumventil. Positionen bleiben gemeldete/geschätzte Werte,
keine Messung des Heizkreis-Volumenstroms.

Quellen:
- `homeassistant/templates/heizkreis_kaskade.jinja`: getestete Entscheidungslogik.
- `homeassistant/automations/heizkreise_heizkurven.yaml`: vollständige installierbare
  Automation unter bestehender ID (JSON-Syntax ist gültiges YAML).
- Haus-Projekt `tmp/cascade_20261021.py`: Vorbereitung, echte HA-Template-Tests,
  Live-Kollektorprüfung und gesicherte Aktivierung.
- Belege und vorherige Automation: `tmp/cascade-20261021/`.

37 Fehler-/Grenzfalltests und eine 31-Minuten-Simulation im HA-Template-System
prüfen u.a. Schritte erst nach 10/20/30 Minuten, Anti-Windup, Handbetrieb,
fehlende Daten, Begrenzungen und Neustarts. Ein thermischer Langzeitnachweis
und die physische Ursache der Vorlaufunterversorgung bleiben offen.
