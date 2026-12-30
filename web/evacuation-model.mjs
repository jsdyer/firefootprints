// WGS84 x/y pairs. Rings can be in either winding order.
export function candidate([west,south,east,north],x,y) {
  return x>=west&&x<=east&&y>=south&&y<=north;
}

function ringTest(points,x,y) {
  let inside=false;
  for(let i=1;i<points.length;i++){
    const [a,b]=points[i-1], [c,d]=points[i];
    if(Math.abs((x-a)*(d-b)-(y-b)*(c-a))<1e-16 &&
        x>=Math.min(a,c)&&x<=Math.max(a,c)&&y>=Math.min(b,d)&&y<=Math.max(b,d)) return 2;
    if ((b>y)!==(d>y) && x<(c-a)*(y-b)/(d-b)+a) inside=!inside;
  }
  return Number(inside);
}

export function covers(multi,x,y) {
  return multi.some(([shell,...holes])=>{
    const within=ringTest(shell,x,y);
    // A point on a mapped boundary is covered, including a hole's perimeter.
    return within===2 || (within===1&&!holes.some(h=>ringTest(h,x,y)===1));
  });
}

const dayMS=86400000;
const stamp = date=>Date.parse(date+'T00:00:00Z')/dayMS;
export const iso = day=>new Date(day*dayMS).toISOString().slice(0,10);

export function pointOf(text){
  const m=/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/.exec(text);
  if(!m)return null;
  const lat=Number(m[1]),lon=Number(m[2]);
  return lat>=48&&lat<=60.01&&lon>=-139.1&&lon<=-114?{lat,lon,name:'Custom point'}:null;
}

export const fold=s=>s.normalize('NFD').replace(/\p{Mark}/gu,'').toLowerCase().trim();
export function findPlaces(all,query){
  const q=fold(query);
  return all.filter(p=>fold(p.name).includes(q)||fold(p.id)===q)
    .sort((a,b)=>Number(fold(b.name)===q)-Number(fold(a.name)===q)
      ||Number(fold(b.name).startsWith(q))-Number(fold(a.name).startsWith(q))
      ||Number(!!b.matches.length)-Number(!!a.matches.length));
}

export function analyze(row,long=false){
  const changes=[],notes=[],periods=[];
  let invalid=false, tied=false, longSpan=false;
  for (const type of ['order','alert']){
    row[type].forEach((date,i)=>{
      if (!date)return;
      if(i>0&&(!row[type][i-1]||date<row[type][i-1]))invalid=true;
      changes.push({type,date,n:i+1});
    });
  }
  changes.sort((a,b)=>a.date.localeCompare(b.date));
  const byDate=new Map();
  for(const {type,date} of changes){
    if(byDate.has(date)&&byDate.get(date)!==type)tied=true;
    if(byDate.get(date)!=='order')byDate.set(date,type);
  }
  if(tied)notes.push('Order and alert share a start date. No times were recorded. Giving the order priority until the next change is an assumption.');
  if(row.tactical)notes.push('Tactical evacuation dates are shown separately and add no days.');
  if(!changes.length)notes.push('No ordinary alert or order start is recorded. No duration calculated.');
  else if(invalid||changes.at(-1).date>row.clear){
    if(row.ids?.includes(599)&&row.clear==='2017-09-04'&&row.alert.includes('2017-09-05'))
      notes.push('The alert follows the all clear. GeoBC identified a likely input error in record 599 but could not tell which date to correct. This entry is excluded from totals.');
    else notes.push('A date is out of sequence or a start is missing. This record is excluded from totals.');
  }else{
    // Keep half-open intervals for the union. Only the final status includes the all-clear day.
    const end=stamp(row.clear)+1, span=end-stamp(changes[0].date);
    const dates=[...byDate.keys()];
    longSpan=span>366;
    if(longSpan)notes.push(span+' calendar days from first start through all clear. Long spans can reflect ongoing threats or delays in recording the all clear. '+
      (long?'Included by request.':'Excluded unless you include long spans.'));
    for(let i=0;i<dates.length;i++){
      const from=stamp(dates[i]),next=dates[i+1],type=byDate.get(dates[i]);
      if(next&&type===byDate.get(next)){
        notes.push('Two consecutive '+type+' starts leave an uncertain gap. Only the later interval contributes days.');
        continue;
      }
      if(!longSpan||long)periods.push({from,until:next?stamp(next):end,type});
    }
  }
  return {...row,changes,tied,longSpan,notes:[...new Set(notes)],periods};
}

export function union(items){
  const segments=items.flatMap(r=>r.periods);
  const cuts=[...new Set(segments.flatMap(({from,until})=>[from,until]))].sort((a,b)=>a-b);
  const periods=[],totals={order:0,alert:0};
  for(let i=1;i<cuts.length;i++){
    const from=cuts[i-1],until=cuts[i];
    const covering=segments.filter(s=>s.from<=from&&s.until>=until);
    if(!covering.length)continue;
    const type=covering.some(s=>s.type==='order')?'order':'alert';
    totals[type]+=until-from;
    if(periods.at(-1)?.type===type&&periods.at(-1).until===from)
      periods.at(-1).until=until;
    else periods.push({type,from,until});
  }
  return {periods,...totals};
}

export function exportCsv(point,rows,captured){
  const safe=s=>{
    let t=String(s??'');
    if(typeof s==='string'&&/^\s*[+@=-]/.test(t))t="'"+t;
    return '"'+t.replaceAll('"','""')+'"';
  };
  const data=[['Capture (UTC)','Place','Latitude','Longitude','Record IDs','Fire','Event number','Zone',
    'Issuer','Date','Action','Sequence','Interpretation']];
  for(const row of rows){
    const events=[...row.changes,{date:row.clear,type:'all clear'}];
    if(row.tactical)events.push({type:'tactical evacuation',date:row.tactical});
    for(const e of events.sort((a,b)=>a.date.localeCompare(b.date)))
      data.push([captured,point.name,point.lat,point.lon,row.ids.join(' '),row.event,row.number,row.zone,
        row.agency,e.date,e.type,e.n,row.notes.join(' ')]);
  }
  return data.map(r=>r.map(safe).join(',')).join('\r\n')+'\r\n';
}

export function calendarMonths(rows,periods){
  const dates=new Set(rows.flatMap(r=>[r.clear,...r.changes.map(c=>c.date),r.tactical]).filter(Boolean));
  for(const {from,until} of periods){
    for(let day=from;day<until;day++)dates.add(iso(day));
  }
  return [...new Set([...dates].map(d=>d.slice(0,7)))].sort();
}

export function calendarDays(month,rows,periods){
  const [year,n]=month.split('-').map(Number);
  const nDays=new Date(Date.UTC(year,n,0)).getUTCDate();
  return Array.from({length:nDays},(_,i)=>{
    const date=month+'-'+String(i+1).padStart(2,'0');
    const day=stamp(date);
    const type=periods.find(s=>day>=s.from&&day<s.until)?.type;
    const events=rows.flatMap(r=>{
      const labels=r.changes.filter(c=>c.date===date).map(c=>c.type+' start '+c.n);
      if(r.tactical===date)labels.push('tactical evacuation');
      if(r.clear===date)labels.push('all clear');
      return labels.map(x=>r.event+' · '+x);
    });
    return {date,type,events};
  });
}
