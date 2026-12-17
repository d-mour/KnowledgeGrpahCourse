"""Check whether a reference point is in Petrogradsky District."""

import itertools
import json
from functools import cache

from paths import DISTRICT_BOUNDARY


def inside_ring(point, ring):
    longitude, latitude = point
    inside = False
    for (x1, y1), (x2, y2) in itertools.pairwise(ring):
        if (y1 > latitude) != (y2 > latitude):
            crossing = x1 + (latitude - y1) * (x2 - x1) / (y2 - y1)
            if longitude < crossing:
                inside = not inside
    return inside


@cache
def boundary_rings():
    boundary = json.loads(DISTRICT_BOUNDARY.read_text(encoding="utf-8"))
    geometry = boundary["geometry"]
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError("Expected a Polygon or MultiPolygon boundary")


def in_petrograd_district(point):
    return any(
        inside_ring(point, exterior)
        and not any(inside_ring(point, hole) for hole in holes)
        for exterior, *holes in boundary_rings()
    )


if __name__ == "__main__":
    print(in_petrograd_district((30.3051, 59.9635)))
