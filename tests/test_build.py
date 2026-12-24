import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build import BASE, ROOT, build, cause_text, number_km


class CommunityPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.data = json.loads((ROOT / "web/data/places.json").read_text())
        cls.status = json.loads((ROOT / "web/data/status.json").read_text())

    def test_scoped_indexable_routes_and_canonicals(self):
        dist = ROOT / "dist"
        urls = {node.text for node in ET.parse(dist / "sitemap.xml").findall(".//{*}loc")}
        expected = {BASE, BASE + "places/", BASE + "hotspots/", BASE + "evacuations/"}
        regional=(dist/"evacuations/index.html").read_text()
        self.assertIn('href="../evacuations/" aria-current="page"',regional)
        self.assertIn("EmergencyInfoBC",regional)
        self.assertNotIn("{{",regional)
        self.assertIn("../../evacuations/#place=JDIGT",(dist/"places/fort-nelson-bc/index.html").read_text())
        sat=(dist/"hotspots/index.html").read_text()
        self.assertIn('href="../hotspots/" aria-current="page"', sat)
        self.assertIn('VIIRS_NOAA20_NRT',sat)
        self.assertNotIn('{{',sat)
        config=json.loads((ROOT/"config/comparisons.json").read_text())
        for slug,a,b in config["pairs"]:
            route="compare/"+slug+"/"
            expected.add(BASE+route)
            page=(dist/route/"index.html").read_text()
            self.assertIn(f'rel="canonical" href="{BASE}{route}"',page)
            self.assertIn('Across the full archive period',page)
            for key in (a,b):
                self.assertIn(f'../../places/{key}/',page)
                self.assertTrue((dist/"data"/(key+".json")).exists())
        directory = (dist / "places/index.html").read_text()
        for place in self.data["places"]:
            route = f'places/{place["slug"]}/'
            self.assertIn(f'href="{place["slug"]}/"', directory)
            page = (dist / route / "index.html").read_text()
            self.assertIn(f'rel="canonical" href="{BASE}{route}"', page)
            self.assertIn("Canadian National Fire Database", page)
            if place["records"]:
                expected.add(BASE + route)
                self.assertIn("<tbody><tr", page)
                self.assertIn('class="outlines"', page)
            else:
                self.assertIn("noindex,follow", page)
        self.assertEqual(expected, urls)

    def test_source_metadata_and_distances(self):
        self.assertEqual(self.status["communities"], len(self.data["places"]))
        all_counts = 0
        for p in self.data["places"]:
            records = p["records"]
            distances = [r["metres"] for r in records]
            self.assertEqual(distances, sorted(distances))
            self.assertTrue(all(0 <= d <= self.data["radiusKm"] * 1000 for d in distances))
            self.assertTrue(all(self.data["startYear"] <= r["year"] <= self.data["endYear"] for r in records))
            all_counts += len(records)
        self.assertGreaterEqual(all_counts,self.status["count"])
        self.assertEqual(number_km({"inside":False,"metres":14}), "Under 0.1 km")
        self.assertEqual(cause_text({"cause":"U","prescribed":""}), "Unknown or unreported")
        self.assertEqual(cause_text({"cause":"","prescribed":""}), "Unreported")
