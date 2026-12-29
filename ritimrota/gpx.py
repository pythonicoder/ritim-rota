"""Converts a route to GPX, which phone and watch apps can open."""

import xml.etree.ElementTree as ET

from .models import WalkPlan


def to_gpx(plan: WalkPlan) -> bytes:
    root = ET.Element(
        "gpx",
        {"version": "1.1", "creator": "Ritim Rota", "xmlns": "http://www.topografix.com/GPX/1/1"},
    )
    for stop in plan.stops:
        point = ET.SubElement(root, "wpt", lat=str(stop.poi.lat), lon=str(stop.poi.lon))
        ET.SubElement(point, "name").text = stop.poi.name
        ET.SubElement(point, "desc").text = f"{stop.begin:%H:%M}"
    track = ET.SubElement(root, "trk")
    ET.SubElement(track, "name").text = f"Ritim Rota {plan.start.name}".strip()
    for leg in plan.legs:
        segment = ET.SubElement(track, "trkseg")
        for lat, lon in leg.geometry:
            ET.SubElement(segment, "trkpt", lat=str(lat), lon=str(lon))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
