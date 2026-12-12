"""Rebuild offline reference layers, given GeoNames and Natural Earth downloads."""
from pathlib import Path
from zipfile import ZipFile
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'web/data'


def save(name,data):
    (DATA/name).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')


def cities(filename,regions):
    admin = {}
    for line in Path(regions).read_text().splitlines():
        fields=line.split('\t')
        if len(fields)>2:
            admin[fields[0]]=fields[1]
    towns=[]
    with ZipFile(filename) as z:
        for row in z.read('cities15000.txt').decode().splitlines():
            f=row.split('\t')
            city,region,country=f[1],admin.get(f[8]+'.'+f[10],''),f[8]
            label=', '.join(t for t in [city,'' if region==city else region,country] if t)
            towns.append((int(f[14]),[label,float(f[4]),float(f[5]),f[2] if f[2]!=city else '']))
    save('towns.json',[town for _,town in sorted(towns,reverse=True)])
    print('Towns:',len(towns))


def borders(filename):
    import shapefile
    borders=[]
    for rec in shapefile.Reader(filename).iterShapeRecords():
        sh=rec.shape
        pieces=[]
        for start,end in zip(sh.parts,list(sh.parts[1:])+[len(sh.points)]):
            coords=[]
            for x,y in sh.points[start:end]:
                pair=f'{x:.2f},{-y:.2f}'
                if not coords or coords[-1]!=pair:
                    coords.append(pair)
            if len(coords)>3:
                pieces.append('M'+' '.join(coords)+'Z')
        borders.append([rec.record['NAME_EN'],[round(n,3) for n in sh.bbox],''.join(pieces)])
    save('borders.json',borders)
    print('Borders:',len(borders))


if __name__=='__main__':
    cities(sys.argv[1],sys.argv[2])
    borders(sys.argv[3])
