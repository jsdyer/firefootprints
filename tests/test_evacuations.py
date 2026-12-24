from pathlib import Path
import sys
import tempfile
import zipfile
import unittest
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from evacuations import refresh, records, validate, geometry, OUT


def row(n,kind="Fire"):
    p=dict(EMRG_OAAH_SYSID=n,EVENT_TYPE=kind,ORDER_ALERT_STATUS='All Clear',
           EVENT_NAME='Local fire',EVENT_NUMBER='BC123',ORDER_ALERT_NAME='West',
           ISSUING_AGENCY='Town',ALL_CLEAR_DATE='2020-07-11Z',
           START_ORDER_DATE='2020-07-07Z',START_ALERT_DATE='2020-07-04Z',
           START_TACTICAL_EVACUATION_DATE=None)
    for action in ('ALERT','ORDER'):
        for i in range(2,6):
            p[f'{action}_DATE_{i}']=None
    return {"properties":p,"geometry":{"type":"Polygon","coordinates":[[
        [-125,49],[-125,51],[-123,51],[-123,49],[-125,49]
    ]]}}


def raw():
    return dict(features=[row(11),row(17),row(25,'Flood')],numberMatched=3,numberReturned=3,
                timeStamp="2025-01-01T00:00:00Z",crs={"properties":{"name":"EPSG::4326"}})


class History(unittest.TestCase):
    def test_explicit_fire_filter_and_merging(self):
        rows,shapes=records(raw())
        self.assertEqual(len(shapes),1)
        self.assertEqual(rows[0]['ids'],[11,17])
        with self.assertRaises(ValueError):records(dict(raw(),numberMatched=4))
        with self.assertRaises(ValueError):geometry(dict(type='Polygon',coordinates=[[[1,2]]]))
        invalid=raw()
        invalid['features'][0]['properties']['ORDER_ALERT_STATUS']='Active'
        with self.assertRaises(ValueError):records(invalid)

    def test_growing_points_and_preserved_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            gaz=out/'names.zip'
            def write(extra=''):
                with zipfile.ZipFile(gaz,'w') as z:
                    z.writestr('test.csv','CGNDB ID,Geographical Name,Generic Category,Longitude,Latitude,Location,Generic Term\n'
                               'P0,One,Populated Place,-124,50,North,Town\n'+extra)
            config={'examples':['P0'],'polygons':'WFS','places':'CSV',
                    'place_categories':['Populated Place'],'minimum_fraction':0.9}
            src=raw()
            write()
            def read():
                return json.loads((out/'index.json').read_bytes())
            refresh(src,gaz,config,out)
            first=read()['editions'][0]
            frozen=(out/first['file']).read_bytes()
            src['features'].reverse()
            refresh(src,gaz,config,out)
            self.assertEqual(read()['editions'],[first])
            write('P1,Other,Populated Place,-124.8,50,BC,City\n')
            config['examples'].append('P1')
            refresh(src,gaz,config,out)
            newest=json.loads((out/read()['editions'][-1]['file']).read_bytes())
            self.assertEqual(len(read()['editions']),2)
            self.assertEqual(newest['places'][1]['matches'],[0])
            self.assertEqual((out/first['file']).read_bytes(),frozen)
            src['features'][1]['properties']['START_ORDER_DATE']='2020-07-09Z'
            refresh(src,gaz,config,out)
            self.assertEqual(len(read()['editions']),3)
            with self.assertRaises(ValueError):refresh(dict(src,numberReturned=1),gaz,config,out)
            self.assertEqual(len(read()['editions']),3)

    def test_saved_archive(self):
        data=json.loads((OUT/'index.json').read_bytes())
        validate(OUT,data)
        self.assertGreater(data['matched_places'],0)
