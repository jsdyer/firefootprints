"""Build the static pages and directory using the last validated local snapshot."""
from html import escape
import json
from pathlib import Path
import re
import shutil
import tempfile
from xml.etree import ElementTree as ET

import comparisons
import evacuations
from search_metadata import add_search_metadata

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://coolcode.ca/firefootprints/"
CATALOGUE = "https://cwfis.cfs.nrcan.gc.ca/en/catalogue/results/668421c2-4477-410b-9dd0-aea980c5b4f0"
DOWNLOADS = "https://cwfis.cfs.nrcan.gc.ca/downloads/nfdb/fire_poly/current_version/"
PROVINCES = dict(BC="British Columbia", AB="Alberta", SK="Saskatchewan", MB="Manitoba", ON="Ontario", QC="Quebec",
                 NB="New Brunswick", NS="Nova Scotia", NL="Newfoundland and Labrador", PE="Prince Edward Island",
                 YT="Yukon", NT="Northwest Territories", NU="Nunavut", PC="Parks Canada")
CAUSES = {"N":"Natural", "H":"Human", "H-PB":"Prescribed burn", "RE":"Reburn; original cause unspecified",
          "U":"Unknown or unreported", "":"Unreported"}
PARK_GUIDES = {
    "kelowna-bc": ("bear-creek-park", "Bear Creek Park"),
    "kamloops-bc": ("okanagan-and-southern-interior", "Okanagan and southern Interior parks"),
    "williams-lake-bc": ("cariboo-and-north-thompson", "Cariboo and North Thompson parks"),
    "fort-nelson-bc": ("northern-bc", "northern BC parks"),
}
COMMITMENTS = '<p data-coolcode-commitments class="commit">No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p>'


def h(value):
    return escape(str(value), quote=True)


def cause_text(record):
    cause = record["cause"].upper()
    text = CAUSES.get(cause, f'Agency code {record["cause"]}')
    if record["prescribed"].strip().upper() in {"Y","YES","1"} and cause != "H-PB":
        return f"{text} · flagged as prescribed"
    return text


def number_km(record):
    if record["inside"]:
        return "Reference point in footprint"
    metres = record["metres"]
    return "Under 0.1 km" if metres < 100 else f"{metres / 1000:.1f} km"


def source_note(status, place=None):
    places = ''
    if place:
        places = (f'<p>Community reference point: <a href="https://toponymes.rncan.gc.ca/search-place-names/unique?id={h(place["id"])}">'
                  f'Canadian Geographical Names Database, {h(place["name"])}</a> ({place["lat"]:.4f}°, {place["lon"]:.4f}°).</p>')
    editions = ', '.join(h(x) for x in status["layers"])
    return f"""<details class="sources"><summary>Sources, dates and licences</summary>
<p>Canadian Forest Service. 2025. <a href="{CATALOGUE}">Canadian National Fire Database – Agency Fire Data</a>.
Natural Resources Canada, Canadian Forest Service, Northern Forestry Centre, Edmonton, Alberta.
<a href="{DOWNLOADS}NFDB_poly_shapefile_metadata.pdf">Field definitions and attribution</a> · <a href="{DOWNLOADS}NFDB_poly_update_log.txt">Regional coverage notes</a> ·
<a href="{DOWNLOADS}NFDB_poly.zip">Download national polygons (large ZIP)</a>.</p>
<p>Source layers: {editions}. Last successful archive check: <time>{h(status["checked"])}</time>. The archive is checked monthly. Each agency submits historical perimeters on its own timetable.</p>
{places}<p>Contains information licensed under the <a href="https://open.canada.ca/en/open-government-licence-canada">Open Government Licence – Canada</a>.
BC fire perimeters are published by the BC Ministry of Forests, Lands and Natural Resource Operations, BC Wildfire Service, under the
<a href="https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc">Open Government Licence – British Columbia</a>.
Ontario data produced by Natural Resources Canada under licence with the Ontario Ministry of Natural Resources © Queen’s Printer for Ontario, 2025.
<a href="https://www.donneesquebec.ca/fr/licence/#cc-by">Québec open data licence</a>.</p></details>"""


def place_items(places, prefix):
    items = []
    for p in sorted(places, key=lambda v:v["name"].casefold()):
        count = len(p["records"])
        items.append(f'<li data-place="{h(p["name"] + " " + p["region"] + " " + PROVINCES[p["region"]])}">'
                     f'<a href="{prefix}{h(p["slug"])}/"><strong>{h(p["name"])}</strong><span>{h(PROVINCES[p["region"]])}</span>'
                     f'<small>{count} mapped {"record" if count == 1 else "records"}</small></a></li>')
    return "".join(items)


def picker(data, prefix):
    places = data["places"]
    return f"""<section class="index" aria-labelledby="choose"><h2 id="choose">Find a community</h2>
<p>Choose a place to see fires within {data["radiusKm"]} km of its named reference point.</p>
<div class="search" hidden><label for="q">Community or province</label><input id="q" type="search" placeholder="Try Jasper or Alberta" autocomplete="off"><p role="status" id="search-count"></p></div>
<ul class="place-list">{place_items(places, prefix)}</ul></section>"""


def compact_years(years):
    runs = []
    for year in sorted(years):
        if runs and runs[-1][1] == year - 1:
            runs[-1][1] = year
        else:
            runs.append([year, year])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)


def record_title(r):
    return r["name"].strip() or r["fire"].strip() or r["ref"].strip() or "Unnamed fire record"


def results(place, data):
    records = place["records"]
    if not records:
        return f'<section><h2>What the archive shows</h2><p>No mapped perimeter in this edition reaches within {data["radiusKm"]} km of this point during the search period. Smaller fires and unmapped years can be missing.</p></section>'
    rows = []
    shapes = []
    values = sorted({cause_text(r) for r in records})
    years = sorted({r["year"] for r in records}, reverse=True)
    for index, r in enumerate(records):
        area = r["hectares"]
        size = "Unreported" if area is None else ("Under 0.1" if area < 0.1 else f"{area:,.1f}")
        desc = cause_text(r)
        label = record_title(r)
        identifiers = " · ".join(dict.fromkeys(x for x in (r["fire"], r["ref"], r["agency"]) if x and x != label))
        rows.append(f'<tr data-year="{r["year"]}" data-cause="{h(desc)}" data-record="{index}" id="record-{index}">'
                    f'<td><strong>{r["year"]}</strong><br>{h(label)}<small>{h(identifiers)}</small></td><td>{h(number_km(r))}</td>'
                    f'<td>{h(desc)}</td><td>{size}</td></tr>')
        if r["shape"]:
            shapes.append(f'<path data-shape="{index}" d="{h(r["shape"])}" fill-rule="evenodd"><title>{r["year"]} · {h(label)} · {h(number_km(r))}</title></path>')
    options = lambda choices: ''.join(f'<option>{h(v)}</option>' for v in choices)
    radius = data["radiusKm"]
    units = radius * 10
    return f"""<section><h2>Mapped fire records</h2>
<div id="filters" class="filters" hidden><div><label for="year">Year</label><select id="year"><option value="">All years</option>{options(years)}</select></div>
<div><label for="cause">Reported cause</label><select id="cause"><option value="">All causes</option>{options(values)}</select></div>
<div><label for="fire">Fire name or reference</label><input id="fire" type="search" autocomplete="off"></div>
<button type="button" id="reset">Clear filters</button></div>
<p id="count" role="status">{len(records)} mapped records, nearest first.</p>
<figure><svg viewBox="{-units} {-units} {units*2} {units*2}" role="img" aria-labelledby="plot-title">
<title id="plot-title">Historical fire perimeters around {h(place["name"])}. North is up. See the table for individual records.</title>
<g class="grid"><path d="M{-units},0 H{units} M0,{-units} V{units}"/><circle r="{units//2}"/><circle r="{units-1}"/></g>
<g class="outlines">{''.join(shapes)}</g><circle class="origin" r="3"/><text x="0" y="{-units+16}" text-anchor="middle">N</text></svg>
<figcaption>Orange shapes show mapped perimeters. The dot marks {h(place["name"])}. Rings show {radius/2:g} and {radius} km; north is up. Shapes are simplified for display. Small fires may only be visible in the table.</figcaption></figure>
<div class="table-scroll" tabindex="0" role="region" aria-label="Fire records, scroll horizontally as needed"><table><caption>Nearest distance to the mapped footprint. Area refers to the entire source polygon.</caption>
<thead><tr><th scope="col">Year / agency record</th><th scope="col">Distance</th><th scope="col">Cause</th><th scope="col">Area (ha)</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>"""


def build(root=ROOT):
    tool = json.loads((root/"tool.json").read_text())
    data = json.loads((root/"web/data/places.json").read_text())
    status = json.loads((root/"web/data/status.json").read_text())
    if len(data["places"]) != status["communities"] or status["endYear"] != data["endYear"] or status["count"] < 1:
        raise ValueError("Status and community records disagree")
    slugs = [p["slug"] for p in data["places"]]
    if len(slugs) != len(set(slugs)) or any(not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', s) for s in slugs):
        raise ValueError("Invalid place route")
    template = (root/"web/index.html").read_text()
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)/"dist"
        shutil.copytree(root/"web", stage)
        # Full collection is a build input; visitors receive only the selected page and tiny status.
        (stage/"data/places.json").unlink()
        config=json.loads((root/"config/comparisons.json").read_text())
        indexed=comparisons.prepare(stage,data,config,record_title,cause_text)
        search_urls = [BASE]
        def emit(route, title, description, body, indexable=True):
            directory = stage/route
            directory.mkdir(parents=True, exist_ok=True)
            prefix = "../" * len(Path(route).parts) or "./"
            rendered = template.replace("{{TITLE}}",h(title)).replace("{{DESCRIPTION}}",h(description)).replace("{{PREFIX}}",prefix).replace("{{BODY}}",body)
            world = route=="hotspots/"
            regional = route=="evacuations/"
            if regional:
                rendered=rendered.replace('</head>','<link rel="stylesheet" href="../evacuations.css">\n</head>')
            active = 'aria-current="page"'
            rendered = rendered.replace("{{HOTSPOTS}}",active if world else "").replace("{{EVACS}}",active if regional else "").replace("{{HISTORICAL}}","" if world or regional else active)
            page_tool = dict(tool, title=title, description=description, url=tool["url"]+route)
            rendered = add_search_metadata(rendered,page_tool,category="ReferenceApplication")
            if not indexable:
                rendered = rendered.replace("</head>",'<meta name="robots" content="noindex,follow"></head>')
            (directory/"index.html").write_text(rendered,encoding="utf-8")
            if route and indexable:
                search_urls.append(BASE+route)
        evac_dir=stage/"data/evacuations"
        archive=json.loads((evac_dir/"index.json").read_bytes())
        evacuations.validate(evac_dir,archive)
        totals=(f'B.C. records begin in summer 2017. The latest saved edition includes {archive["count"]:,} fire records, '
                f'with all-clear dates through {archive["latest_clear"]}. Checked {archive["checked_at"][:10]}.')
        regional=(root/"scripts/evacuations.html").read_text().replace("{{COMMITMENTS}}",COMMITMENTS)
        emit("evacuations/","Compare past B.C. fire evacuation order and alert dates by place",
             "Look up a B.C. reference point or coordinates to check historical fire evacuation dates, compare orders with alerts and inspect archived areas.",
             regional.replace("{{TOTALS}}",h(totals)))
        sat = json.loads((stage/"data/firms/status.json").read_text())
        dates = [day["date"] for day in sat["days"]]
        if not dates or any(not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) for day in dates):
            raise ValueError("Malformed satellite dates")
        for entry in sat["days"]:
            if (stage/"data/firms"/(entry["date"]+".bin")).stat().st_size!=entry["count"]*15:
                raise ValueError("Satellite observations do not match published count")
        summary = ''.join(f'<li>{row["date"]} · {row["count"]:,} pixels</li>' for row in sat["days"])
        towns = [[p["name"]+", "+p["region"]+", CA",p["lat"],p["lon"],"",p["slug"]] for p in data["places"]]
        (stage/"data/communities.json").write_text(json.dumps(towns,ensure_ascii=False))
        html = (root/"scripts/hotspots.html").read_text().replace("{{COMMITMENTS}}",COMMITMENTS)
        html = html.replace("{{COUNTS}}",summary).replace("{{CHECKED}}",h(sat["checked"]))
        emit("hotspots/","Explore satellite hotspots worldwide","Search by town or coordinates and replay recent NASA FIRMS heat detections from NOAA-20. Compare day and night passes and download filtered observations.",
             html.replace("{{DATES}}",dates[0]+" to "+dates[-1]))
        start, end, radius = data["startYear"], data["endYear"], data["radiusKm"]
        period = f"{start}–{end}"
        total = len(data["places"])
        intro = f'<p class="intro">Compare historical wildfire maps or <a href="#choose">look up one community</a>.</p>{COMMITMENTS}'
        coverage = (f'<p class="coverage"><b>{period}</b> · {total} communities. Archive checked {h(status["checked"])}. '
                    'Historical records only. Check your local fire service for current conditions.</p>')
        _,a,b=config["pairs"][0]
        compare=comparisons.comparison(data,indexed,config,"./",a,b)
        for slug,left,right in config["pairs"]:
            names=h(indexed[left]["name"])+" and "+h(indexed[right]["name"])
            heading="Wildfire history near "+names
            description=f"Compare mapped fire records near {names}, {period}. See how close perimeters came and which years appear in each community’s records."
            panel=comparisons.comparison(data,indexed,config,"../../",left,right)
            emit(f"compare/{slug}/",heading,description,
                 f'<h1>{heading}</h1><p>{period} · Historical agency records</p>{COMMITMENTS}{panel}'
                 +comparisons.guide(indexed,left,right,radius)+source_note(status)
                 +'<p id="choose"><a href="../../places/">Browse all communities</a></p>')
        emit("", "Historical wildfires near Canadian communities",tool["description"],
             f'<div class="mast"><div><h1>Fire Footprints</h1>{intro}</div>{coverage}</div>{compare}{picker(data,"places/")}{source_note(status)}')
        emit("places/", "Canadian wildfire history by community",f"Browse {total} community profiles and compare nearby mapped fires from {period}.",
             f'<a href="../">← Fire Footprints</a><h1>Wildfire history by community</h1>{coverage}{picker(data,"")}{source_note(status)}')
        bc_points={p["name"]:p["id"] for p in json.loads((root/"config/places.json").read_bytes()) if p["region"]=="BC"}
        for p in data["places"]:
            name, area = p["name"], PROVINCES[p["region"]]
            count = len(p["records"])
            title = f"Wildfire history near {name}, {area}"
            description = f"{count} mapped fire records within {radius} km of {name} in the {period} search. Explore distance, area and reported cause."
            yr = data["agencyYears"].get(p["region"], [])
            agency = (f'Across the entire region, the {h(p["region"])} source agency has polygons for {compact_years(yr)} in this search period.' if yr else
                      "The archive contains no entries for this region’s agency in the selected period.")
            summary = ""
            if count:
                nearest = p["records"][0]
                inside = sum(r["inside"] for r in p["records"])
                summary = (f'<p class="finding">{inside} mapped {"record includes" if inside == 1 else "records include"} the reference point.</p>' if inside else
                           f'<p class="finding">Closest mapped record: {h(number_km(nearest))} from the reference point, in {nearest["year"]}.</p>')
            park_note = ""
            if p["slug"] in PARK_GUIDES:
                park_slug, label = PARK_GUIDES[p["slug"]]
                park_note = (f'<p>Planning a visit? <a href="https://coolcode.ca/parkready/records/{park_slug}/">'
                             f'Check entrances and published notices for {h(label)}</a> in Park Ready.</p>')
            if p["slug"]=="jasper-ab":
                park_note='<p><a href="https://coolcode.ca/parkvisits/places/jasper-national-park/">Explore annual visits to Jasper National Park</a>. Attendance uses fiscal years and covers the park as a whole.</p>'
            other=b if p['slug']==a else a
            comparison=f'<p><a href="../../?first={p["slug"]}&amp;second={other}#compare">Compare {h(name)} with another community on two maps →</a></p>'
            fire_history = ""
            if p["region"]=="BC" and name in bc_points:
                fire_history=f'<a href="../../evacuations/#place={h(bc_points[name])}">Check past evacuation orders and alerts at this point</a> · '
            body = f"""<a href="../">← All communities</a><h1>{h(title)}</h1><p class="intro">{h(description)}</p>{COMMITMENTS}
{summary}{comparison}<p>{fire_history}<a href="../../hotspots/?lat={p['lat']}&amp;lon={p['lon']}&amp;km=100">See recent satellite detections around {h(name)}</a></p>{results(p,data)}<section><h2>How to read this result</h2>
<p>Distances run from the federal place-name point to the nearest mapped area, including polygon holes. A fire that surrounds the point has distance zero only if the point falls in the mapped footprint. The point represents one location in the community.</p>
<p>{agency} Coverage varies by agency, year and fire size. One incident can have several records. An unknown cause can mean the cause was undetermined or the agency supplied no information.
Prescribed burns can also appear. This historical record cannot establish losses, property exposure or current fire risk.</p></section>
{park_note}{source_note(status,p)}<p><a href="../">Look up another community</a> · <a href="https://coolcode.ca/">Explore more Canadian public data</a></p>"""
            emit(f'places/{p["slug"]}/',title,description,body,indexable=count>0)
        namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
        site = ET.Element("urlset", xmlns=namespace)
        for url in search_urls:
            ET.SubElement(ET.SubElement(site,"url"),"loc").text=url
        ET.ElementTree(site).write(stage/"sitemap.xml",encoding="utf-8",xml_declaration=True)
        (stage/".nojekyll").touch()
        output=root/"dist"
        if output.exists(): shutil.rmtree(output)
        shutil.copytree(stage,output)
    print(f"Built {len(slugs)} community profiles; {len(search_urls)} sitemap URLs.")


if __name__ == "__main__":
    build()
