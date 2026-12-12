import {test} from 'node:test';
import assert from 'node:assert/strict';
import {point,distance,decode,select,projection,townsMatching,csvRow} from '../web/thermal-model.mjs';

test('coordinates and great-circle distances across the date line',()=>{
  assert.equal(point(' ',0),null);
  assert.equal(point(91,180),null);
  assert.equal(point(0,-181),null);
  const a=point(0,179.9),b=point(0,-179.9);
  assert.equal(Math.round(distance(a,b)),22);
  const map=projection(a,50,1440,720);
  const xy=map.plot(b);
  assert.ok(xy[0]>720 && xy[0]<1440);
  assert.ok(distance(b,map.invert(...xy))<1e-7);
  const points=[{...b,confidence:2,night:true},{...a,confidence:0,night:false}];
  assert.equal(select(points,a,25,'all',0).length,2);
  assert.equal(select(points,a,25,'night',1).length,1);
  assert.equal(select(points,a,10,'night',0).length,0);
  assert.equal(select(points,null,0,'day',1).length,0);
});

test('fixed-width file decoding agrees with CSV export',()=>{
  const b=new ArrayBuffer(15), v=new DataView(b);
  v.setInt32(0,-4520000,true);
  v.setInt32(4,10600000,true);
  v.setUint16(8,85,true); v.setUint8(10,5); v.setUint32(11,10593,true);
  const [p]=decode(b,1);
  assert.equal(csvRow('2026-05-11',p),'2026-05-11,01:25,-45.2,106,N,Nominal,105.93,,VIIRS_NOAA20_NRT');
  assert.throws(()=>decode(b,2));
  v.setUint8(10,7);
  assert.throws(()=>decode(b,1));
});

test('city search handles accents and multiple words',()=>{
  const towns=[{key:'west montreal, ca'},{key:'montreal, quebec, ca'}];
  assert.equal(townsMatching(towns,'Montréal')[0],towns[1]);
  assert.deepEqual(townsMatching(towns,'montréal, québec'),[towns[1]]);
});
