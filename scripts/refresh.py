"""Collect the NRCan national polygon archive; geometry processing needs Debian python3-gdal."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata
import urllib.error
import urllib.request
import zipfile

from osgeo import ogr, osr

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://cwfis.cfs.nrcan.gc.ca/downloads/nfdb/fire_poly/current_version/NFDB_poly.zip"
ogr.UseExceptions()
osr.UseExceptions()


def slug(name, region):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") + "-" + region.lower()


def reference(definition):
    srs = osr.SpatialReference()
    srs.SetFromUserInput(definition)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs


def square(radius):
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in [(-radius, -radius), (radius, -radius), (radius, radius), (-radius, radius), (-radius, -radius)]:
        ring.AddPoint_2D(x, y)
    polygon = ogr.Geometry(ogr.wkbPolygon)
    polygon.AddGeometry(ring)
    return polygon


def context(place, native, metres):
    local = reference(f"+proj=aeqd +lat_0={place['lat']} +lon_0={place['lon']} +datum=WGS84 +units=m +type=crs")
    # A densified square in the LOCAL distance projection safely contains the search circle.
    envelope = square(metres + 1000)
    envelope.Segmentize(1000)
    envelope.Transform(osr.CoordinateTransformation(local, native))
    return (place, envelope.GetEnvelope(), osr.CoordinateTransformation(native, local))


def rings(geometry):
    kind = geometry.GetGeometryName()
    if kind == "POLYGON":
        for index in range(geometry.GetGeometryCount()):
            yield geometry.GetGeometryRef(index).GetPoints()
    elif kind in ("MULTIPOLYGON", "GEOMETRYCOLLECTION"):
        for index in range(geometry.GetGeometryCount()):
            yield from rings(geometry.GetGeometryRef(index))


def outline(geometry, frame):
    # Display generalization happens only after distance has been measured on the source geometry.
    shaped = geometry.SimplifyPreserveTopology(75)
    if not shaped.IsValid():
        shaped = shaped.MakeValid()
    clipped = shaped.Intersection(frame)
    parts = []
    for points in rings(clipped):
        if len(points) >= 4:
            parts.append("M" + " ".join(f"{x / 100:.1f},{-y / 100:.1f}" for x, y, *_ in points[:-1]) + "Z")
    return "".join(parts)


def collect_layers(layers, places, start, radius):
    results = {place["slug"]: [] for place in places}
    region_years = {}
    all_keys = set()
    total = 0
    last = 0
    origin = ogr.CreateGeometryFromWkt("POINT (0 0)")
    frame = square(radius * 1000)
    for path in layers:
        source = ogr.Open(str(path))
        layer = source.GetLayer(0)
        required = {"YEAR", "SRC_AGENCY", "CAUSE", "CALC_HA", "CFS_REF_ID", "FIRE_ID", "FIRENAME", "PRESCRIBED"}
        if not required.issubset(layer.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(layer.GetLayerDefn().GetFieldCount())):
            raise ValueError("Unexpected NRCan polygon schema")
        native = layer.GetSpatialRef()
        if not native or not native.IsProjected() or abs(native.GetLinearUnits() - 1) > 1e-9:
            raise ValueError("Expected a projected metre-based source coordinate system")
        native.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        contexts = [context(place, native, radius * 1000) for place in places]
        layer.SetAttributeFilter(f"YEAR >= {start}")
        for feature in layer:
            year = int(feature["YEAR"])
            if year > dt.date.today().year:
                raise ValueError("Future perimeter year in source")
            last = max(last, year)
            agency = feature["SRC_AGENCY"] or "Unspecified"
            region_years.setdefault(agency, set()).add(year)
            geometry = feature.GetGeometryRef()
            if geometry is None or geometry.IsEmpty():
                continue
            total += 1
            x1, x2, y1, y2 = geometry.GetEnvelope()
            for place, (left, right, bottom, top), transform in contexts:
                if x1 > right or x2 < left or y1 > top or y2 < bottom:
                    continue
                local = geometry.Clone()
                local.Segmentize(1000)
                local.Transform(transform)
                distance = origin.Distance(local)
                if not math.isfinite(distance) or distance < 0:
                    raise ValueError("Unable to calculate distance")
                if distance > radius * 1000:
                    continue
                agency_id = feature["FIRE_ID"] or ""
                ref = feature["CFS_REF_ID"] or ""
                cause = (feature["CAUSE"] or "").strip()
                size = feature["CALC_HA"]
                if size is not None and (not math.isfinite(size) or size < 0):
                    size = None
                row = dict(year=year, agency=agency, fire=agency_id, ref=ref, name=feature["FIRENAME"] or "",
                           cause=cause, prescribed=(feature["PRESCRIBED"] or "").strip(), hectares=size,
                           metres=round(distance, 2), inside=(distance == 0), shape=outline(local, frame))
                results[place["slug"]].append(row)
                all_keys.add((path.name, feature.GetFID()))
        source = None
    if not all_keys or not total or last < start:
        raise ValueError("No usable national and local polygon data")
    for place in places:
        place["records"] = sorted(results[place["slug"]], key=lambda r: (r["metres"], -r["year"], r["ref"]))
    return places, last, len(all_keys), {k: sorted(v) for k, v in region_years.items()}


def extract_layers(archive, folder):
    with zipfile.ZipFile(archive) as z:
        names = [name for name in z.namelist() if name.lower().endswith(".shp")]
        if not names or len(set(Path(n).stem for n in names)) != len(names):
            raise ValueError("Missing or ambiguous polygon layers")
        for name in sorted(names):
            for member in z.namelist():
                path = Path(member)
                if path.with_suffix("") == Path(name).with_suffix("") and path.suffix.lower() in {".shp", ".shx", ".prj", ".cpg", ".dbf"}:
                    with z.open(member) as src, (folder / path.name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
            layer = folder / Path(name).name
            yield layer
            for item in folder.glob(layer.stem + ".*"):
                item.unlink()


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Rebuild from an already downloaded official ZIP")
    args = parser.parse_args()
    directory = ROOT / "web/data"
    checked = dt.datetime.now(dt.timezone.utc).date().isoformat()
    status_file = directory / "status.json"
    status = json.loads(status_file.read_text()) if status_file.exists() else {}
    config = ROOT / "config"
    settings = json.loads((config / "search.json").read_text())
    places = json.loads((config / "places.json").read_text())
    for place in places:
        place["slug"] = slug(place["name"], place["region"])
    if len({p["slug"] for p in places}) != len(places):
        raise ValueError("Duplicate community")
    fingerprint = hashlib.sha256(Path(__file__).read_bytes() + (config / "search.json").read_bytes() + (config / "places.json").read_bytes()).hexdigest()
    headers = {}
    if fingerprint == status.get("inputVersion") and status.get("etag") and (directory / "places.json").exists():
        headers["If-None-Match"] = status["etag"]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        archive = args.archive or folder / "source.zip"
        etag = None
        if not args.archive:
            try:
                response = urllib.request.urlopen(urllib.request.Request(SOURCE, headers=headers), timeout=180)
            except urllib.error.HTTPError as err:
                if err.code != 304 or "If-None-Match" not in headers:
                    raise
                write_json(status_file, dict(status, checked=checked))
                return
            with response, archive.open("wb") as out:
                shutil.copyfileobj(response, out, length=1024 * 1024)
                etag = response.headers.get("ETag")
        with zipfile.ZipFile(archive) as z:
            layers = sorted(Path(name).stem for name in z.namelist() if name.lower().endswith(".shp"))
        start, radius = settings["startYear"], settings["radiusKm"]
        if not (isinstance(start, int) and 1800 <= start <= dt.date.today().year and 1 <= radius <= 100):
            raise ValueError("Invalid configured time or distance")
        records, last, count, years = collect_layers(extract_layers(archive, folder), places, start, radius)
        if last < status.get("endYear", 0):
            raise ValueError("Source archive ends earlier than the published archive")
        data = dict(startYear=start, endYear=last, radiusKm=radius, agencyYears=years, places=records)
        status = dict(checked=checked, startYear=start, endYear=last, count=count, communities=len(places), layers=layers,
                      etag=etag, inputVersion=fingerprint, source=SOURCE)
        # The repository workflow stages these two outputs in one commit after an offline build.
        write_json(directory / "places.json", data)
        write_json(status_file, status)


if __name__ == "__main__":
    main()
