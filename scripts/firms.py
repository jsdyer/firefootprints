"""Validate NASA FIRMS NOAA-20 CSVs and save daily numeric point files."""
from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from math import isfinite
import os
from pathlib import Path
import re
import struct
import sys
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'web/data/firms'
SOURCE = 'VIIRS_NOAA20_NRT'
POINT = struct.Struct('<iiHBI')
MAX_BYTES = 110_000_000
NEEDED = {'latitude','longitude','acq_date','acq_time','confidence','frp','daynight','satellite'}
CONF = ('l','n','h')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(day):
    key = os.environ.get('FIRMS_MAP_KEY','').strip()
    if not re.fullmatch('[A-Za-z0-9_-]{12,120}', key):
        raise ValueError('Missing or malformed key')
    url = f'https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{SOURCE}/world/1/{day}'
    req = Request(url, headers={'User-Agent':'FireFootprints/1.0 (+https://coolcode.ca/firefootprints/)'})
    with build_opener(NoRedirect()).open(req, timeout=130) as res:
        payload = res.read(MAX_BYTES+1)
    if len(payload)>MAX_BYTES or key.encode() in payload:
        raise ValueError('Unexpected response')
    return payload


def parse(payload, day):
    reader = csv.DictReader(TextIOWrapper(BytesIO(payload), encoding='utf-8-sig', newline=''))
    if not NEEDED.issubset(reader.fieldnames or []):
        raise ValueError('CSV header missing')
    points = []
    for r in reader:
        if r['acq_date'] != day or r['satellite'].upper() not in ('NOAA-20','NOAA20','N20','J1','1'):
            raise ValueError('Wrong product or date')
        lat, lon, power = float(r['latitude']),float(r['longitude']),float(r['frp'])
        if not (-90<=lat<=90 and -180<=lon<=180 and isfinite(power) and 0<=power<1e7):
            raise ValueError('Invalid observation')
        hhmm = r['acq_time'].zfill(4)
        if not re.fullmatch(r'([01][0-9]|2[0-3])[0-5][0-9]',hhmm):
            raise ValueError('Invalid time')
        mins = int(hhmm[:2])*60 + int(hhmm[2:])
        flag = CONF.index(r['confidence'].lower()) + 4*('D','N').index(r['daynight'])
        points.append((round(lat*100000),round(lon*100000),mins,flag,round(power*100)))
    return b''.join(POINT.pack(*point) for point in sorted(points))


def inspect(raw, day):
    if len(raw)%POINT.size or not 1000 <= len(raw)//POINT.size <= 1100000:
        raise ValueError('Unexpected number of worldwide observations')
    hours = Counter()
    for lat,lon,mins,flag,power in POINT.iter_unpack(raw):
        if abs(lat)>9000000 or abs(lon)>18000000 or mins>=1440 or flag not in (0,1,2,4,5,6) or power>=1e9:
            raise ValueError('Invalid numeric file')
        hours[mins//60] += 1
    if len(hours)<20:
        raise ValueError('Insufficient hourly coverage')
    return {'date':day, 'count':len(raw)//POINT.size, 'sha256':sha256(raw).hexdigest()}


def dates(now):
    count = json.loads((ROOT/'config/hotspots.json').read_text())['days']
    if not isinstance(count,int) or not 1<=count<=31:
        raise ValueError('Choose 1 to 31 UTC days')
    return [(now.date()-timedelta(days=i)).isoformat() for i in range(count,0,-1)]


def verify(directory, now):
    status = json.loads((directory/'status.json').read_text())
    checked = datetime.fromisoformat(status['checked'])
    if not timedelta(0)<=now-checked<timedelta(hours=3):
        raise ValueError('Wrong check time')
    days = dates(checked)
    if {p.name for p in directory.iterdir()} != {'status.json', *(day+'.bin' for day in days)}:
        raise ValueError('Unexpected file list')
    expected = [inspect((directory/(d+'.bin')).read_bytes(), d) for d in days]
    if status != make_status(checked, expected):
        raise ValueError('File digest or counts changed')
    return status


def make_status(now, frames):
    return {'checked':now.isoformat(timespec='seconds'), 'product':SOURCE, 'days':frames,
            'count':sum(f['count'] for f in frames)}


def collect(out, now):
    out.mkdir(parents=True,exist_ok=False)
    prior = {}
    if (DATA/'status.json').exists():
        prior = {d['date']:d for d in json.loads((DATA/'status.json').read_text())['days']}
    frames = []
    for d in dates(now):
        path = DATA/(d+'.bin')
        raw = path.read_bytes() if d in prior and path.exists() else None
        if raw is None or sha256(raw).hexdigest()!=prior[d]['sha256']:
            payload = fetch(d)
            try:
                raw = parse(payload,d)
            except (ValueError,TypeError,csv.Error,KeyError):
                print('Invalid source data for',d,'bytes',len(payload),
                      'missing header fields',sorted(NEEDED-set(payload.split(b'\n',1)[0].decode(errors='ignore').strip().split(','))))
                raise
        info = inspect(raw,d)
        frames.append(info)
        print('Checked',d,info['count'],'satellite pixels',flush=True)
        (out/(d+'.bin')).write_bytes(raw)
    (out/'status.json').write_text(json.dumps(make_status(now,frames),indent=2)+'\n')
    verify(out,now)


def save(directory,now):
    status = verify(directory,now)
    DATA.mkdir(parents=True,exist_ok=True)
    for row in status['days']:
        name = row['date']+'.bin'
        (DATA/name).write_bytes((directory/name).read_bytes())
    for old in DATA.glob('????-??-??.bin'):
        if old.stem not in {r['date'] for r in status['days']}:
            old.unlink()
    (DATA/'status.json').write_text(json.dumps(status,indent=2)+'\n')


if __name__=='__main__':
    try:
        action,directory=sys.argv[1:]
        {'collect':collect,'save':save}[action](Path(directory),datetime.now(timezone.utc))
    except HTTPError as exc:
        sys.exit('FIRMS returned HTTP '+str(int(exc.code)))
    except Exception as exc:
        # Request URLs and raw error content can contain the map key.
        sys.exit('FIRMS check stopped ('+type(exc).__name__+'). Previous edition retained.')
