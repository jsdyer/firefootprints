import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from osgeo import ogr
except ImportError:
    ogr = None

@unittest.skipUnless(ogr, "GDAL installed in the collector job")
class GeometryTests(unittest.TestCase):
    def test_footprints_preserve_holes_and_multipart(self):
        from refresh import outline, square
        origin = ogr.CreateGeometryFromWkt("POINT (0 0)")
        poly = ogr.CreateGeometryFromWkt("MULTIPOLYGON (((-500 -500, 500 -500, 500 500, -500 500, -500 -500),(-200 -200,-200 200,200 200,200 -200,-200 -200)),((800 800,900 800,900 900,800 900,800 800)))")
        self.assertEqual(origin.Distance(poly), 200)
        self.assertEqual(outline(poly, square(1000)).count("M"),3)
        self.assertEqual(origin.Distance(square(300)),0)
