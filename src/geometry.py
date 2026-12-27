"""Generate geographic paths. Input GeoJSON under MIT, see assets/legal."""

import json, sys
from pathlib import Path


def poly(r):
    return [(round((x - 94) * 20, 1), round((7 - y) * 20, 1)) for x, y, *_ in r]


def area(r):
    return abs(sum(x * y1 - x1 * y for (x, y), (x1, y1) in zip(r, r[1:])))


def feature(f):
    g = f["geometry"]
    p = f["properties"]
    name = p["PROVINSI"].replace("Daerah Istimewa", "DI")
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    rings = [poly(r) for s in polys for r in s]
    main = max(rings, key=area)
    x, y = zip(*main)
    center = [round((min(a) + max(a)) / 2, 1) for a in (x, y)]
    paths = "".join(
        "M" + " ".join(f"{a:g},{b:g}" for a, b in r) + "Z"
        for r in rings
        if area(r) > 0.3 or r == main
    )
    return dict(name=name, d=paths, xy=center)


if __name__ == "__main__":
    data = [feature(f) for f in json.load(open(sys.argv[1]))["features"]]
    assert len(set(x["name"] for x in data)) == 38
    Path("assets/provinces.json").write_text(json.dumps(data, separators=(",", ":")))
