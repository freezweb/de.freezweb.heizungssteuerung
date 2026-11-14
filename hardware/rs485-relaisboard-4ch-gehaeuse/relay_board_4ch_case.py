from math import cos, sin, pi
from pathlib import Path

# Dimensions in mm. Board values are based on the visible "Relay Board-4 V1.06"
# module and a matching listing. Measure the real board before final use.
BOARD_X = 78.0
BOARD_Y = 77.0
BASE_MARGIN = 3.0
BOTTOM = 2.6
PCB_THICKNESS = 1.6
FEET_H = 2.0
STANDOFF_H = 3.0
STANDOFF_R = 4.2
PIN_R = 0.95
PIN_H = STANDOFF_H + PCB_THICKNESS + 0.6
SNAP_W = 7.0
SNAP_FINGER = 1.1
SNAP_OVERLAP = 1.4
SNAP_RAMP_H = 1.1
SNAP_CLEARANCE = 0.25

# Hole centers relative to the PCB lower-left corner. These are visible on the
# photos and are the only mechanical holding points used by this revision.
HOLES = [
    (3.3, 3.3),
    (BOARD_X - 3.3, 3.3),
    (3.3, BOARD_Y - 3.3),
    (BOARD_X - 3.3, BOARD_Y - 3.3),
]

OUTER_X = BOARD_X + 2 * BASE_MARGIN
OUTER_Y = BOARD_Y + 2 * BASE_MARGIN
BOARD_OX = BASE_MARGIN
BOARD_OY = BASE_MARGIN


def tri(out, a, b, c):
    out.append((a, b, c))


def box(out, x0, y0, z0, x1, y1, z1):
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2),  # bottom
        (4, 5, 6), (4, 6, 7),  # top
        (0, 1, 5), (0, 5, 4),
        (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6),
        (3, 0, 4), (3, 4, 7),
    ]
    for f in faces:
        tri(out, v[f[0]], v[f[1]], v[f[2]])


def cylinder(out, cx, cy, z0, z1, r, segments=48):
    for i in range(segments):
        a0 = 2 * pi * i / segments
        a1 = 2 * pi * (i + 1) / segments
        c0 = (cx, cy, z0)
        c1 = (cx, cy, z1)
        p0b = (cx + r * cos(a0), cy + r * sin(a0), z0)
        p1b = (cx + r * cos(a1), cy + r * sin(a1), z0)
        p0t = (cx + r * cos(a0), cy + r * sin(a0), z1)
        p1t = (cx + r * cos(a1), cy + r * sin(a1), z1)
        tri(out, p0b, p1b, p1t)
        tri(out, p0b, p1t, p0t)
        tri(out, c0, p1b, p0b)
        tri(out, c1, p0t, p1t)


def frustum(out, cx, cy, z0, z1, r0, r1, segments=48):
    for i in range(segments):
        a0 = 2 * pi * i / segments
        a1 = 2 * pi * (i + 1) / segments
        p0b = (cx + r0 * cos(a0), cy + r0 * sin(a0), z0)
        p1b = (cx + r0 * cos(a1), cy + r0 * sin(a1), z0)
        p0t = (cx + r1 * cos(a0), cy + r1 * sin(a0), z1)
        p1t = (cx + r1 * cos(a1), cy + r1 * sin(a1), z1)
        tri(out, p0b, p1b, p1t)
        tri(out, p0b, p1t, p0t)


def snap_hook(out, x0, x1, y_edge, z_base, z_board_top, side):
    """Outside snap hook connected to the base.

    side = "lower" hooks over the lower PCB edge and projects toward +Y.
    side = "upper" hooks over the upper PCB edge and projects toward -Y.
    """
    z_lip = z_board_top + SNAP_CLEARANCE
    z_top = z_lip + SNAP_RAMP_H
    if side == "lower":
        y0 = y_edge - SNAP_FINGER
        y1 = y_edge
        y2 = y_edge + SNAP_OVERLAP
    else:
        y0 = y_edge
        y1 = y_edge + SNAP_FINGER
        y2 = y_edge - SNAP_OVERLAP

    # Upright flexible wall. It touches the PCB edge side, so every following
    # lip/ramp solid is physically connected to this wall.
    box(out, x0, min(y0, y1), z_base, x1, max(y0, y1), z_top)

    # Flat retaining lip above the PCB.
    box(out, x0, min(y_edge, y2), z_lip, x1, max(y_edge, y2), z_lip + 0.35)

    # Sloped insertion face, sharing an edge with the upright wall and the lip.
    # This is a triangular prism, not a detached wedge.
    if side == "lower":
        v = [
            (x0, y_edge, z_lip + 0.35), (x1, y_edge, z_lip + 0.35),
            (x0, y2, z_lip + 0.35), (x1, y2, z_lip + 0.35),
            (x0, y_edge, z_top), (x1, y_edge, z_top),
        ]
    else:
        v = [
            (x0, y_edge, z_lip + 0.35), (x1, y_edge, z_lip + 0.35),
            (x0, y2, z_lip + 0.35), (x1, y2, z_lip + 0.35),
            (x0, y_edge, z_top), (x1, y_edge, z_top),
        ]
    faces = [
        (0, 1, 3), (0, 3, 2),  # flat lower face connected to lip
        (0, 4, 5), (0, 5, 1),  # vertical face connected to wall
        (2, 3, 5), (2, 5, 4),  # sloped face
        (0, 2, 4),             # left cap
        (1, 5, 3),             # right cap
    ]
    for f in faces:
        tri(out, v[f[0]], v[f[1]], v[f[2]])


def write_stl(path, triangles, name):
    with open(path, "w", encoding="ascii") as f:
        f.write(f"solid {name}\n")
        for a, b, c in triangles:
            f.write("  facet normal 0 0 0\n")
            f.write("    outer loop\n")
            for x, y, z in (a, b, c):
                f.write(f"      vertex {x:.4f} {y:.4f} {z:.4f}\n")
            f.write("    endloop\n")
            f.write("  endfacet\n")
        f.write(f"endsolid {name}\n")


def make_base():
    t = []

    # Insulating bottom plate, slightly larger than the PCB.
    box(t, 0, 0, FEET_H, OUTER_X, OUTER_Y, FEET_H + BOTTOM)

    # Raised feet create a guaranteed air/plastic gap to a metal mounting plate.
    foot_w = 12.0
    for x0 in (0, OUTER_X - foot_w):
        for y0 in (0, OUTER_Y - foot_w):
            box(t, x0, y0, 0, x0 + foot_w, y0 + foot_w, FEET_H)
    box(t, OUTER_X / 2.0 - foot_w / 2.0, 0, 0, OUTER_X / 2.0 + foot_w / 2.0, foot_w, FEET_H)
    box(t, OUTER_X / 2.0 - foot_w / 2.0, OUTER_Y - foot_w, 0, OUTER_X / 2.0 + foot_w / 2.0, OUTER_Y, FEET_H)

    # Four centering pins through the existing PCB corner holes. These do not
    # retain the board; the outside snap hooks do that.
    z_plate = FEET_H + BOTTOM
    board_bottom_z = z_plate + STANDOFF_H
    board_top_z = board_bottom_z + PCB_THICKNESS
    for hx, hy in HOLES:
        cx = BOARD_OX + hx
        cy = BOARD_OY + hy
        cylinder(t, cx, cy, z_plate, z_plate + STANDOFF_H, STANDOFF_R)
        cylinder(t, cx, cy, board_bottom_z, z_plate + PIN_H, PIN_R)

    # Outside snap hooks at the four corner zones on the free long edges. They
    # leave the left/right terminal sides untouched.
    for cx in (BOARD_OX + 8.0, BOARD_OX + BOARD_X - 8.0):
        x0 = cx - SNAP_W / 2.0
        x1 = cx + SNAP_W / 2.0
        snap_hook(t, x0, x1, BOARD_OY, z_plate, board_top_z, side="lower")
        snap_hook(t, x0, x1, BOARD_OY + BOARD_Y, z_plate, board_top_z, side="upper")

    return t


def main():
    out_dir = Path(__file__).resolve().parent
    write_stl(out_dir / "relay_board_4ch_base.stl", make_base(), "relay_board_4ch_base")
    print(f"Wrote STL files to {out_dir}")
    print(f"Outer size: {OUTER_X:.1f} x {OUTER_Y:.1f} mm")


if __name__ == "__main__":
    main()
