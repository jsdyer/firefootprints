import {pointOf,findPlaces,covers,candidate,analyze,union,iso,exportCsv,fold,calendarMonths,calendarDays} from './evacuation-model.mjs';

const $=id=>document.getElementById('ev-'+id);
const make=(tag,text,cls)=>{
  const node=document.createElement(tag);
  if(text!=null)node.textContent=text;
  if(cls)node.className=cls;
  return node;
};
const btn=(label,fn)=>{
  const el=make('button',label);
  el.type='button';
  el.onclick=fn;
  return el;
};
const count=n=>n.toLocaleString('en-CA');
const short=d=>new Date(d+'T00:00:00Z').toLocaleDateString('en-GB',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
const signature=p=>[p.lat,p.lon].map(n=>n.toFixed(6)).join(', ');
const root=new URL('./data/evacuations/',import.meta.url);
const cache=new Map();
// Public examples in the original edition. Never put user-entered coordinates in a URL.
const samples=new Map([
  ['290',{lat:50.552,lon:-119.733}],
  ['599',{lat:49.6995,lon:-119.7933}],
  ['564',{lat:52.988,lon:-125.707}]
]);
let status,edition,doc,point,matched=[],active=[],view=0,request=0;

async function load(file) {
  const response=await fetch(new URL(file,root),{credentials:'omit',referrerPolicy:'no-referrer'});
  if(!response.ok)throw Error('Missing saved file');
  if(!file.endsWith('.bin'))return response.json();
  return new Response(response.body.pipeThrough(new DecompressionStream('gzip'))).json();
}

async function shapeFor(snapshot,key){
  const file=snapshot.parts[key.slice(0,2)].file;
  if(!cache.has(file))cache.set(file,load(file).catch(e=>{cache.delete(file);throw e;}));
  const batch=await cache.get(file);
  if(!batch[key])throw Error('Missing shape');
  return batch[key];
}

function draw(poly,row,p){
  const [w,s,e,n]=row.box;
  const width=440,height=270,mid=(n+s)/2,cos=Math.cos(mid*Math.PI/180);
  const scale=Math.min((width-44)/((e-w)*cos),(height-46)/(n-s));
  const x=lon=>width/2+(lon-(w+e)/2)*scale*cos;
  const y=lat=>height/2+(mid-lat)*scale;
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const mark=(tag,attrs,text)=>{
    const t=document.createElementNS(svg.namespaceURI,tag);
    for(const [k,v] of Object.entries(attrs))t.setAttribute(k,v);
    if(text)t.textContent=text;
    svg.append(t);
  };
  svg.setAttribute('viewBox','0 0 440 270');
  svg.setAttribute('role','img');
  svg.setAttribute('aria-label',p.name+' reference point within the recorded area for '+row.event);
  mark('rect',{width,height,fill:'#e4efe8'});
  for(let i=0;i<width;i+=30)mark('path',{d:'M'+i+' 0V270',stroke:'#cbded2'});
  for(let j=0;j<height;j+=30)mark('path',{d:'M0 '+j+'H440',stroke:'#cbded2'});
  for(const polygon of poly){
    const d=polygon.map(ring=>'M'+ring.map(([lon,lat])=>
      x(lon).toFixed(2)+' '+y(lat).toFixed(2)).join('L')+'Z').join('');
    mark('path',{d,'fill-rule':'evenodd',fill:'#63a88e',stroke:'#143f36','stroke-width':1.4});
  }
  const cx=x(p.lon),cy=y(p.lat);
  mark('circle',{cx,cy,r:10,fill:'white',stroke:'#183f35','stroke-width':1.5});
  mark('circle',{cx,cy,r:6,fill:'#b13115'});
  mark('text',{x:14,y:21,fill:'#163b31','font-size':15,'font-weight':'bold'},'N ↑');
  const metres=100*111200/scale, power=10**Math.floor(Math.log10(metres));
  const size=[5,2,1].find(k=>k*power<=metres)*power;
  mark('path',{d:'M16 247v6h'+(size*scale/111200)+'v-6',fill:'none',stroke:'#183f35','stroke-width':2});
  mark('text',{x:16,y:241,fill:'#14372f','font-size':14,'font-weight':'bold'},size>=1000?size/1000+' km':size+' m');
  $('map').replaceChildren(svg);
}

async function mapOf(row,multiple){
  const token=++view;
  $('map').textContent='Drawing the archived boundary…';
  $('caption').textContent=row.event+' · '+row.agency+'. The dot marks the selected point. North is up. Scale is approximate.'+
    (multiple?' Choose an entry below to change the outline.':'');
  try{
    const poly=await shapeFor(doc,row.shape);
    if(token===view)draw(poly,row,point);
  }catch{
    if(token===view)$('map').textContent='The saved outline could not be loaded. Try again with a recent browser.';
  }
}

function cards(rows){
  $('cards').replaceChildren();
  for(const row of rows){
    const item=make('article');
    const value=String(row.ids[0]);
    if(matched.length>1){
      const selected=$('focus').value===value;
      item.append(btn(selected?'Show all entries':'Inspect this entry',()=>{
        $('focus').value=selected?'':value;
        render();
        $('focus').focus();
      }));
    }
    item.append(make('h3',row.event),make('p',[row.agency,row.zone].filter(Boolean).join(' · ')));
    const steps=make('ol',null,'steps');
    const events=[...row.changes,{date:row.clear,type:'All clear'}];
    if(row.tactical)events.push({date:row.tactical,type:'Tactical'});
    for(const ev of events.sort((a,b)=>a.date.localeCompare(b.date))){
      const li=make('li',null,ev.type==='All clear'?'clear':ev.type);
      const label=ev.type[0].toUpperCase()+ev.type.slice(1)+(ev.n>1?' · start '+ev.n:'');
      li.append(make('b',label),make('span',short(ev.date)));
      steps.append(li);
    }
    item.append(steps);
    for(const text of row.notes)item.append(make('p',text,'caution'));
    item.append(make('small',[row.number&&'Event '+row.number,'B.C. record IDs '+row.ids.join(', ')].filter(Boolean).join(' · ')));
    $('cards').append(item);
  }
}

function calendar(rows,periods){
  const months=calendarMonths(rows,periods);
  $('calendar').hidden=!months.length;
  if(!months.length)return;
  const selector=$('month');
  selector.replaceChildren(...months.map(month=>{
    const name=new Date(month+'-01T00:00:00Z').toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'});
    return new Option(name,month);
  }));
  // Start in the latest month with a status transition, if there is one.
  const latest=rows.flatMap(r=>r.changes.map(c=>c.date)).sort().at(-1);
  if(latest)selector.value=latest.slice(0,7);
  function drawMonth(){
    const month=selector.value;
    const days=calendarDays(month,rows,periods);
    const start=(new Date(days[0].date+'T00:00:00Z').getUTCDay()+6)%7;
    $('previous').disabled=selector.selectedIndex===0;
    $('next').disabled=selector.selectedIndex===months.length-1;
    const grid=$('dates');
    grid.replaceChildren(...['M','T','W','T','F','S','S'].map(d=>make('small',d)));
    function choose(i){
      const {date,type,events}=days[i];
      grid.querySelectorAll('button').forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
      $('day').textContent=[short(date),type==='alert'?'Alert only':type==='order'?'Order':'No day counted',...events].join(' · ');
    }
    days.forEach(({date,type,events},i)=>{
      const b=btn(i+1,()=>choose(i));
      b.className=type||'empty';
      b.setAttribute('aria-label',[short(date),type||'No day counted',...events].join(', '));
      if(events.length)b.classList.add('change');
      if(!i)b.style.gridColumnStart=String(1+start);
      grid.append(b);
    });
    const first=days.findIndex(d=>d.events.length);
    choose(first<0?0:first);
  }
  selector.onchange=drawMonth;
  $('previous').onclick=()=>{selector.selectedIndex--;drawMonth();};
  $('next').onclick=()=>{selector.selectedIndex++;drawMonth();};
  drawMonth();
}

function render(){
  $('result').hidden=false;
  $('message').textContent='';
  const focus=$('focus').value;
  const rows=matched.filter(r=>!focus||String(r.ids[0])===focus);
  active=rows.map(r=>analyze(r,$('long').checked)).sort((a,b)=>b.clear.localeCompare(a.clear));
  $('long-label').hidden=!active.some(r=>r.longSpan);
  const {periods,order,alert}=union(active);
  const n=active.length;
  const days=order+alert;
  $('name').textContent=point.sample&&focus?active[0].event:point.name;
  $('point').textContent=(point.id?point.kind+' · '+point.id+' · ':point.sample&&focus?'Example point · ':'')+signature(point);
  $('label').textContent=n?(count(n)+(n===1?' mapped entry':' mapped entries')+
    ' · '+(days?count(days)+(days===1?' counted day':' counted days'):'no duration estimated')+' · all clear through '+short(active[0].clear)):'No historical fire area matched this point';
  $('orders').textContent=days?count(order):'—';
  $('alerts').textContent=days?count(alert):'—';
  $('focus').disabled=matched.length<2;
  $('focus').parentElement.hidden=matched.length<2;
  $('csv').disabled=!n;
  $('records').hidden=!n;
  $('warning').hidden=!active.some(r=>r.notes.length);
  const warnings=[];
  if(active.some(r=>r.tied))warnings.push('Order and alert start on the same date. Their sequence is unknown. Estimates give the order priority.');
  if(active.some(r=>r.longSpan))warnings.push('Spans over 366 days are '+($('long').checked?'included.':'excluded.'));
  if(active.some(r=>!r.periods.length&&!r.longSpan))warnings.push('Entries with missing or inconsistent dates are excluded.');
  $('warning').textContent=[...warnings,'See the date notes below.'].join(' ');
  $('strip').hidden=!days;
  $('strip').replaceChildren();
  $('runs').replaceChildren();
  for (const period of periods){
    const len=period.until-period.from,action=period.type==='order'?'Order':'Alert';
    const unit=len===1?' day':' days';
    const range=short(iso(period.from))+(len>1?' – '+short(iso(period.until-1)):'');
    const block=make('div',null,period.type);
    block.style.flex=String(len)+' 1 0%';
    block.title=action+' · '+range;
    $('strip').append(block);
    const entry=make('p');
    const name=make('span');
    name.append(make('i',null,'ev-swatch '+period.type),action);
    entry.append(name,make('span',range),make('b',count(len)+unit));
    $('runs').append(entry);
  }
  $('explain').textContent=days?'Each calendar day counts once, including the all-clear date. Width represents counted days with gaps removed.':
    n?'No duration estimated for this selection. See the source dates below.':
    'Try a nearby point or a named example. A point can miss affected streets in the same community.';
  $('figure').hidden=!n;
  if(n)mapOf(active[0],n>1);
  else view++;
  calendar(active,periods);
  cards(active);
  for(const b of $('examples').querySelectorAll('button'))
    b.setAttribute('aria-pressed',String(b.dataset.id===point.id));
  $('link').hidden=!point.id&&!point.sample;
  if(point.id||point.sample){
    const params=new URLSearchParams(point.id?{place:point.id}:{example:point.sample});
    params.set('edition',edition.sha256.slice(0,24));
    if(focus||point.sample)params.set('record',focus);
    if($('long').checked)params.set('long','1');
    $('link').href='#'+params;
    history.replaceState(null,'','#'+params);
  }else{
    $('link').removeAttribute('href');
    if(location.hash)history.replaceState(null,'',location.pathname+location.search);
  }
}

async function show(p,focus='',long=false){
  const token=++request;
  $('list').hidden=true;
  $('result').hidden=true;
  $('message').textContent='Checking the saved shapes…';
  $('query').value=p.id?p.name:signature(p);
  let records;
  if(p.id){
    records=p.matches.map(i=>doc.records[i]);
  }else{
    const snapshot=doc;
    const candidates=snapshot.records.filter(r=>candidate(r.box,p.lon,p.lat));
    try{
      const hits=await Promise.all(candidates.map(async r=>covers(await shapeFor(snapshot,r.shape),p.lon,p.lat)));
      records=candidates.filter((r,i)=>hits[i]);
    }catch{
      if(token===request)$('message').textContent='The full boundary check could not finish. Retry with a recent browser or search by name.';
      return;
    }
  }
  if(token!==request)return;
  point=p;
  matched=records;
  $('focus').replaceChildren(new Option('All matching entries',''));
  for(const r of matched){
    $('focus').add(new Option(r.clear.slice(0,4)+' · '+r.event+' · #'+r.ids[0],r.ids[0]));
  }
  if(focus&&matched.some(r=>String(r.ids[0])===focus))$('focus').value=focus;
  $('long').checked=long;
  render();
}

function suggest(){
  const value=$('query').value.trim();
  $('list').replaceChildren();
  if(!value||pointOf(value)){
    $('list').hidden=true;
    return [];
  }
  const matches=findPlaces(doc.places,value);
  const shown=matches.slice(0,9);
  for(const place of shown){
    const text=[place.name,place.kind,place.area,place.id,place.matches.length?'Mapped':'No match'].filter(Boolean).join(' · ');
    const item=btn(text,()=>show(place));
    item.onpointerdown=e=>e.preventDefault();
    $('list').append(item);
  }
  if(!shown.length)$('list').append(make('p','No name found. Try another spelling or B.C. coordinates in latitude, longitude order.'));
  else if(matches.length>shown.length)$('list').append(make('small','Narrow the name for more results.'));
  $('list').hidden=false;
  return matches;
}

async function switchEdition(selection){
  const token=++request;
  $('result').hidden=true;
  $('list').hidden=true;
  $('examples').replaceChildren();
  $('query').disabled=true;
  $('message').textContent='Reading saved edition…';
  const item=status.editions[Number($('capture').value)];
  try{
    const data=await load(item.file);
    if(token!==request)return;
    doc=data;
    edition=item;
    $('query').disabled=false;
    $('tally').textContent='B.C. coverage begins in summer 2017. Saved '+short(item.captured.slice(0,10))+
      ' · '+count(item.count)+' provincial fire records · latest recorded all clear '+short(item.latest_clear)+
      '. '+count(doc.places.filter(p=>p.matches.length).length)+' of '+count(doc.places.length)+
      ' populated place points match at least one archived fire area. Source checked '+short(status.checked_at.slice(0,10))+'.';
    $('examples').append(make('strong','Try'));
    for(const key of doc.examples){
      const p=doc.places.find(p=>p.id===key);
      if(!p)continue;
      const b=btn(p.name,()=>show(p));
      b.dataset.id=key;
      $('examples').append(b);
    }
    const sample=selection?.get('example');
    if(samples.has(sample)){
      await show({...samples.get(sample),sample,name:'Example point'},selection.get('record')??sample,selection.get('long')==='1');
      return;
    }
    const id=selection?.get('place')||point?.id;
    const target=doc.places.find(p=>p.id===id)||(!point?.id&&point);
    if(id&&!target){
      $('message').textContent='This reference point is missing from that edition. Select another place.';
      return;
    }
    await show(target||doc.places.find(p=>p.id===doc.examples[0]),selection?.get('record'),selection?.get('long')==='1');
  }catch{
    if(token===request)$('message').textContent='This edition could not load. Reload or choose another edition.';
  }
}

$('query').disabled=true;
$('query').oninput=suggest;
$('query').onkeydown=e=>{if(e.key==='Escape')$('list').hidden=true;};
$('search').onsubmit=e=>{
  e.preventDefault();
  if(!doc||$('query').disabled)return;
  const text=$('query').value.trim();
  const custom=pointOf(text);
  if(custom)return show(custom);
  const found=suggest();
  if(found.length===1||(found.length&&fold(found[0].name)===fold(text)&&fold(found[1].name)!==fold(text)))show(found[0]);
};
$('search').addEventListener('focusout',e=>{
  if(!e.currentTarget.contains(e.relatedTarget))$('list').hidden=true;
});
for(const button of $('cases').querySelectorAll('button')){
  button.onclick=async()=>{
    if(!status)return;
    $('capture').value='0';
    await switchEdition(new URLSearchParams({example:button.dataset.case}));
    if(!$('result').hidden)$('name').focus();
  };
}
$('capture').onchange=()=>switchEdition();
$('focus').onchange=render;
$('long').onchange=render;
$('csv').onclick=()=>{
  const text=exportCsv(point,active,edition.captured);
  const url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));
  const a=make('a');
  a.href=url;
  a.download='bc-fire-dates-'+(point.id||'point')+'.csv';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
};
async function start(){
  try{
    status=await load('index.json');
    const params=new URLSearchParams(location.hash.slice(1));
    status.editions.forEach((r,i)=>{
      $('capture').prepend(new Option(short(r.captured.slice(0,10))+' · '+r.captured.slice(11,16)+' UTC',i));
    });
    const pos=status.editions.findIndex(r=>r.sha256.slice(0,24)===params.get('edition'));
    $('capture').disabled=status.editions.length<2;
    $('capture').value=String(pos>=0?pos:status.editions.length-1);
    if(params.has('edition')&&pos===-1){
      $('message').textContent='That saved edition is unavailable. ';
      $('message').append(btn('Use the latest edition',()=>switchEdition()));
      return;
    }
    await switchEdition(params);
  }catch{
    $('message').textContent='The evacuation archive could not load. Please reload or open the source records below.';
  }
}
start();
