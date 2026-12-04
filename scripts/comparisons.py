"""Static comparison guides and small per-community files for the interactive maps."""
from html import escape as h
import json


def prepare(stage, data, config, title, cause):
    places = {p["slug"]: p for p in data["places"]}
    for key,p in places.items():
        rows = [dict(year=r["year"], ref=r["ref"], agency=r["agency"], name=title(r),
                     cause=cause(r), ha=r["hectares"], m=r["metres"], inside=r["inside"],
                     shape=r["shape"], index=i) for i,r in enumerate(p["records"])]
        result = dict(name=p["name"], slug=key, census=config["census"].get(key), records=rows)
        (stage/"data"/(key+".json")).write_text(json.dumps(result,separators=(',',':'))+'\n')
    for slug,a,b in config["pairs"]:
        if not slug or not slug.replace('-','').isalnum() or a==b or a not in places or b not in places:
            raise ValueError("Invalid comparison guide")
    return places


def pair_links(places, config, prefix):
    return ' · '.join(f'<a href="{prefix}compare/{slug}/">{h(places[a]["name"])} and {h(places[b]["name"])}</a>'
                      for slug,a,b in config["pairs"])


def comparison(data, places, config, prefix, a, b):
    radius=data['radiusKm']
    start,end=data['startYear'],data['endYear']
    def options(key):
        return ''.join(f'<option value="{slug}" {"selected" if slug==key else ""}>{h(p["name"])}, {h(p["region"])}</option>'
                       for slug,p in sorted(places.items(),key=lambda item:item[1]['name']))
    distances=''.join(f'<option value="{r}">{r} km</option>' for r in sorted({radius,*[n for n in [10,5,1] if n<radius]},reverse=True))
    return f'''<section class="compare" id="compare" data-start="{start}" data-end="{end}" data-radius="{radius}" data-prefix="{prefix}">
<h2>How close did the fires come?</h2>
<noscript>Open a community report below for its map and full list of records.</noscript>
<div id="controls" hidden class="filters"><label>First place<select id="first">{options(a)}</select></label>
<label>Second place<select id="second">{options(b)}</select></label>
<label>Within<select id="radius">{distances}</select></label>
<label>Map year<select id="when"><option value="">All years</option>{''.join(f'<option>{y}</option>' for y in range(end,start-1,-1))}</select></label></div>
<p id="notice" role="status"></p><div id="comparison-output" hidden>
<p id="highlight" tabindex="-1"></p><div class="maps" id="maps"></div>
<p class="key">The dot marks the federal place-name point. Each ring shows the selected distance. North is up. Coloured outlines are simplified and clipped at the frame. Very small polygons may disappear at this scale.</p>
<p><a href="#years">Jump to annual counts</a> · <a id="permalink">Link to this comparison</a></p><div id="shared"></div><p id="context"></p><h3>Mapped records by year</h3><p id="scale"></p>
<div class="years" id="years"></div>
</div>
<p>Try another pair · {pair_links(places,config,prefix)} · <a href="#choose">Find one community</a></p>
<p class="key">The archive includes prescribed burns. Agency thresholds and coverage vary. A blank year means no matching records here. Counts cannot establish current risk or damage.</p></section>'''


def guide(places,a,b,radius):
    stories=[]
    for key in [a,b]:
        p=places[key]
        rows=p['records']
        nearest=rows[0] if rows else None
        detail=''
        if nearest:
            detail=f'The closest mapped record was in {nearest["year"]}, about {nearest["metres"]/1000:.2f} km from the point.'
        stories.append(f'<p><a href="../../places/{key}/">{h(p["name"])}</a> has {len(rows)} mapped records within {radius} km across {len(set(r["year"] for r in rows))} years. {detail}</p>')
    # A source reference is only compared when unique on both sides.
    def unique(rows):
        out={}
        for r in rows:
            if r['ref']:
                k=(r['year'],r['agency'],r['ref'],r['hectares'])
                out[k]=None if k in out else r
        return out
    first,second=[unique(places[k]['records']) for k in (a,b)]
    common=[k for k,r in first.items() if r and second.get(k)]
    if common:
        k=max(common,key=lambda k:k[-1] or 0)
        distances=' and '.join(f'{rows[k]["metres"]/1000:.1f} km from {h(places[key]["name"])}' for rows,key in [(first,a),(second,b)])
        stories.append(f'<p>{len(common)} matching references appear in both searches. For example, the {k[0]} perimeter {h(k[2])} comes within {distances}. Adding the two counts would count it twice.</p>')
    return f'<h2>Across the full archive period</h2><h3>{h(places[a]["name"])} and {h(places[b]["name"])}</h3>'+''.join(stories)
