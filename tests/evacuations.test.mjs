import test from 'node:test';
import assert from 'node:assert/strict';
import {covers,candidate,calendarDays,calendarMonths,analyze,union,pointOf,exportCsv,findPlaces} from '../web/evacuation-model.mjs';

const date=d=>'2024-05-'+String(d).padStart(2,'0');
const fixture=(order,alert,clear,extra={})=>analyze({
  ids:[10],event:'Example',order:order.map(date),alert:alert.map(date),clear:date(clear),...extra
});

test('separate pieces and holes with explicit boundary semantics',()=>{
  const ring=(a,b)=>[[a,a],[a,b],[b,b],[b,a],[a,a]];
  const poly=[[ring(0,8),ring(3,6)],[ring(10,11)]];
  assert(covers(poly,1,1));
  assert(covers(poly,3,3));
  assert(!covers(poly,4,4));
  assert(covers(poly,10.5,10.5));
  assert(!covers(poly,9,9));
  assert(candidate([0,0,11,11],9,9));
});

test('overlaps, reinstatements and repeats count each day once',()=>{
  const a=fixture([3,7],[1,5,10],13);
  const b=fixture([4],[9],12);
  const result=union([a,a,b]);
  assert.equal(result.order,7);
  assert.equal(result.alert,5);
  assert.equal(result.periods.length,3);
  assert.equal(result.periods[1].until-result.periods[1].from,7);
  const days=calendarDays('2024-05',[a,b],result.periods);
  assert.equal(days[9].type,'alert');
  assert.equal(days[12].type,undefined);
  assert.match(days[12].events[0],/all clear/);
  assert.equal(days[6].events[0],'Example · order start 2');
  assert.deepEqual(calendarMonths([a,b],result.periods),['2024-05']);
});

test('all clear, tied starts, incomplete and anomalous dates',()=>{
  const simultaneous=fixture([1],[1],3);
  assert(simultaneous.notes.length);
  assert.equal(union([simultaneous]).order,2);
  assert.equal(fixture([],[2],2).periods.length,0);
  assert.equal(fixture([9],[10],8).periods.length,0);
  assert.equal(fixture([],[],7,{tactical:date(3)}).periods.length,0);
  assert.equal(fixture([],[],7,{order:[null,date(3)]}).periods.length,0);
  assert.equal(union([fixture([1,3],[],9)]).order,6);
  const long={order:['2022-11-01'],alert:[],clear:'2024-05-01'};
  assert.equal(analyze(long).periods.length,0);
  assert.equal(analyze(long,true).periods.length,1);
  assert.equal(calendarDays('2024-02',[],[]).length,29);
});

test('arbitrary custom points, ambiguous names and CSV safeguards',()=>{
  assert.equal(pointOf('58.3, -122').lat,58.3);
  assert.equal(pointOf('50 -101'),null);
  assert.equal(pointOf('abc'),null);
  const p={name:'Café',id:'UNLISTED',matches:[1],lat:50,lon:-125};
  assert.equal(findPlaces([p],'cafe')[0],p);
  const data=exportCsv(p,[fixture([1],[2],3,{event:'=X',agency:'A, "B"'})],'2026-01-15');
  assert.match(data,/"'=X"/);
  assert.match(data,/"A, ""B"""/);
  assert.equal(data.split('\r\n').length,5);
});
