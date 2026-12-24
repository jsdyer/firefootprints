"""Collect complete B.C. rescinded fire records. Keep earlier editions addressable."""
import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/evacuations.json"
OUT = ROOT / "web/data/evacuations"


def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, sort_keys=True).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def day(s):
    if s is None:
        return None
    parsed = date.fromisoformat(s.removesuffix("Z"))
    if not 1900 <= parsed.year <= 2200:
        raise ValueError("Unrecognized date")
    return parsed.isoformat()


def coordinates(x, y):
    if not (-141 <= x <= -110 and 46 <= y <= 62):
        raise ValueError(f"Unexpected WGS84 coordinates {x} {y}")


def geometry(geom):
    if geom["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError("Expected an area")
    polys = geom["coordinates"]
    if geom["type"] == "Polygon":
        polys = [polys]
    west, south, east, north = 180, 90, -180, -90
    if not polys:
        raise ValueError("Empty geometry")
    for polygon in polys:
        if not polygon:
            raise ValueError("Missing exterior")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("Open polygon")
            for x,y in ring:
                coordinates(x,y)
                west,south,east,north = min(west,x),min(south,y),max(east,x),max(north,y)
    return [west,south,east,north], polys


def starts(p, kind):
    # Keep slot number, even if an earlier field is empty.
    return [day(p[key]) for key in [f"START_{kind}_DATE"] +
            [f"{kind}_DATE_{i}" for i in range(2,6)]]


def records(raw):
    features = raw["features"]
    if (not features or raw["numberMatched"] != len(features)
            or raw["numberReturned"] != len(features)
            or not raw["crs"]["properties"]["name"].endswith("::4326")):
        raise ValueError("B.C. download incomplete or CRS changed")
    rows, shapes, keys = {}, {}, set()
    for feature in features:
        p = feature["properties"]
        if p["EVENT_TYPE"] != "Fire":
            continue
        key = p["EMRG_OAAH_SYSID"]
        if (not isinstance(key,int) or key in keys or p["ORDER_ALERT_STATUS"] != "All Clear"
                or not p["EVENT_NAME"] or not p["ALL_CLEAR_DATE"]):
            raise ValueError(f"Unverified historical fire record {key}")
        keys.add(key)
        box, poly = geometry(feature["geometry"])
        shape = digest(encode(poly))[:24]
        if shape in shapes and shapes[shape] != poly:
            raise ValueError("Geometry key collision")
        shapes[shape] = poly
        row = dict(event=p["EVENT_NAME"], number=p["EVENT_NUMBER"], zone=p["ORDER_ALERT_NAME"],
                   agency=p["ISSUING_AGENCY"], order=starts(p,"ORDER"), alert=starts(p,"ALERT"),
                   tactical=day(p["START_TACTICAL_EVACUATION_DATE"]), clear=day(p["ALL_CLEAR_DATE"]),
                   box=box, shape=shape)
        rows.setdefault(encode(row), dict(row,ids=[]))["ids"].append(key)
    if not rows:
        raise ValueError("No fire records")
    for r in rows.values():
        r["ids"].sort()
    return sorted(rows.values(),key=lambda v:v["ids"][0]), shapes


def places(path, settings):
    hits = {}
    with zipfile.ZipFile(path) as archive:
        csvfile, = [p for p in archive.namelist() if p.endswith(".csv")]
        if archive.getinfo(csvfile).file_size > 50_000_000:
            raise ValueError("Unexpected gazetteer size")
        with io.TextIOWrapper(archive.open(csvfile),encoding="utf-8-sig") as stream:
            for r in csv.DictReader(stream):
                if r["Generic Category"] not in settings["place_categories"]:
                    continue
                key,name = r["CGNDB ID"],r["Geographical Name"]
                lon,lat = float(r["Longitude"]), float(r["Latitude"])
                coordinates(lon,lat)
                if not key or not name or key in hits:
                    raise ValueError("Missing or duplicate point")
                hits[key]=dict(id=key,name=name,lon=lon,lat=lat,area=r["Location"],kind=r["Generic Term"])
    if not hits or not set(settings["examples"]) <= hits.keys():
        raise ValueError("Review gazetteer and example IDs")
    return sorted(hits.values(),key=lambda p:(p["name"].casefold(),p["id"]))


def fetch(source, dest):
    subprocess.run(["curl","--retry","2","--max-time","440","--fail","--silent","--show-error",
                    "--location","--compressed",source,"-o",str(dest)],check=True)


def publish_file(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=data:
            raise ValueError("Never overwrite an archived file")
    else:
        path.write_bytes(data)


def validate(root, status):
    if not status["editions"]:
        raise ValueError("Empty archive")
    for i,edition in enumerate(status["editions"]):
        data=(root/edition["file"]).read_bytes()
        if digest(data)!=edition["sha256"]:
            raise ValueError("Broken edition link")
        doc=json.loads(data)
        if sum(len(r["ids"]) for r in doc["records"])!=edition["count"]:
            raise ValueError("Record count mismatch")
        if i==len(status["editions"])-1:
            if any(status[f]!=edition[f] for f in ("count","places","latest_clear")):
                raise ValueError("Published totals disagree")
            for key,ref in doc["parts"].items():
                if digest((root/ref["file"]).read_bytes())!=ref["sha256"]:
                    raise ValueError(f"Bad polygon batch {key}")
        elif any(not (root/ref["file"]).is_file() for ref in doc["parts"].values()):
            raise ValueError("Missing earlier polygons")


def refresh(raw, gazetteer, settings, out=OUT):
    meta=out/"index.json"
    status=json.loads(meta.read_bytes()) if meta.exists() else {"editions":[]}
    rows, shapes=records(raw)
    points=places(gazetteer, settings)
    totals={"count":sum(len(r["ids"])for r in rows),"places":len(points),
            "latest_clear":max(r["clear"] for r in rows)}
    if status["editions"]:
        for field in ("count","places"):
            if totals[field] < status[field]*settings["minimum_fraction"]:
                raise ValueError(f"Unexpected drop in {field}. Inspect source before publishing.")
    groups=defaultdict(dict)
    for key,poly in shapes.items():
        groups[key[:2]][key]=poly
    parts={}
    prior = {}
    if status["editions"]:
        prior = json.loads((out/status["editions"][-1]["file"]).read_bytes())["parts"]
    for k,batch in groups.items():
        plain = encode(batch)
        # zlib builds can differ between runners. Reuse the last identical geometry.
        if k in prior and prior[k].get("uncompressed")==digest(plain):
            parts[k] = prior[k]
            continue
        payload=gzip.compress(plain,compresslevel=6,mtime=0)
        sha=digest(payload)
        file=f"shapes/{sha[:24]}.bin"
        publish_file(out,file,payload)
        parts[k]={"file":file,"sha256":sha,"uncompressed":digest(plain)}
    doc={"records":rows,"places":points,"parts":parts,"examples":settings["examples"],
         "sources":{key:settings[key] for key in ("polygons","places")}}
    # Use exactly the same boundary and hole tests as a custom browser lookup.
    populated=subprocess.run(["node",str(ROOT/"scripts/index-evacuations.mjs")],
            input=encode({"records":rows,"shapes":shapes,"places":points}),stdout=subprocess.PIPE,check=True)
    matches=json.loads(populated.stdout)
    if len(matches)!=len(points) or not any(matches):
        raise ValueError("No point coverage")
    for point,ids in zip(points,matches):
        point["matches"]=ids
    data=encode(doc)
    sha=digest(data)
    checked=datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not status["editions"] or status["editions"][-1]["sha256"]!=sha:
        file=f"editions/{sha[:24]}.json"
        publish_file(out,file,data)
        status["editions"].append(dict(**totals,file=file,sha256=sha,captured=checked))
    status.update(**totals,checked_at=checked,source_time=raw["timeStamp"],matched_places=sum(bool(m) for m in matches))
    validate(out,status)
    temp=out/"index.tmp"
    temp.write_bytes(encode(status))
    temp.replace(meta)
    print("Fire records",totals["count"],"distinct histories",len(rows),"shapes",len(parts),
          "matching places",status["matched_places"],"editions",len(status["editions"]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--polygons",type=Path)
    parser.add_argument("--places",type=Path)
    args=parser.parse_args()
    config=json.loads(CONFIG.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        files={}
        for key in ("polygons","places"):
            files[key]=getattr(args,key) or Path(tmp)/key
            if not getattr(args,key):
                fetch(config[key],files[key])
        refresh(json.loads(files["polygons"].read_bytes()),files["places"],config)


if __name__=="__main__":
    main()
