import {fold,point,distance,decode,select,quality,clock,coords,csvRow,townsMatching} from './thermal-model.mjs';
import {draw,nearestTown} from './thermal-map.mjs';
const $=id=>document.getElementById(id);
const el=(name,text)=>{const e=document.createElement(name);e.textContent=text;return e;};
const button=(name,fn)=>{const b=el('button',name);b.type='button';b.onclick=fn;return b;};
const number=n=>n.toLocaleString('en-CA');
const dayLabel=d=>new Date(d+'T12:00Z').toLocaleDateString('en-CA',{month:'short',day:'numeric',timeZone:'UTC'});
async function get(path){
  const r=await fetch('../data/'+path);
  if(!r.ok)throw new Error('Could not fetch public file');
  return path.endsWith('.bin')?r.arrayBuffer():r.json();
}
async function load(){
  const status=await get('firms/status.json');
  const days=status.days;
  if(!days.length)throw new Error('No saved days');
  $('waiting').textContent='Opening '+number(status.count)+' saved pixels and the place index…';
  const [towns,canada,paths,frames]=await Promise.all([
    get('towns.json'),get('communities.json'),get('borders.json'),
    Promise.all(days.map(async day=>decode(await get('firms/'+day.date+'.bin'),day.count)))
  ]);
  const places=[...canada,...towns].map(([name,lat,lon,ascii,slug])=>({
    name,lat,lon,key:fold(name+' '+ascii),slug
  }));
  const countries=paths.map(([name,bounds,path])=>[name,bounds,new Path2D(path)]);
  const canvas=$('heatmap'),search=$('town'),suggestions=$('suggestions');
  const params=new URLSearchParams(location.search);
  for(const [k,p] of [['light','pass'],['confidence','level'],['range','km']]){
    const v=params.get(p) ?? (k==='range'?'250':'');
    if([...$(k).options].some(o=>o.value===v))$(k).value=v;
  }
  let dateIndex=days.findIndex(d=>d.date===params.get('date'));
  const expired=dateIndex===-1 && params.has('date');
  if(dateIndex<0)dateIndex=days.length-1;
  let center=point(params.get('lat'),params.get('lon')), projection, filtered, sorted, page=0, timer=0;
  const km=()=>Number($('range').value);
  const rows=()=>filtered[dateIndex];
  const current=()=>days[dateIndex].date;
  function stop(){clearInterval(timer);timer=0;$('play').textContent='Play week';}
  function day(i){
    dateIndex=(i+days.length)%days.length;
    render();
  }
  function focus(place){
    stop(); center=place;
    suggestions.hidden=true;
    search.value=place?.name||'';
    apply();
  }
  function apply(){
    const level=Number($('confidence').value),light=$('light').value;
    filtered=frames.map(points=>select(points,center,km(),light,level));
    if(!center&&$('order').value==='distance')$('order').value='power';
    $('distOption').disabled=!center;
    const top=Math.max(1,...filtered.map(a=>a.length));
    const bars=days.map(({date},i)=>{
      const n=filtered[i].length;
      const b=button('',()=>{stop();day(i);});
      const bar=el('i','');
      bar.style.width=100*n/top+'%';
      const track=el('span','');track.append(bar);
      b.append(el('span',dayLabel(date)),track,el('b',number(n)));
      return b;
    });
    $('days').replaceChildren(...bars);
    render();
  }
  function render(){
    const reports=rows(),place=center&&nearestTown(places,center);
    const where=!center?'Worldwide':place.d<.2?place.near.name:
      place.d<350?number(Math.round(place.d))+' km from '+place.near.name:coords(center);
    $('focus').textContent=where;
    $('day').textContent=dayLabel(current())+' UTC';
    $('days').querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===dateIndex)));
    $('today').textContent=number(reports.length)+' on '+dayLabel(current())+(center?' within '+km()+' km':' worldwide');
    $('world').disabled=!center;
    $('peak').disabled=!reports.length;
    $('download').disabled=!reports.length;
    $('nearest').hidden=!center;
    $('mapHelp').textContent=center?'White ring marks '+coords(center)+'. Showing pixels within '+km()+' km. Click to move the centre.':
      'Click any point to explore a '+km()+' km radius. Use Find to search by town or latitude, longitude.';
    projection=draw(canvas,countries,places,reports,center,km());
    const daylight=reports.reduce((n,p)=>n+Number(!p.night),0);
    const peak=reports.reduce((a,p)=>Math.max(a,p.power),0);
    const fact=!reports.length?'No detections for this selection. Try a different day, a wider radius or another confidence level.':
      number(daylight)+' day and '+number(reports.length-daylight)+' night detections. The strongest pixel measured '+number(peak)+' MW of fire radiative power.';
    $('interpretation').textContent=fact+' One heat source may appear in many pixels.';
    $('past').replaceChildren();
    if(center){
      const nearby=nearestTown(places.slice(0,canada.length),center);
      if(nearby.d<=km()){
        const a=el('a','Compare historical fire perimeters near '+nearby.near.name);
        a.href='../places/'+nearby.near.slug+'/';
        $('past').append(a);
      }
    }
    $('past').hidden=!$('past').children.length;
    const q=new URLSearchParams({date:current(),km:km(),pass:$('light').value,level:$('confidence').value});
    if(center){q.set('lat',center.lat.toFixed(6));q.set('lon',center.lon.toFixed(6));}
    $('share').href='?'+q;
    $('nasa').href='https://firms.modaps.eosdis.nasa.gov/map/#d:'+current()+';@'+
      (center?center.lon.toFixed(5)+','+center.lat.toFixed(5)+','+(km()<=50?9:km()<=250?7:5):'0,5,2')+'z';
    $('records').hidden=!reports.length;
    page=0;sorted=null;
    if($('records').open)list();
  }
  function list(){
    if(!rows().length)return;
    if(!sorted){
      const order=$('order').value;
      sorted=[...rows()].sort(order==='latest'?(a,b)=>b.time-a.time:order==='distance'?(a,b)=>a.distance-b.distance:(a,b)=>b.power-a.power);
    }
    const start=page*25,end=Math.min(sorted.length,start+25);
    $('edition').textContent='NOAA-20 · '+current()+' UTC · '+$('focus').textContent;
    $('pages').textContent=number(start+1)+'–'+number(end)+' of '+number(sorted.length);
    $('previous').disabled=!start;
    $('more').disabled=end===sorted.length;
    $('rows').replaceChildren(...sorted.slice(start,end).map(p=>{
      const tr=el('tr',''),td=el('td','');
      td.append(button(coords(p),()=>{focus(p);canvas.scrollIntoView({block:'center'});}));
      tr.append(td,...[clock(p.time),p.night?'Night':'Day',quality[p.confidence],p.power.toFixed(2),
        p.distance==null?'—':p.distance.toFixed(1)+' km'].map(s=>el('td',s)));
      return tr;
    }));
  }
  $('records').ontoggle=()=>{if($('records').open){stop();list();}};
  $('order').onchange=()=>{page=0;sorted=null;list();};
  $('more').onclick=()=>{page++;list();};
  $('previous').onclick=()=>{page--;list();};
  $('download').onclick=()=>{
    stop();
    const text=['date_utc,time_utc,latitude,longitude,pass,confidence,frp_mw,distance_km,source',
      ...rows().map(p=>csvRow(current(),p))].join('\n');
    const href=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));
    const a=el('a','');a.href=href;a.download='firms-noaa20-'+current()+'.csv';a.click();
    setTimeout(()=>URL.revokeObjectURL(href),5000);
  };
  $('play').onclick=()=>{
    if(timer)return stop();
    $('records').open=false;
    day(dateIndex===days.length-1?0:dateIndex+1);
    timer=setInterval(()=>{if(dateIndex===days.length-1)return stop();day(dateIndex+1);},1400);
    $('play').textContent='Pause';
  };
  $('backDay').onclick=()=>{stop();day(dateIndex-1);};
  $('nextDay').onclick=()=>{stop();day(dateIndex+1);};
  for(const id of ['range','confidence','light'])$(id).onchange=()=>{stop();apply();};
  $('world').onclick=()=>focus(null);
  $('surprise').onclick=()=>{
    const valid=select(frames[dateIndex],null,0,$('light').value,Number($('confidence').value));
    if(valid.length)focus(valid[Math.floor(Math.random()*valid.length)]);
    else $('interpretation').textContent='No matching pixels worldwide on this date. Change the filters and try again.';
  };
  $('peak').onclick=()=>focus(rows().reduce((a,p)=>p.power>a.power?p:a));
  $('nearest').onclick=()=>{
    const valid=select(frames[dateIndex],null,0,$('light').value,Number($('confidence').value));
    if(!valid.length){$('interpretation').textContent='No matching pixels worldwide on this date. Change the filters and try again.';return;}
    let closest=null, shortest=Infinity;
    for(const p of valid){const d=distance(center,p);if(d<shortest){closest=p;shortest=d;}}
    const from=$('focus').textContent;
    focus(closest);
    $('interpretation').prepend('Closest matching detection to '+from+' was '+shortest.toFixed(1)+' km away. ');
  };
  canvas.onclick=e=>{
    const b=canvas.getBoundingClientRect();
    const location=projection.invert((e.clientX-b.left)*canvas.width/b.width,(e.clientY-b.top)*canvas.height/b.height);
    if(location)focus(location);
  };
  let matches=[],typed;
  function suggest(){
    stop();
    const input=search.value.trim();
    const pair=input.split(/\s*,\s*|\s+/);
    typed=pair.length===2?point(...pair):null;
    matches=typed?[typed]:townsMatching(places,input);
    suggestions.replaceChildren();suggestions.hidden=!input;
    if(!input)return;
    if(!matches.length)suggestions.textContent='No matching town in the saved index. Try a nearby city or enter latitude, longitude.';
    let first=0;
    function show(){
      for(const town of matches.slice(first,first+8)){
        suggestions.append(button(town.name||coords(town),()=>focus(town)));
      }
      first+=8;
      if(first<matches.length){
        const more=button('Show more ('+(matches.length-first)+' left)',()=>{more.remove();show();});
        suggestions.append(more);
      }
    }
    show();
  }
  search.oninput=suggest;
  search.onkeydown=e=>{if(e.key==='Escape')suggestions.hidden=true;};
  $('find').onsubmit=e=>{
    e.preventDefault();suggest();
    if(matches.length)focus(matches[0]);
    else if(!search.value.trim())focus(null);
  };
  document.addEventListener('click',e=>{if(!e.composedPath().includes($('find')))suggestions.hidden=true;});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  const messages=[];
  if(expired)messages.push('Requested date is outside the current edition. Showing '+current()+'.');
  if(Date.now()-Date.parse(status.checked)>48*3600000)messages.push('This edition is older than two days. See the saved dates below.');
  $('waiting').textContent=messages.join(' ');$('waiting').hidden=!messages.length;
  $('explorer').hidden=false;apply();
}
load().catch(()=>{
  $('explorer').hidden=true;$('waiting').hidden=false;
  $('waiting').textContent='The saved map could not open. Reload the page, or see the worldwide totals below.';
});
