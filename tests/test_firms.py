from datetime import datetime, timezone
from pathlib import Path
import sys, unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import firms

class FirmsTests(unittest.TestCase):
    day='2026-12-11'
    header='latitude,longitude,acq_date,acq_time,daynight,satellite,confidence,frp\n'
    sample='49.10401,-122.65,2026-12-11,0201,D,N20,n,3.42\n'
    def test_numeric_csv_only(self):
        raw=firms.parse((self.header+self.sample).encode(),self.day)
        self.assertEqual(firms.POINT.unpack(raw),(4910401,-12265000,121,1,342))
        for row in ('<html>',self.header+self.sample.replace('D,','Z,'),self.header+self.sample.replace('0201','2400'),
                    self.header+self.sample.replace('N20','N21'),self.header+self.sample.replace('3.42','NaN')):
            with self.assertRaises(ValueError):
                firms.parse(row.encode(),self.day)
    def test_complete_batch_verification(self):
        now=datetime(2026,12,12,10,tzinfo=timezone.utc)
        def get(day):
            return (self.header+''.join(self.sample.replace(self.day,day).replace('0201',f'{i%24:02d}05') for i in range(1100))).encode()
        with TemporaryDirectory() as tmp,patch.object(firms,'DATA',Path(tmp)/'saved'),patch.object(firms,'fetch',side_effect=get):
            path=Path(tmp)/'out'
            firms.collect(path,now)
            firms.save(path,now)
            checked=firms.verify(firms.DATA,now)
            self.assertEqual(checked['count'],1100*len(firms.dates(now)))
            (path/(self.day+'.bin')).write_bytes(b'bad')
            with self.assertRaises(ValueError):firms.save(path,now)
            self.assertEqual(checked,firms.verify(firms.DATA,now))
    def test_failed_lookups_never_follow_redirects(self):
        self.assertIsNone(firms.NoRedirect().redirect_request(None, None))
        with patch.dict('os.environ',{'FIRMS_MAP_KEY':'invalid/key'}):
            with self.assertRaises(ValueError):firms.fetch(self.day)
