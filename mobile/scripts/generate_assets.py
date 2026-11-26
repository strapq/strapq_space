"""
Generate the strapQ Driver placeholder app assets (stdlib only: zlib + struct).

    python mobile/scripts/generate_assets.py

Writes into mobile/assets/:
  icon.png               1024x1024  dark navy tile, emerald disc with a white "Q"
  adaptive-icon.png      1024x1024  transparent, logo inside the Android safe zone
  splash.png             1242x2436  dark navy, centred logo
  notification-icon.png    96x96    white "Q" silhouette on transparent (Android status bar)

Replace these with designed artwork before a store release; the sizes match Expo's guidance.
"""
import math
import os
import struct
import zlib

NAVY = (15, 23, 42)        # #0f172a
EMERALD = (5, 150, 105)    # #059669
WHITE = (255, 255, 255)

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")


def _png(path, width, height, rows, alpha):
    """rows: iterable of bytes (already packed pixels, without the filter byte)."""
    color_type = 6 if alpha else 2
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {os.path.relpath(path)} ({len(data):,} bytes)")


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _logo_layer(x, y, cx, cy, r):
    """Return 'q' (white Q stroke), 'disc' (emerald), or None for a pixel, logo radius r."""
    d = math.hypot(x - cx, y - cy)
    ring_outer, ring_inner = r * 0.62, r * 0.40
    if ring_inner <= d <= ring_outer:
        return "q"
    # Q tail: from inside the ring towards bottom-right
    if _seg_dist(x, y, cx + r * 0.22, cy + r * 0.22, cx + r * 0.70, cy + r * 0.70) <= r * 0.11:
        return "q"
    if d <= r:
        return "disc"
    return None


def _render(width, height, bg, logo_r, disc=True, q_color=WHITE, alpha=False):
    cx, cy = width / 2.0, height / 2.0
    rows = []
    bbox = (cx - logo_r * 1.05, cx + logo_r * 1.05, cy - logo_r * 1.05, cy + logo_r * 1.05)
    bg_px = bytes(bg)
    for y in range(height):
        if y < bbox[2] or y > bbox[3]:
            rows.append(bg_px * width)
            continue
        row = bytearray()
        for x in range(width):
            if x < bbox[0] or x > bbox[1]:
                row += bg_px
                continue
            layer = _logo_layer(x + 0.5, y + 0.5, cx, cy, logo_r)
            if layer == "q":
                row += bytes(q_color + ((255,) if alpha else ()))
            elif layer == "disc" and disc:
                row += bytes(EMERALD + ((255,) if alpha else ()))
            else:
                row += bg_px
        rows.append(bytes(row))
    return rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    _png(os.path.join(OUT_DIR, "icon.png"), 1024, 1024,
         _render(1024, 1024, NAVY, 340), alpha=False)
    # Android adaptive icons crop to the inner ~66% — keep the logo well inside it
    _png(os.path.join(OUT_DIR, "adaptive-icon.png"), 1024, 1024,
         _render(1024, 1024, (0, 0, 0, 0), 260, alpha=True), alpha=True)
    _png(os.path.join(OUT_DIR, "splash.png"), 1242, 2436,
         _render(1242, 2436, NAVY, 220), alpha=False)
    # Notification icons must be a white silhouette on transparency
    _png(os.path.join(OUT_DIR, "notification-icon.png"), 96, 96,
         _render(96, 96, (0, 0, 0, 0), 46, disc=False, alpha=True), alpha=True)


if __name__ == "__main__":
    main()
