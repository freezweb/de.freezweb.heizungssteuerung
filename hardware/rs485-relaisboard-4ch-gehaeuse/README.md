# Gehaeuse fuer 4-Kanal RS485 Relaisboard

Dieses Gehaeuse ist fuer das alte Amazon-Modul:

- Produkt: `1 Stueck 4 Kanal Relay Modul Board STM8S103F3 Kommunikation Mikrocontroller RS485`
- Amazon-ASIN: `B07NQBCHDV`
- Platinenaufdruck: `Relay Board-4 V1.06`
- Relais: `SRD-12VDC-SL-C`
- Schaetzmass aus Listing: ca. `78 x 77 x 18 mm`

## Dateien

- `relay_board_4ch_case.py` erzeugt die STL-Dateien parametrisch.
- `relay_board_4ch_base.stl` ist die isolierende Grundplatte mit vier Zentrierstiften und vier Aussen-Schnapphaken.
- Es wird bewusst nur ein Unterteil erzeugt. Kein Deckel, damit Relais, Klemmen, LEDs und Taster frei bleiben.

## Druck

- Material: PETG empfohlen, PLA geht fuer Innenraum/Test.
- Layer: 0,2 mm.
- Wandlinien: 3.
- Infill: 20-30%.
- Support: nicht noetig.
- Die Platine wird ohne Schrauben eingesetzt.
- Das Unterteil hat Kunststoff-Fuesse, damit die Platinenunterseite keinen Kontakt zu Metall bekommt.
- Die Zentrierstifte nutzen die vorhandenen Platinenbohrungen nur zur Positionierung.
- Die eigentliche Rastung erfolgt von aussen ueber vier Schnapphaken an den freien Eckbereichen.

## Nachmessen vor dem finalen Druck

Die Board-Aussenmasse und die Clip-Positionen sind aus Foto/Listing abgeleitet. Vor produktiver Montage bitte einmal pruefen:

- Platine: `BOARD_X` und `BOARD_Y`
- Lochpositionen: `HOLES`
- Zentrierstift-Durchmesser: `PIN_R`
- Schnapphaken: `SNAP_W`, `SNAP_OVERLAP`, `SNAP_CLEARANCE`

Wenn das Board zu stramm oder zu locker sitzt, in `relay_board_4ch_case.py` nur die Werte oben anpassen und das Script erneut ausfuehren:

```powershell
py -3 hardware\rs485-relaisboard-4ch-gehaeuse\relay_board_4ch_case.py
```

## Elektrischer Hinweis

Das Board selbst wird mit `12 V DC` versorgt. Die Relaiskontakte koennen das `24 V AC` Gardena-Ventil schalten. Das Gehaeuse ist nicht fuer 230 V ausgelegt.

## RS485-Testaufbau

- Beim aktuell verwendeten USB-RS485-Adapter ist die A/B-Beschriftung auf der Platine vertauscht.
- Fuer diesen Adapter gilt im Testaufbau daher: A und B gekreuzt anschliessen.
- Verifiziert am 2026-07-28: Nach dem Tausch kommen die Pakete sowohl am Waveshare-RS485-Gateway als auch am USB-RS485-Adapter an.
- Die Bus-Beschriftung der Relaisplatine selbst bleibt nach Aufdruck/Anschlussplan zu behandeln; der Tausch gilt fuer den USB-Testadapter.
- Waveshare-Gateway: `10.1.20.197`, TCP-Port `26`, seriell `9600 8N1`.
- Fuer dieses Board funktioniert der Waveshare-kompatible FC05-Befehlssatz sauber:
  - Relais 1 EIN: `01 05 00 00 FF 00 8C 3A`
  - Relais 1 AUS: `01 05 00 00 00 00 CD CA`
  - Relais 4 AUS: `01 05 00 03 00 00 3D CA`
- FC05 wurde am 2026-07-28 in beide Richtungen geprueft:
  - Waveshare -> RS485 -> Board: gesendete Frames kamen mit gueltigem Echo zurueck.
  - USB-RS485 -> RS485 -> Waveshare: Frames kamen am Waveshare bytegleich an.
- Die Amazon-FC06-Beispielbefehle sind fuer die Steuerung nicht die Referenz. Sie erzeugten im laufenden Aufbau gemischte/ueberlagerte Antworten, waehrend FC05 sauber arbeitet.
- Auf dem Bus kann dauerhaft Zusatzverkehr durch den Kommunikationsblinker auf Relais 4 auftreten (`01 05 00 03 FF/00 ...`). Das ist Diagnoseverkehr der Hauptsteuerung und kein Protokollfehler.
