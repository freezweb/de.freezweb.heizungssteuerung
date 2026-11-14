from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import textwrap

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "hydraulik-leitungsplan-wp-umbau-2026-08-13-bestellfassung.pdf"
OUT_FALLBACK = ROOT / "output" / "pdf" / "hydraulik-leitungsplan-wp-umbau-2026-08-13-bestellfassung-neu.pdf"
PNG_DIR = ROOT / "tmp" / "pdf-render"

W, H = 3508, 2480  # A3 landscape at 300 dpi
M = 100

COL = {
    "bg": (255, 255, 255),
    "black": (20, 26, 32),
    "muted": (95, 105, 115),
    "grid": (225, 231, 236),
    "new": (31, 119, 180),
    "exist": (85, 85, 85),
    "prep": (126, 86, 194),
    "open": (210, 135, 20),
    "vl": (205, 48, 48),
    "rl": (31, 95, 180),
    "zone": (245, 248, 250),
    "accent": (20, 140, 80),
    "warn": (230, 150, 20),
}


def font(size, bold=False):
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


F = {
    "title": font(58, True),
    "h1": font(40, True),
    "h2": font(31, True),
    "body": font(25),
    "small": font(21),
    "tiny": font(17),
    "label": font(23, True),
}


def page(title, subtitle=None):
    img = Image.new("RGB", (W, H), COL["bg"])
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 78], fill=(34, 43, 52))
    d.text((M, 16), title, fill="white", font=F["title"])
    if subtitle:
        d.text((M, 90), subtitle, fill=COL["muted"], font=F["body"])
    d.line([M, H - 80, W - M, H - 80], fill=COL["grid"], width=3)
    d.text((M, H - 60), "Hydraulik-/Leitungsplan WP-Umbau - Arbeitsstand 2026-08-13 - zur Vor-Ort-Markierung", fill=COL["muted"], font=F["small"])
    return img, d


def box(d, xy, title, lines=None, color="new", fill=None, width=4, radius=16):
    x1, y1, x2, y2 = xy
    fill = fill or COL["zone"]
    outline = COL[color]
    d.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)
    d.text((x1 + 20, y1 + 14), title, fill=outline, font=F["h2"])
    y = y1 + 62
    if lines:
        for line in lines:
            for part in textwrap.wrap(line, width=max(22, int((x2 - x1) / 16))):
                d.text((x1 + 20, y), part, fill=COL["black"], font=F["small"])
                y += 28
            y += 4


def pill(d, xy, text, fill, outline=None, txt="white"):
    x1, y1, x2, y2 = xy
    d.rounded_rectangle(xy, radius=18, fill=fill, outline=outline or fill, width=2)
    tw = d.textlength(text, font=F["small"])
    d.text((x1 + (x2 - x1 - tw) / 2, y1 + 8), text, fill=txt, font=F["small"])


def arrow(d, p1, p2, color, width=8, label=None, label_offset=(0, 0)):
    d.line([p1, p2], fill=color, width=width)
    x1, y1 = p1
    x2, y2 = p2
    # simple arrow head
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    a1 = ang + math.pi * 0.82
    a2 = ang - math.pi * 0.82
    l = 28
    pts = [(x2, y2), (x2 + l * math.cos(a1), y2 + l * math.sin(a1)), (x2 + l * math.cos(a2), y2 + l * math.sin(a2))]
    d.polygon(pts, fill=color)
    if label:
        d.text((min(x1, x2) + abs(x2 - x1) / 2 + label_offset[0], min(y1, y2) + abs(y2 - y1) / 2 + label_offset[1]), label, fill=color, font=F["label"])


def draw_manifold(d, x, y, title, circuits, width=760, height=420):
    box(d, (x, y, x + width, y + height), title, [], color="new")
    vx = x + 85
    rx = x + 160
    d.line([vx, y + 90, vx, y + height - 45], fill=COL["vl"], width=16)
    d.line([rx, y + 90, rx, y + height - 45], fill=COL["rl"], width=16)
    d.text((vx - 35, y + height - 35), "VL", fill=COL["vl"], font=F["small"])
    d.text((rx - 35, y + height - 35), "RL", fill=COL["rl"], font=F["small"])
    yy = y + 112
    for i, c in enumerate(circuits, 1):
        cy = yy + (i - 1) * 92
        d.line([vx, cy, x + width - 85, cy], fill=COL["vl"], width=8)
        d.line([rx, cy + 36, x + width - 85, cy + 36], fill=COL["rl"], width=8)
        d.ellipse([x + width - 320, cy - 14, x + width - 280, cy + 26], outline=COL["accent"], width=5)
        d.rectangle([x + width - 250, cy - 16, x + width - 210, cy + 24], outline=COL["black"], width=4)
        d.polygon([(x + width - 190, cy + 5), (x + width - 160, cy - 15), (x + width - 160, cy + 25)], outline=COL["warn"])
        d.text((x + 205, cy - 24), c, fill=COL["black"], font=F["body"])
        d.text((x + width - 335, cy + 34), "Pumpe", fill=COL["muted"], font=F["tiny"])
        d.text((x + width - 258, cy + 34), "Mischer", fill=COL["muted"], font=F["tiny"])
        d.text((x + width - 195, cy + 34), "RFV", fill=COL["muted"], font=F["tiny"])


def draw_legend(d, x, y):
    items = [
        ("Neu geplant", COL["new"]),
        ("Bestand", COL["exist"]),
        ("Vorbereitet/optional", COL["prep"]),
        ("Offen/klaeren", COL["open"]),
        ("Vorlauf", COL["vl"]),
        ("Ruecklauf", COL["rl"]),
    ]
    d.text((x, y), "Legende", fill=COL["black"], font=F["h2"])
    y += 48
    for name, col in items:
        d.rectangle([x, y + 8, x + 58, y + 28], fill=col)
        d.text((x + 75, y), name, fill=COL["black"], font=F["small"])
        y += 40


def page1():
    img, d = page("Hydraulik Gesamtuebersicht", "Kaskade: WP/GH-Verteiler -> Heizungsraum -> Hauptkeller")
    draw_legend(d, 2750, 120)

    box(d, (1020, 180, 2480, 535), "C - WP-/Gewaechshaus-Verteiler", [
        "3-fach-Verteilerbalken oben: WP1, WP2, Gewaechshaus-Lufterhitzer.",
        "WP1 und WP2 je mit eigener Pumpe und 3-Wege-Mischer; keine pumpenlose Gruppe.",
        "Frostschutz: Aussenkreis auch bei WP aus umwaelzen und auf mindestens 10 Grad C halten.",
        "Gewaechshaus ist hier bereits ein Abnehmer und reduziert den Volumenstrom nach unten.",
    ], color="new")
    box(d, (1020, 875, 2480, 1325), "B - Heizungsraum / Hauptverteiler", [
        "3-fach-Verteilerbalken im Heizungsraum: Haupthaus, Pool, Nebengebaeude.",
        "Nebengebaeude voruebergehend ueber Eingang/Ausgang Oelheizung mit altem Brauchwasser.",
        "Bestand: 28 mm Kupfer wird getrennt und auf neuen Balken gefuehrt.",
    ], color="new")
    box(d, (1020, 1630, 2480, 2080), "A - Hauptkeller / Hausverteiler", [
        "Ausgang Haupthaus nach Keller.",
        "3-fach-Verteilerbalken unten: FBH, Backup, Kaltwassergeraete -> WT Brunnen.",
        "Klimakreis liegt auf der geschlossenen Sekundaerseite des Brunnen-Waermetauschers.",
        "Jeder Abgang mit Rueckflussverhinderer.",
    ], color="new")
    box(d, (2600, 1570, 3380, 2090), "Brunnen-Primarkreis", [
        "Brunnen Ost",
        "-> vorhandener Schutzfilter",
        "-> elektrischer Kugelhahn",
        "-> Plattenwaermetauscher",
        "-> Brunnen West",
        "-> Rueckleitung in die Erde",
        "Hydraulisch getrennt vom Klimakreis.",
    ], color="accent")
    box(d, (150, 875, 860, 1325), "Bestand Oelkessel / altes BW", [
        "Oelkessel bleibt uebergangsweise als Quelle.",
        "Anbindung ca. 3 m Flex 1 1/2 Zoll.",
        "Brauchwasser-Ladepumpe bleibt zunaechst am gemeinsamen Kreis.",
    ], color="exist")

    # branch labels inside the three manifolds
    branch_rows = [
        ((1120, 365), ["WP1", "WP2", "Gewaechshaus"]),
        ((1120, 1055), ["Haupthaus", "Pool -> Edelstahl-WT", "Nebengebaeude"]),
        ((1120, 1810), ["FBH", "Backup", "Kaltwassergeraete -> WT Brunnen"]),
    ]
    for (x, y), labels in branch_rows:
        for i, label in enumerate(labels):
            yy = y + i * 72
            d.line([x, yy, x + 310, yy], fill=COL["vl"], width=8)
            d.line([x, yy + 30, x + 310, yy + 30], fill=COL["rl"], width=8)
            d.text((x + 340, yy - 12), label, fill=COL["black"], font=F["body"])

    # main cascade: flow and return
    arrow(d, (1690, 535), (1690, 875), COL["vl"], label="22 m VL/RL ueber Dachspitz", label_offset=(40, -25))
    arrow(d, (1810, 875), (1810, 535), COL["rl"])
    arrow(d, (1690, 1325), (1690, 1630), COL["vl"], label="Ausgang Haupthaus nach Keller", label_offset=(40, -20))
    arrow(d, (1810, 1630), (1810, 1325), COL["rl"])
    arrow(d, (860, 1080), (1020, 1080), COL["vl"], label="Bestand/Backup", label_offset=(-20, -125))
    arrow(d, (1020, 1160), (860, 1160), COL["rl"])
    arrow(d, (2640, 1870), (3310, 1870), COL["accent"], label="Brunnenwasser", label_offset=(-70, -55))
    d.ellipse([2745, 1838, 2809, 1902], outline=COL["accent"], width=5)
    d.text((2733, 1910), "Filter + Kugelhahn", fill=COL["muted"], font=F["tiny"])
    d.rectangle([2940, 1832, 3020, 1908], outline=COL["warn"], width=5)
    d.line([2940, 1832, 3020, 1908], fill=COL["warn"], width=4)
    d.line([3020, 1832, 2940, 1908], fill=COL["warn"], width=4)
    d.text((2925, 1910), "Waermetauscher", fill=COL["muted"], font=F["tiny"])

    # marker circles
    for x, y, t in [
        (1610, 690, "E1"),
        (1890, 690, "E2"),
        (920, 1040, "E3"),
        (920, 1200, "E4"),
        (1610, 1490, "E5"),
        (1890, 1490, "E6"),
        (2290, 1120, "E7"),
        (2290, 1880, "E8"),
    ]:
        d.ellipse([x - 25, y - 25, x + 25, y + 25], fill=(255, 247, 220), outline=COL["warn"], width=4)
        d.text((x - 14, y - 14), t, fill=COL["black"], font=F["tiny"])
    d.text((120, 2130), "Arbeitsannahmen", fill=COL["black"], font=F["h1"])
    notes = [
        "Die Senken Haupthaus, Pool und Nebengebaeude sitzen am Heizungsraum-Verteiler, nicht an einem separaten Aussenbalken.",
        "Die Strecke WP/Gewaechshaus zum Heizungsraum ist die lange 22-m-Hauptstrecke ueber den Dachspitz.",
        "Vom Heizungsraum geht nur der Ausgang Haupthaus weiter nach unten zum Hauptkeller-Verteiler.",
        "WP1 und WP2 erhalten zwingend je eine Pumpe und einen 3-Wege-Mischer fuer den 10-Grad-C-Frostschutzumlauf.",
        "Brunnenwasser: Ost -> vorhandener Filter -> Kugelhahn -> Kuehl-WT -> West -> Erde; Klimakreis getrennt.",
        "Alle Leitungen mit lokalem Hochpunkt brauchen Entlueftung; alle Abgaenge Rueckflussverhinderung.",
    ]
    y = 2165
    for n in notes:
        d.text((150, y), "- " + n, fill=COL["black"], font=F["body"])
        y += 35
    return img


def page2():
    img, d = page("Leitungsfuehrung ueber Dachspitz", "Schnitt-/Fuehrungsplan der 22-m-Hauptstrecke WP-/Gewaechshaus-Verteiler zum Heizungsraum")
    # building line
    d.rectangle([120, 1780, 3300, 1820], fill=(190, 195, 198))
    d.line([250, 1760, 1150, 540, 2600, 540, 3220, 1760], fill=(90, 94, 98), width=10)
    d.text((1110, 485), "Dachspitz / hoechster Punkt", fill=COL["black"], font=F["h2"])
    # locations
    box(d, (180, 1530, 760, 2020), "Heizungsraum unten", [
        "Start zunaechst 1 Zoll Flexanschluss.",
        "Spaeter Anschluss an Hauptverteiler.",
        "Bestand 28 mm Cu trennen.",
    ], color="exist")
    box(d, (1400, 1420, 2260, 2100), "WP-/GH-Verteilerbalken", [
        "3 Abgaenge: WP1, WP2, Gewaechshaus.",
        "Unter Balken heraus, dann ueber Balken nach hinten durch Wand.",
        "Lokale Hochpunkte an Abgaengen entlueften.",
    ], color="new")
    box(d, (2670, 1510, 3340, 2040), "Aussenbereich WP", [
        "Ca. 3 m nach unten.",
        "Wetter-/UV-Daemmung.",
        "1 Zoll Flex zu WP1/WP2.",
        "Frostschutzumlauf >= 10 Grad C.",
    ], color="new")
    # pipe route
    vl_pts = [(520, 1530), (520, 720), (1080, 540), (2600, 540), (2940, 1510), (2940, 1950)]
    rl_pts = [(610, 1530), (610, 760), (1130, 620), (2520, 620), (3040, 1510), (3040, 1950)]
    for pts, col in [(vl_pts, COL["vl"]), (rl_pts, COL["rl"])]:
        for a, b in zip(pts, pts[1:]):
            d.line([a, b], fill=col, width=12)
    d.text((470, 1450), "VL", fill=COL["vl"], font=F["label"])
    d.text((630, 1450), "RL", fill=COL["rl"], font=F["label"])
    d.text((1560, 500), "ca. 15 m horizontal im Dachstuhl", fill=COL["muted"], font=F["label"])
    # entluefter markers
    ents = [
        (1080, 520, "E1 VL Dachspitz", 38, -12),
        (1130, 600, "E2 RL Dachspitz", 38, -12),
        (1740, 1400, "E3 Balken VL/RL", 38, -12),
        (2170, 1380, "E4 Abgang GH", 38, -12),
        (2940, 1490, "E5 Aussen VL", -210, -66),
        (3040, 1490, "E6 Aussen RL", 58, 18),
    ]
    for x, y, txt, ox, oy in ents:
        d.ellipse([x - 32, y - 32, x + 32, y + 32], fill=(255, 247, 220), outline=COL["warn"], width=5)
        d.text((x - 12, y - 14), txt.split()[0], fill=COL["black"], font=F["tiny"])
        d.text((x + ox, y + oy), txt, fill=COL["warn"], font=F["small"])
    # detail callouts
    d.text((150, 2200), "Einzuplanen an Hochpunkten: T-Stueck/Luftsammelstutzen + absperrbarer automatischer Entluefter. An Tiefpunkten: Entleerung.", fill=COL["black"], font=F["body"])
    d.text((150, 2250), "Aussenbereich: UV-/Wetterschutz; WP-Pumpengruppen halten den umgewaelzten Aussenkreis auch bei WP aus auf mindestens 10 Grad C.", fill=COL["black"], font=F["body"])
    return img


def page3():
    img, d = page("Verteilerbalken und Pumpengruppen", "Drei 3-fach-Verteiler, 9 Pumpengruppen, Rueckflussverhinderer je Abgang")
    draw_manifold(d, 120, 190, "A - Hauptkeller: Hauskreise", [
        "FBH EG",
        "HK-Backup OG",
        "Klima/Kaltwasser OG",
    ])
    draw_manifold(d, 1300, 190, "B - Heizungsraum: Hauptverteilung", [
        "Haupthaus -> Ausgang Keller",
        "Pool-Waermetauscher",
        "Nebengebaeude / Bestand Oel-BW",
    ])
    draw_manifold(d, 2480, 190, "C - WP/GH: Erzeuger + Senke", [
        "WP1: Pumpe + 3WM, Frostschutz",
        "WP2: Pumpe + 3WM, vorbereitet",
        "Gewaechshaus-Lufterhitzer",
    ], width=880)
    # notes
    sections = [
        ("Je Abgang", ["Absperrung", "Pumpe", "3-Wege-Mischer", "230-V-Stellantrieb ca. 120 s", "Rueckflussverhinderer/Schwerkraftbremse", "VL/RL-Sensorik nach Bedarf"]),
        ("Bestand einbinden", ["28 mm Kupfer im Heizungsraum trennen und anbinden", "Oelkessel ueber ca. 3 m Flex 1 1/2 Zoll", "Brauchwasser-Ladepumpe bleibt am gemeinsamen Kreis"]),
        ("Verbindliche Ausfuehrung", ["9 gleiche gemischte Gruppen als Standardangebot", "WP1/WP2 zwingend je mit Pumpe und 3-Wege-Mischer", "Aussenkreis bei WP aus umwaelzen und >= 10 Grad C halten", "Rueckflussverhinderung ausdruecklich bestaetigen lassen"]),
    ]
    x = 150
    y = 760
    for title, items in sections:
        box(d, (x, y, x + 1000, y + 420), title, items, color="new")
        x += 1120
    d.text((150, 1380), "Hinweis zum Waermekurzschluss", fill=COL["black"], font=F["h1"])
    msg = (
        "Die aktuellen Mischbalken erzeugen offenbar Rueckstroem-/Kurzschlusswege. "
        "Deshalb werden Rueckflussverhinderer je Abgang als Pflichtposition gefuehrt. "
        "GC/Viereck soll bestaetigen, ob diese in den Pumpengruppen bereits wirksam enthalten sind."
    )
    for i, line in enumerate(textwrap.wrap(msg, 150)):
        d.text((150, 1450 + i * 38), line, fill=COL["black"], font=F["body"])
    d.text((150, 1570), "Zwei WT: Brunnen-Kuehl-WT (Filter vorhanden) und separater Edelstahl-Pool-WT fuer 16 kW, optional bis ca. 32 kW.", fill=COL["accent"], font=F["label"])
    # large blank mark area
    d.rounded_rectangle([150, 1660, 3360, 2250], radius=12, outline=COL["grid"], width=4)
    d.text((180, 1690), "Vor-Ort-Markierungen / Korrekturen:", fill=COL["muted"], font=F["h2"])
    for yy in range(1760, 2230, 70):
        d.line([190, yy, 3320, yy], fill=(235, 238, 242), width=2)
    return img


def page4():
    img, d = page("Material- und Pruefliste", "Mengenbasis fuer GC-Anfrage und Vor-Ort-Abgleich")
    rows = [
        ("Rohrstrecke VL/RL", "ca. 2x 24 m real, Anfrage 60 m inkl. Reserve", "Variante Stahl / Cu / PP-R / Aluverbund"),
        ("90-Grad-Boegen", "14 Stk. je Rohrsystem", "Dach, Abstieg, Balken, Wand, WP"),
        ("Muffen/Verbinder", "12 Stk. je Rohrsystem", "Reserve fuer Stangen/VPE und Korrektur"),
        ("1-Zoll-Uebergaenge", "8 Stk.", "Flex unten, Balken, WP-Aussenanschluss"),
        ("Kugelhaehne 1 Zoll", "8 Stk.", "Service/Absperrung VL/RL"),
        ("Entleerungen", "4 Stk.", "Tiefpunkte und Service"),
        ("Hochpunktentluefter", "10 Stk. + Serviceventile", "Dachspitz und lokale Balken-/Abgangshoehen"),
        ("Rohrschellen", "60 Stk.", "Dachstuhl, Keller, Heizungsraum, Aussenbereich"),
        ("Daemmung", "60 m + Aussen-UV-Schutz", "GEG-nahe Daemmung, Aussen wetterfest"),
        ("Verteilerbalken", "3x COSMO C3V3", "3-fach DN25, Hauptkeller, Heizungsraum, WP/GH"),
        ("Pumpengruppen", "9x COSMO C3PGMC625", "Pumpe + 3WM; WP1/WP2 fuer Frostschutzumlauf"),
        ("Rueckflussverhinderer", "in C3PGMC625 bestaetigen", "integrierte Schwerkraftbremse je Abgang"),
        ("Oelkessel-Flex", "2 Stk. ca. 3 m, 1 1/2 Zoll", "Uebergangsbetrieb"),
        ("WP-Flex", "4 Stk. 1-1,5 m, 1 Zoll", "WP1 sofort, WP2 vorbereitet"),
        ("Brunnen-Kugelhahn", "BELIMO R2025-S2+LRF24", "24 V, Fail-Safe NC; Medienfreigabe einholen"),
        ("Brunnen-Waermetauscher", "BEHNCKE 305 230 31-18", "PWT 910 P25 H; ca. 100 l/min; Medienfreigabe"),
        ("WT-Servicearmaturen", "4 Absperrungen + 4 Spuelanschluesse", "Primaer- und Sekundaerseite"),
        ("Pool-Waermetauscher", "BEHNCKE 305 230 23-18", "PWT 910 P19 H; 32-kW-Betriebspunkt bestaetigen"),
        ("Pool-WT-Service", "4 Absperrungen + 4 Spuelanschluesse", "Heizungs- und Poolseite"),
    ]
    x0, y0 = 130, 190
    colw = [620, 820, 1700]
    d.rectangle([x0, y0, x0 + sum(colw), y0 + 60], fill=(34, 43, 52))
    headers = ["Position", "Menge/Dimension", "Bemerkung"]
    xx = x0
    for h, w in zip(headers, colw):
        d.text((xx + 18, y0 + 15), h, fill="white", font=F["label"])
        xx += w
    row_h = 62
    y = y0 + 60
    for idx, row in enumerate(rows):
        fill = (248, 250, 252) if idx % 2 == 0 else (255, 255, 255)
        d.rectangle([x0, y, x0 + sum(colw), y + row_h], fill=fill, outline=COL["grid"], width=1)
        xx = x0
        for text, w in zip(row, colw):
            d.text((xx + 18, y + 11), text, fill=COL["black"], font=F["small"])
            xx += w
        y += row_h
    # checkboxes
    d.text((130, 1510), "Offene Entscheidungen vor Bestellung", fill=COL["black"], font=F["h1"])
    checks = [
        "Rohrsystem nach Angebotspreis + Lieferbarkeit entscheiden",
        "WP1/WP2 je mit eigener Pumpe und 3-Wege-Mischer bestellen",
        "Regelung: Aussenkreis bei WP aus umwaelzen und auf mindestens 10 Grad C halten",
        "Exakte Balkenpositionen und Hoehen vor Ort einzeichnen",
        "Bestehendes 28-mm-Kupfer und Oelkesselanschluss am Plan markieren",
        "Alle Hochpunkte vor Montage markieren",
        "Rueckflussverhinderer je Abgang bestaetigen lassen",
    ]
    yy = 1580
    for c in checks:
        d.rectangle([150, yy + 4, 184, yy + 38], outline=COL["black"], width=3)
        d.text((205, yy), c, fill=COL["black"], font=F["body"])
        yy += 58
    d.rounded_rectangle([1850, 1510, 3360, 2240], radius=12, outline=COL["grid"], width=4)
    d.text((1880, 1540), "Skizze/Markierungen vor Ort:", fill=COL["muted"], font=F["h2"])
    for yy in range(1615, 2220, 65):
        d.line([1890, yy, 3320, yy], fill=(235, 238, 242), width=2)
    return img


def page5():
    img, d = page("Verbindliche Fabrikate und Artikel", "Bestellgrundlage: GC traegt Preis, Bestand, Lieferzeit und konkrete Alternative ein")
    d.text((130, 145), "Kernkomponenten", fill=COL["black"], font=F["h1"])
    rows = [
        ("H01", "3", "COSMO", "C3V3", "3-fach-Verteiler DN25, thermisch getrennt, bis 110 kW"),
        ("H02", "9", "COSMO", "C3PGMC625", "gemischte Pumpengruppe DN25, CPH 6-25, 3WM, CSM1, Schwerkraftbremse"),
        ("H03", "1", "BEHNCKE", "305 230 23-18", "PWT 910 P19 H V2A/EPDM, Pool, 4x G1 1/4"),
        ("H04", "1", "BEHNCKE", "305 230 31-18", "PWT 910 P25 H V2A/EPDM, Brunnenkuehlung, 4x G1 1/4"),
        ("H05", "1", "BELIMO", "R2025-S2+LRF24", "Kugelhahn DN25, Kvs 26, 24 V, Federruecklauf NC"),
        ("H06", "8", "BEHNCKE", "113 600 01", "loesbare Edelstahlverschraubung G1 1/4 fuer PWT"),
    ]
    x0, y0 = 130, 210
    colw = [160, 150, 420, 530, 2050]
    headers = ["Pos.", "Menge", "Hersteller", "Artikelnummer", "Beschreibung / Pflichtnachweis"]
    d.rectangle([x0, y0, x0 + sum(colw), y0 + 58], fill=(34, 43, 52))
    xx = x0
    for h, w in zip(headers, colw):
        d.text((xx + 14, y0 + 14), h, fill="white", font=F["small"])
        xx += w
    y = y0 + 58
    for idx, row in enumerate(rows):
        d.rectangle([x0, y, x0 + sum(colw), y + 72], fill=(248, 250, 252) if idx % 2 == 0 else "white", outline=COL["grid"], width=1)
        xx = x0
        for value, w in zip(row, colw):
            d.text((xx + 14, y + 18), value, fill=COL["black"], font=F["small"])
            xx += w
        y += 72

    d.text((130, 770), "Rohrsysteme fuer den vollstaendigen Preisvergleich", fill=COL["black"], font=F["h1"])
    systems = [
        ("A1", "Viega Prestabo 28x1,5", "559472 / 558154 / 558017 / 642099 / 559120", "60 m; 14 Bogen; 12 Muffen; 4 AG + 4 IG; Presswerkzeug"),
        ("B", "KME SANCO 28x1", "7011421 / 100193 / 100698 / 126940 / 117849", "60 m; 14 Loetbogen; 12 Muffen; 4 AG + 4 IG; Loetmaterial"),
        ("C", "aquatherm blue MF RP OT 40x3,7", "2114040012 / 1080040044 / 1040040005", "60 m; 14 Bogen; 12 Muffen; 4 AG + 4 IG; Schweisswerkzeug"),
        ("D", "FRAENKISCHE alpex 32x3", "83532005 / 82832202 / 82832100 / 8293276401", "60 m; 14 Bogen; 12 Kupplungen; 8x R1; F/TH-Werkzeug"),
    ]
    x0, y0 = 130, 835
    colw = [140, 800, 1010, 1360]
    headers = ["Var.", "Rohrsystem", "Leitartikel", "Mengen / Werkzeug"]
    d.rectangle([x0, y0, x0 + sum(colw), y0 + 58], fill=(34, 43, 52))
    xx = x0
    for h, w in zip(headers, colw):
        d.text((xx + 14, y0 + 14), h, fill="white", font=F["small"])
        xx += w
    y = y0 + 58
    for idx, row in enumerate(systems):
        d.rectangle([x0, y, x0 + sum(colw), y + 86], fill=(248, 250, 252) if idx % 2 == 0 else "white", outline=COL["grid"], width=1)
        xx = x0
        for value, w in zip(row, colw):
            d.text((xx + 14, y + 19), value, fill=COL["black"], font=F["small"])
            xx += w
        y += 86

    d.text((130, 1360), "Verbindliche Angebotsregeln", fill=COL["black"], font=F["h1"])
    notes = [
        "Die CSV-Datei ist das positionsgenaue Leistungsverzeichnis; jede Zeile erhaelt Einzelpreis, Gesamtpreis, Bestand und Lieferzeit.",
        "Alternativen nur zusaetzlich mit Hersteller, Artikelnummer, Datenblatt und begruendeter technischer Gleichwertigkeit anbieten.",
        "Zubehoer ist je Rohrvariante festgelegt: Flamco 27740, Walraven 31185028/35/45, ROCKWOOL 32036/38/40 und Armacell AFSI-4.",
        "Brunnen-WT und Fail-Safe-Ventil: Freigabe fuer eisenhaltiges Brunnenwasser schriftlich bestaetigen; Schutzfilter ist vorhanden.",
        "Pool-WT: Leistung bei 35/30, 40/35 und 45/40 Grad C sowie gechlortem Poolwasser schriftlich bestaetigen.",
        "C3PGMC625: Lieferumfang mit CPH-Pumpe, CSM1-Antrieb und integrierter Schwerkraftbremse schriftlich bestaetigen.",
        "Lieferadresse 19309 Lanz; keine unbepreisten Sammelpositionen und keine stillen Systemwechsel.",
    ]
    yy = 1435
    for note in notes:
        d.ellipse([145, yy + 8, 163, yy + 26], fill=COL["new"])
        d.text((190, yy), note, fill=COL["black"], font=F["body"])
        yy += 61
    d.rounded_rectangle([130, 1900, 3370, 2240], radius=14, fill=(255, 247, 224), outline=COL["warn"], width=4)
    d.text((165, 1930), "Noch vor Bestellung vor Ort pruefen", fill=COL["warn"], font=F["h2"])
    d.text((165, 1990), "Nur Aufmasspositionen: Gewindegeschlecht, Schlauchlaengen, Wandaufbau/Kernbohrung und Befestigungsuntergrund; keine Produktauswahl durch GC.", fill=COL["black"], font=F["body"])
    d.text((165, 2050), "Die Produktwahl ersetzt nicht die schriftliche Herstellerfreigabe fuer Wasserchemie und die tatsaechlichen Waermetauscher-Betriebspunkte.", fill=COL["black"], font=F["body"])
    d.text((165, 2110), "Bestellliste: docs/gc-leistungsverzeichnis-hydraulik-wp-umbau.csv", fill=COL["accent"], font=F["label"])
    return img


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    pages = [page1(), page2(), page3(), page4(), page5()]
    for i, img in enumerate(pages, 1):
        img.save(PNG_DIR / f"hydraulik-leitungsplan-page-{i}.png")
    try:
        pdf_out = OUT
        pages[0].save(pdf_out, "PDF", resolution=212.0, save_all=True, append_images=pages[1:])
    except PermissionError:
        pdf_out = OUT_FALLBACK
        pages[0].save(pdf_out, "PDF", resolution=212.0, save_all=True, append_images=pages[1:])
    print(pdf_out)
    print(PNG_DIR)


if __name__ == "__main__":
    main()
