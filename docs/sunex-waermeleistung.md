# SUNEX: Wasserseitige Waermeleistungsanzeige

Stand 2026-11-14. Anzeige in `/dashboard-heizung/heizung` unter Bereich C,
im SUNEX-Popup sowie in `/dashboard-heizung/nexus`. Die separate
Heizungssteuerung bleibt unveraendert; diese Erweiterung sendet keine Busbefehle.

## Berechnung und Grenze

`P [kW] = 1.163 * Q [m3/h] * (SUNEX Auslass - SUNEX Einlass) [K]`.
Wasser-Naeherung, kein geeichter Waermezaehler. Positive Werte bedeuten
Waermeeintrag, negative Werte Waermeentzug, auch bei Abtauung.
Bilanzgrenze ist die Waermepumpe vor Leitungsverlusten; nicht ausschliesslich
die im Wohnhaus ankommende Leistung oder ein einzelner Pool-/Heizkreis.
Unbekannte Glykolmischungen erfordern eine andere Waermekapazitaet.

`input_number.sunex_volumenstrom_annahme` ist eine manuelle, konstante
Volumenstromannahme. Default0 bedeutet unbekannt: dann bleibt die Leistung
unavailable, nicht0kW. Auch mit positivem Wert bleibt die Anzeige als
Schaetzung gekennzeichnet. Aenderungen der Hydraulik koennen Q veraendern.
Die 4.02m3/h Eingabeobergrenze stammt aus dem Pumpen-Maximum und wird
ausdruecklich nicht als laufender Volumenstrom eingesetzt.

Die VEVOR LPS25-8BP-180:60W,8m-Einstellung und1-Zoll-Rohr allein liefern
keinen Betriebspunkt. Kein fiktiver Q-Wert wurde voreingestellt.
Fehlende/ungueltige Temperaturen, Busalter>=120s oder nicht bestaetigter
Stroemungskontakt sperren die Berechnung. Der Kontakt ist kein Durchflussmesser.

Quelle zum Messprinzip: [ista FAQ](https://www.ista.com/at/kontakt-service/faq/).

## Dateien und Betrieb

- `homeassistant/packages/sunex_heat_output.yaml`: reine Anzeigesensoren/Annahme.
- `tools/sunex_heat_output_dashboard.py`: idempotente, strukturierte Ergaenzung des Live-Dashboards.
- `tests/test_sunex_heat_output.py`: Berechnung, negative Leistung, Ausfaelle, Isolation.
- Live-Datei `/config/packages/sunex_heat_output.yaml`; config check und
  input_number/template reload ohne HA-Neustart.
- Originaldashboard und Deployment-Belege im Haus-Workspace unter
  `tmp/heat-output-20261114`. Ruecknahme: nur neues Paket aus include entfernen,
  beide Domains reloaden und ausschliesslich die neuen Dashboardelemente entfernen.

Folgeauftrag14Nov: Nutzer verlangt vorlaeufig67L/min minus20Prozent.
Konfiguriert3.22m3/h (exakt3.216, Helferschritt0.01). Bus bei Ruecklesen
wieder verfuegbar, berechneter Wert29.58kW; keine Bestaetigung echter Leistung.
Der reale Volumenstrom und damit die physische Genauigkeit bleiben ungeprueft.
Keine Wiederanlaufversuche waehrend des vom Nutzer bestaetigten Stromumbaus.

Spaeterer Plausibilitaetseinwand des Nutzers (18kW Nennleistung): Annahme3.22
wieder entfernt. Bei9K wurden33.7kW berechnet, ohne realen Volumenstromnachweis.
Aktueller Helfer0=unbekannt, Anzeige --kW. Keine18kW-Kappung oder fingierte
Durchflusskalibrierung. Obige3.22/29.58-Werte sind nur historische Testbelege.
