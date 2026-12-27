"""Draw the project logo: Kitchener's water mains, from the network table the reports already publish.

    python scripts/make_logo.py            -> docs/logo.svg

The mark is every main in the City's inventory (reports/data/network_map_lines.csv), drawn as one
path on a dark rounded square. Coordinates are rounded to whole units of a 1024 grid, and lines
shorter than a unit are dropped, which keeps the file small without changing how it looks.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZE, PAD = 1024, 120


def main(out: Path = ROOT / "docs" / "logo.svg") -> None:
    with open(ROOT / "reports" / "data" / "network_map_lines.csv", newline="") as f:
        lines = [tuple(float(r[k]) for k in ("x0", "y0", "x1", "y1")) for r in csv.DictReader(f)]
    xs = [v for seg in lines for v in (seg[0], seg[2])]
    ys = [v for seg in lines for v in (seg[1], seg[3])]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    s = (SIZE - 2 * PAD) / max(x1 - x0, y1 - y0)
    ox = (SIZE - (x1 - x0) * s) / 2
    oy = (SIZE - (y1 - y0) * s) / 2
    seen, parts = set(), []
    for a, b, c, d in lines:
        p = (round(ox + (a - x0) * s), round(SIZE - oy - (b - y0) * s))
        q = (round(ox + (c - x0) * s), round(SIZE - oy - (d - y0) * s))
        if p == q or (p, q) in seen or (q, p) in seen:
            continue
        seen.add((p, q))
        parts.append(f"M{p[0]} {p[1]}l{q[0] - p[0]} {q[1] - p[1]}")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}" role="img" '
           f'aria-label="Kitchener Operations Lab: the City\'s water mains">\n'
           f'<rect width="{SIZE}" height="{SIZE}" rx="200" fill="#06110e"/>\n'
           f'<path d="{"".join(parts)}" fill="none" stroke="#34d6a8" stroke-width="3.2" stroke-linecap="round" '
           f'stroke-linejoin="round"/>\n</svg>\n')
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({len(parts):,} lines, {len(svg) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
