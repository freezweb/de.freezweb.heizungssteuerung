# Angebotsanfrage GC / Viereck: Hydraulik WP-Umbau

Stand: 2026-08-14, Revision 2.1

Lieferadresse / Baustelle: **19309 Lanz**

Diese Anfrage beschreibt die vollständige Zielanlage mit zwei
18-kW-Monoblock-Wärmepumpen, bestehendem Ölkessel, bestehender
Brauchwasserbereitung, Poolheizung, Brunnenkühlung, Wohnhaus,
Nebengebäude und fünf getrennten Gewächshauskreisen. Maßgeblich ist der
A2-Hydraulikplan
[`hydraulik-schema-gesamtanlage-a2-2026-08-14-r20.pdf`](../output/pdf/hydraulik-schema-gesamtanlage-a2-2026-08-14-r20.pdf).

GC / Viereck soll die aufgeführten Artikel, VPE, Lieferzeiten und die
Lieferung nach 19309 Lanz bepreisen. Gleichwertige Alternativen bitte nur
zusätzlich, jeweils mit Hersteller, Artikelnummer und technischen Daten.

## 1. Anlagenstruktur

| Bereich | Verteiler | Abgänge |
|---|---|---|
| VB-A Hauptkeller | 3-fach DN25 | A1 FBH EG, A2 HK-Backup OG, A3 Klima/Kaltwasser OG |
| VB-B Heizungsraum | 3-fach DN32 | B1 Zuführung Haus, B2 Pool-Primär, B3 Nebengebäude |
| VB-C WP/Gewächshaus | 3-fach DN32 | C1 WP1, C2 WP2, C3 Zuführung Gewächshaus |
| VB-D Gewächshaus | 6-fach DN32 | D1-D3 Pflanztische, D4 Fußboden, D5 Lufterhitzer, ein Reserveabgang verschlossen |

Gesamtbedarf: **14 gemischte Pumpengruppen**, davon fünf DN32 und neun DN25.
Jede Gruppe benötigt Pumpe, 3-Wege-Mischer, Antrieb, Absperrung,
Wärmedämmung und eine wirksame Rückflussverhinderung.

## 2. Festgelegte Verteiler und Pumpengruppen

| Pos. | Menge | Hersteller / KBN | Ausführung / Zuordnung |
|---|---:|---|---|
| H01A | 1 | COSMO `C3V3` | 3-fach-Verteiler DN25, thermisch getrennt, VB-A |
| H01B | 2 | COSMO `C3V323` | 3-fach-Verteiler DN32, thermisch getrennt, VB-B und VB-C |
| H01C | 1 | COSMO `C3V326` | 6-fach-Verteiler DN32, thermisch getrennt, VB-D |
| H01D | 1 | passend zu `C3V326` | Blind-/Endset samt Dämmabschluss für den sechsten Reserveabgang |
| H02A | 9 | COSMO `C3PGMC625` | Gemischte Pumpengruppe DN25, CPH 2.0 6-25, Kvs 5,6; B3, A1-A3, D1-D5 |
| H02B | 5 | COSMO `C3PGM32C632` | Gemischte Pumpengruppe DN32, CPH 2.0 6-32, Kvs 10,3; C1-C3, B1, B2 |
| H02C | 14 | Lieferumfang/Ergänzung | Stellmotor 230 V, 3-Punkt, Laufzeit etwa 120-140 s/90°, falls nicht enthalten |
| H02D | 14 | Lieferumfang/Ergänzung | Wirksame Schwerkraftbremse/Rückflussverhinderer, falls nicht enthalten |
| H02E | 1 Satz | COSMO | Wandhalter, Konsolen, Dämmungen, Verteileranschlüsse, Dichtungen und Endstücke für alle vier Verteiler |

Bitte schriftlich bestätigen, welche Positionen H02C/H02D bereits im
Lieferumfang der Pumpengruppen enthalten sind. Sie dürfen nicht doppelt
berechnet werden.

## 3. Dimensionierungsgrundlage

| Leistung | ΔT 5 K | ΔT 7 K | ΔT 10 K |
|---:|---:|---:|---:|
| 18 kW | 3,10 m³/h | 2,21 m³/h | 1,55 m³/h |
| 36 kW | 6,19 m³/h | 4,42 m³/h | 3,10 m³/h |

Die etwa 22 m lange Sammelstrecke VB-C zu VB-B ist auf **DN32** zu
dimensionieren. Der 1-Zoll-Anschluss der Wärmepumpen wird erst lokal über
kurze Flexstücke adaptiert. Kleinere Leitungen dürfen nur als
Alternativangebot mit nachvollziehbarer Druckverlustrechnung für 36 kW und
dem tatsächlichen WP-Auslegungsvolumenstrom angeboten werden.

## 4. Rohrsystem-Varianten für VB-C zu VB-B

Je Variante wird ein vollständiges Set für Vorlauf und Rücklauf benötigt:

- ca. 60 m Rohr inklusive Reserve,
- 14 Stück 90-Grad-Bogen,
- 12 Stück Rohrverbinder/Muffen,
- 4 Stück Übergang AG und 4 Stück Übergang IG auf R/Rp 1¼ Zoll,
- 8 Absperrungen voller Durchgang DN32,
- 4 Füll-/Entleerhähne,
- 60 Rohrschellen mit EPDM-Einlage samt Montagematerial,
- Dämmung für 60 m Dach-/Innenbereich,
- 8 m wetter- und UV-feste Außendämmung,
- zwei druckwasserdichte Wanddurchführungen für VL/RL,
- systempassendes Leihwerkzeug.

| Variante | Rohr | Festgelegte Basis |
|---|---|---|
| A C-Stahl Press | Viega Prestabo 35x1,5 | 10x 6 m, Modell 1103, Art. `559 496`; Bogen Modell 1116 d35 Art. `558 161`; AG d35 x R1¼ Modell 1111 Art. `559 052`; IG d35 x Rp1¼ Modell 1112 Art. `642 204` |
| B Kupfer gelötet | KME SANCO 35x1,5 | 12x 5 m, systemkonforme Lötbogen, Lötmuffen und Rotgussübergänge d35/R1¼; Löt- und Reinigungsmaterial vollständig |
| C PP-RCT sauerstoffdicht | aquatherm blue MF RP OT SDR11 50x4,6 | 15x 4 m, Art. `2214050014`; systemzugelassene Bogen, Muffen und Übergänge d50/R1¼; Schweißgerät, Dorn/Muffe 50 und OT-Schälwerkzeug |
| D Mehrschichtverbund | FRÄNKISCHE alpex L 40x3,5 | 12x 5 m, Art. `83540005`; systempassende Bogen, Kupplungen und Übergänge 40/R1¼; F-Kontur-Presswerkzeug 40 und Kalibrier-/Entgratwerkzeug |
| E Edelstahl Press, bevorzugt | Viega Temponox 35x1,5 | 10x 6 m, Modell 1703, Art. `591 212`; Bogen Modell 1716 d35 Art. `809 676`; Muffe Modell 1715 d35 Art. `809 010`; AG d35 x R1¼ Modell 1711 Art. `811 617`; IG d35 x Rp1¼ Modell 1712 Art. `811 853`; systempassendes Viega-Leihpresswerkzeug mit Backe d35 |

Bitte je Variante die konkrete Hersteller-/Artikelnummer aller noch nicht
ausgeschriebenen Fittings ergänzen. Kein Materialmix innerhalb einer Variante.

**Preisliche Priorität:** Variante E ist als bevorzugte Edelstahlvariante
vollständig zu kalkulieren. Aktuelle Online-Benchmarks liegen für
Edelstahl-Pressrohr 35x1,5 mm bei etwa 16,63 EUR/m brutto, für Kupferrohr
35x1,5 mm bei etwa 43,80 EUR/m brutto und für C-Stahl bei etwa 8,54 EUR/m
brutto. Damit ist Edelstahl voraussichtlich deutlich günstiger als Kupfer.
C-Stahl bleibt zwar der niedrigste Materialpreis, ist jedoch für die
Außenstrecke und mögliche Kondensatbelastung nur mit ausdrücklicher
Herstellerfreigabe und vollständig geeignetem Korrosionsschutz anzubieten.
Maßgeblich ist der Gesamtpreis aus Rohr, sämtlichen Fittings, Werkzeug,
Korrosionsschutz, Dämmung und Lieferung nach 19309 Lanz.

## 5. Hochpunkte, Entleerung, Befestigung und Dämmung

| Pos. | Menge | Ausführung |
|---|---:|---|
| Z01 | 16 | Flamco Flexvent R 1/2 Art. `27740` oder gleichwertig, automatischer Entlüfter 10 bar mit integriertem Absperrventil |
| Z02 | 16 | Systempassende T-Stücke/Stutzen und Serviceabsperrung für Z01 |
| Z03 | 8 | Füll-/Entleerhahn 1/2 auf 3/4 Zoll mit Kappe/Schlauchanschluss |
| Z04 | 1 Satz | Rohrschellen, Schienen, Konsolen, Gewindestangen, Stockschrauben und zugelassene Dübel |
| Z05 | 1 Satz | Kennzeichnungsschilder für alle Verteiler, Gruppen, Ventile, Fühler und Fließrichtungen |

Zwölf Entlüftungspositionen sind im Plan AV-01 bis AV-12 festgelegt. Vier
weitere Stück sind Montage-/Änderungsreserve. Die Leitungen fahren über den
Dachspitz sowie an mehreren Verteilern oben heraus und danach wieder nach
unten; diese Hochpunkte müssen absperrbar entlüftet werden.

## 6. Anschluss Wärmepumpen

| Pos. | Menge | Ausführung |
|---|---:|---|
| E01 | 4 | Edelstahl-Wellschlauch/Flexanschluss DN25, 1-1,5 m, G1 flachdichtend, PN10, ≥100 °C |
| E02 | 4 | Kugelhahn G1 voller Durchgang |
| E03 | 4 | Übergang G1-WP auf DN32-Pumpengruppe/gewähltes Rohrsystem |
| E04 | 2 | Schmutz-/Magnetitabscheider nach WP-Herstellervorgabe |
| E05 | 1 Satz | UV-/wetterfeste Dämmung und mechanischer Schutz für beide Außenanschlüsse |

C1 und C2 sind zwingend vollständige DN32-Mischerpumpengruppen. Ihre Pumpen
sitzen im Rücklauf und drücken in die jeweilige Wärmepumpe. Die Pumpe muss auch
bei ausgeschalteter WP für den geregelten Frostschutzumlauf nutzbar sein; der
Außenkreis wird auf mindestens 10 °C gehalten. Pumpenlose Alternativen sind
nicht zulässig.

## 7. Bestand, Ölkessel und Brauchwasser

| Pos. | Menge | Ausführung |
|---|---:|---|
| E10 | 2 | Edelstahl-Wellschlauch DN40, ca. 3 m, G1½ flachdichtend, PN10, ≥100 °C für Ölkessel VL/RL |
| E11 | 2 | COSMO Kugelhahn `CSORB40`, G1½, voller Durchgang |
| E12 | 4 | Rotgussübergang G1½ auf VB-B/Sammelkreis, Geometrie nach Aufmaß |
| E13 | 1 Satz | Dämmung für beide Ölkessel-Flexanschlüsse |
| E14 | 4 | Übergang vorhandenes Kupfer 28 mm auf den neuen Sammelkreis |
| E15 | 4 | Kupfer-Reparatur-/Lötmuffe 28 mm |
| E16 | 4 | Absperrung für Bestandsanschluss |
| E17 | 2 | Füll-/Entleerhahn für Bestandsanschluss |

Der vorhandene Ferroli Daphne N (25 kW) und der vorhandene
Brauchwasserspeicher mit Ladepumpe bleiben zunächst angeschlossen. Der
Speicher muss sowohl vom Ölkessel als auch von den Wärmepumpen geladen werden
können. Eine spätere separate Brauchwasser-WP wird vorbereitet, aber nicht als
Ersatz für diese erste Ausbaustufe kalkuliert.

## 8. Sicherheit, MAG und Wasserqualität

| Pos. | Menge | Ausführung |
|---|---:|---|
| S01 | 1 | Zentrale Sicherheitsgruppe mit Sicherheitsventil und Manometer, genau ein Stichanschluss am Vorlauf |
| S02 | 1 | MAG für den vollständigen Anlagenwasserinhalt, Größe nach Berechnung |
| S03 | 1 Satz | Kappenventil, Entleerung und Anschlussset MAG am hydraulisch ruhigen Rücklaufpunkt |
| S04 | 1 | Luft-/Mikroblasenabscheider, Dimension nach Sammelvolumenstrom |
| S05 | 1 | Schlamm-/Magnetitabscheider, falls nicht bereits in E04 vollständig abgedeckt |
| S06 | 1 Satz | Befüll-/Nachspeise- und Spülmöglichkeit nach VDI 2035 |

Sicherheitsventilgröße, MAG, Vordruck, Fülldruck und Ansprechdruck sind nach
EN 12828 und dem realen Gesamtwasserinhalt zu berechnen. Die Sicherheitsgruppe
ist kein durchströmtes Zweianschluss-Bauteil.

## 9. Pool-Wärmetauscher

| Pos. | Menge | Hersteller / Artikel | Ausführung |
|---|---:|---|---|
| P01 | 1 | BEHNCKE `305 230 23-18` | PWT 910 P19 H, V2A/EPDM, 4x G1¼; Leistung bei niedriger WP-Vorlauftemperatur bestätigen |
| P02 | 4 | BEHNCKE `113 600 01` | Lösbare Edelstahlverschraubung G1¼ |
| P03 | 4 | Kugelhahn DN32/G1¼ | Voller Durchgang, poolchemisch geeignete Werkstoffe auf Poolseite |
| P04 | 4 | Thermometer/Messstelle | Ein- und Austritt Primär- und Poolseite |
| P05 | 4 | Spül-/Entleeranschluss | Beidseitiges Absperren und Spülen ermöglichen |
| P06 | 1 Satz | Gestell/Befestigung und Dämmung | Herstellerfreigabe und Lieferumfang bestätigen |

WT-01 ist für einen 18-m³-Pool, Zieltemperatur bis etwa 35 °C und mindestens
18 kW, optional bis 36 kW Übertragungsleistung auszulegen. Werkstofffreigabe
für die reale Poolchemie schriftlich bestätigen.

## 10. Brunnenkühlung / Klimakreis

Hydraulische Reihenfolge Primärseite:

```text
Brunnen Ost -> vorhandener Schutzfilter -> Regelventil 0-100 %
-> WT-02 -> Brunnen West -> zurück in die Erde
```

Sekundärseite:

```text
Pumpe A3 -> WT-02 im Vorlauf -> Kaltwassergeräte OG -> Rücklauf A3
```

| Pos. | Menge | Hersteller / Artikel | Ausführung |
|---|---:|---|---|
| K01 | 1 | BEHNCKE `305 230 31-18` | PWT 910 P25 H, V2A/EPDM, 4x G1¼; für eisenhaltiges Brunnenwasser freigeben |
| K02 | 4 | BEHNCKE `113 600 01` | Lösbare Edelstahlverschraubung G1¼ |
| K03 | 1 | BELIMO `R2025-25-S2+LRF24-SR` | Modulierendes 2-Wege-Ventil DN25/Rp1, 24 V, 2-10 V, Rückmeldung, stromlos geschlossen, bis ca. 100 l/min |
| K04 | 4 | Kugelhahn DN32/G1¼ | Voller Durchgang, Brunnenprimärseite werkstoffseitig bestätigen |
| K05 | 4 | Thermometer/Messstelle | Primär und Sekundär jeweils vor/nach WT |
| K06 | 4 | Spül-/Entleeranschluss | Beide Seiten separat spülbar |
| K07 | 1 Satz | Diffusionsdichte Kältedämmung | WT, Ventile und kalte Sekundärleitungen inklusive Kleber und Dampfsperre |
| K08 | 1 Satz | Kondensatableitung | Kontrollierte Ableitung unter WT und kalten Armaturen |

Der Schutzfilter vor K03 ist bereits vorhanden und wird nicht erneut
angeboten.

## 11. Sensorik und Steuerungsanschlüsse

| Pos. | Menge | Ausführung |
|---|---:|---|
| R01 | 28 | PT1000-Rohranlegefühler, je Pumpengruppe VL/RL, -50 bis +180 °C |
| R02 | 4 | PT1000-Rohranlegefühler als Ersatz-/Montagereserve |
| R03 | 14 | Anschlussraum/Kabelweg für dezentrale Pumpengruppen-Steuerung |
| R04 | 14 | Kennzeichnung Pumpen-, AUF-, ZU-, VL- und RL-Anschluss |

Die dezentrale Elektronik selbst wird separat gefertigt. Benötigt werden je
Gruppe 230 V, Pumpe, Mischer AUF/ZU, Vorlauf- und Rücklauffühler sowie
Busverkabelung.

## 12. Angebots- und Lieferbedingungen

Bitte ausweisen:

1. Einzelpreis netto und Gesamtpreis netto je Position.
2. Lagerstatus, Lieferzeit und erforderliche VPE.
3. Frachtkosten und Entladung langer Rohrstangen in 19309 Lanz.
4. Exakten Lieferumfang der Verteiler und Pumpengruppen.
5. Hersteller-/Artikelnummer jeder vorgeschlagenen Alternative.
6. Leihkosten und Verfügbarkeit der Werkzeuge.
7. Fehlende Dichtungen, Überwurfmuttern, Reduzierungen oder Wandhalter als
   eigene Position, nicht als spätere Überraschung.

## 13. Vor Bestellung durch Aufmaß zu bestätigen

- Reale Rohrwege, Höhen und alle Hochpunkte.
- Gewinde und Anschlusslage an Wärmepumpen, Ölkessel, Speicher und PWT.
- Wandaufbau und Kernbohrungen.
- Befestigungsuntergrund und Konsolen.
- Flexschlauchlängen.
- Heizlasten der fünf Gewächshauskreise.
- Druckverlustrechnung für C-B, C3, B1, B2, WT-01 und WT-02.
- MAG-/Sicherheitsauslegung und Wasserinhalt.

Die Anfrage ist vollständig genug für eine belastbare Materialkalkulation,
ersetzt aber nicht die fachliche Montagefreigabe und das Vor-Ort-Aufmaß.

## Herstellerquellen

- COSMO C3V3: <https://www.cosmo-info.de/profi/heizung/rund-um-den-waermeerzeuger/pumpen-baugruppen-und-zubehoer/cosmo-30-2-fach-verteiler-c3v3>
- COSMO C3V323: <https://www.cosmo-info.de/profi/heizung/rund-um-den-waermeerzeuger/pumpen-baugruppen-und-zubehoer/cosmo-30-2-fach-verteiler-c3v323>
- COSMO C3V326: <https://www.cosmo-info.de/profi/heizung/rund-um-den-waermeerzeuger/pumpen-baugruppen-und-zubehoer/cosmo-30-2-fach-verteiler-c3v326>
- COSMO C3PGMC625: <https://www.cosmo-info.de/profi/heizung/rund-um-den-waermeerzeuger/pumpen-baugruppen-und-zubehoer/pumpengruppen-gemischt-cosmo-c3pgmc625>
- COSMO C3PGM32C632: <https://www.cosmo-info.de/profi/heizung/rund-um-den-waermeerzeuger/pumpen-baugruppen-und-zubehoer/pumpengruppen-gemischt-cosmo-c3pgm32c632>
- Viega Prestabo: <https://www.viega.de/de/produkte/Katalog/Rohrleitungstechnik/Prestabo.html>
- Viega Temponox, geschlossene Heiz-/Kühlkreise: <https://www.viega.de/de/produkte/Katalog/Rohrleitungstechnik/Temponox.html>
- Edelstahl-Straßenpreis 35x1,5 mm: <https://www.gep24.de/rohrsystem/edelstahlrohr-pressfitting/edelstahl-rohr/edelstahlrohr-35-x-15-mm-mit-dvgw-edelstahl-14404-laenge-6-m.html>
- C-Stahl-Straßenpreis 35x1,5 mm: <https://www.gep24.de/rohrsystem/c-stahl-rohr-pressfitting/c-stahl-rohr/c-stahl-rohr-35-x-15-mm-6m-vpe-48-m.html>
- Kupfer-Straßenpreis 35x1,5 mm: <https://www.dynoair24.de/zubehoer/zubehoer-waermepumpen/rohre-kabelfuehrungskanal>
- aquatherm Artikelliste 2026: <https://origin.aquatherm.de/fileadmin/user_upload/Germany/Downloads/Artikelliste/aquatherm_Artikelliste_2026.pdf>
- FRÄNKISCHE alpex L: <https://www.fraenkische.com/de-DE/product/alpex-l-mlc-pipe-white-in-straight-lengths>
- BEHNCKE PWT: <https://www.behncke.com/wp-content/uploads/2024/07/BEHNCKE_Beckenerwaermung_0224_DE_WEB.pdf>
- BELIMO Regelventil: <https://www.belimo.com/in/shop/en_GB/Valves/Characterised-Control-Valves/R2025-25-S2%2BLRF24-SR/p?code=R2025-25-S2%2BLRF24-SR>
