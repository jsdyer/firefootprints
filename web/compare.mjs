import { nearby, annual, matchingReferences } from './model.mjs';

const $ = id => document.getElementById(id);
const {prefix,start,end} = $('compare').dataset;
const fields = ['first','second','radius','when'];
const cache = new Map();
let revision = 0;
const node = (tag, text='') => {
  const item=document.createElement(tag);
  item.textContent=text;
  return item;
};
function link(label,url) {
  const a=node('a',label);
  a.href=url;
  return a;
}
function svg(tag, attrs, label='') {
  const item=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for (const [k,v] of Object.entries(attrs)) item.setAttribute(k,v);
  if (label) {
    const title=svg('title',{});
    title.textContent=label;
    item.append(title);
  }
  return item;
}
async function load(slug) {
  if (!cache.has(slug)) {
    const response=await fetch(prefix+'data/'+slug+'.json');
    if (!response.ok) throw Error('No map file');
    cache.set(slug,await response.json());
  }
  return cache.get(slug);
}
function distance(r) {
  if (r.inside) return 'Includes the point';
  if (r.m<1) return 'Under 1 m';
  return r.m<1000 ? Math.round(r.m)+' m' : (r.m/1000).toFixed(1)+' km';
}
const profile = p => prefix+'places/'+p.slug+'/';
const record = (p,r) => profile(p)+'#record-'+r.index;
function mapCard(p,rows,km,period) {
  const box=node('article');
  const title=node('h3');
  title.append(link(p.name,profile(p)));
  const count=rows.length;
  box.append(title,node('p',count+' mapped '+(count===1?'record':'records')+' · '+period));
  const u=10*km, half=u*1.06;
  const map=svg('svg',{viewBox:[-half,-half,2*half,2*half].join(' '),role:'img',
    'aria-label':p.name+' historical perimeters, '+km+' km ring. '+count+' matching records. Open the community link for the full table.'});
  map.append(svg('path',{d:'M-'+u+',0H'+u+'M0,-'+u+'V'+u,class:'axis'}),svg('circle',{r:u,class:'axis'}));
  for (const r of rows) {
    if (!r.shape) continue;
    map.append(svg('path',{d:r.shape,'fill-rule':'evenodd',class:'perimeter','data-index':r.index},
      r.year+' · '+r.name+' · '+distance(r)+' · '+r.cause));
  }
  map.append(svg('circle',{r:u*.023,class:'origin','stroke-width':u*.009}));
  box.append(map);
  if (!count) box.append(node('p','No matching perimeter in this selection.'));
  else {
    const closest=rows[0], text=node('p','Closest · ');
    text.append(link(closest.year+' · '+closest.name,record(p,closest)),node('br'),distance(closest));
    box.append(text);
  }
  return box;
}
function timeline(pair,series,year) {
  const root=$('years'), max=Math.max(1,...series.flat());
  $('scale').textContent='Both bars count mapped records within '+$('radius').value+' km, on a scale from 0 to '+max+'. Select a year to see its maps. Select it again for all years.';
  const top=node('div');
  top.append(node('span','Year'),...pair.map(p=>node('strong',p.name)));
  root.replaceChildren(top);
  for (let i=0;i<series[0].length;i++) {
    const y=String(Number(start)+i);
    const button=node('button');
    button.type='button';
    button.dataset.y=y;
    button.setAttribute('aria-pressed',String(y===year));
    button.setAttribute('aria-label',y+' · '+pair.map((p,j)=>p.name+' '+series[j][i]).join(', '));
    button.append(node('span',y));
    for (const counts of series) {
      const cell=node('span'), bar=node('i');
      bar.style.width=(100*counts[i]/max)+'%';
      cell.append(bar,node('b',String(counts[i])));
      button.append(cell);
    }
    button.onclick=()=>{
      $('when').value=$('when').value===y?'':y;
      update(true,true);
    };
    root.append(button);
  }
}
function shared(pair,rows) {
  const root=$('shared');
  root.replaceChildren();
  if (pair[0].slug===pair[1].slug) return;
  const matches=matchingReferences(...rows);
  if (!matches.length) return;
  const [a,b]=pair;
  root.append(node('h3','The same record from two places'),
    node('p',matches.length+' shared '+(matches.length===1?'reference appears':'references appear')+' in these maps. Adding the counts would count these twice. Matches use a unique combination of agency, year, reference and whole area.'));
  const more=node('details');
  more.append(node('summary','See the remaining shared references'));
  matches.forEach(([x,y],i)=>{
    const line=node('p',x.year+' · '+x.ref+(x.ha===null?'':' · '+x.ha.toLocaleString('en-CA',{maximumSignificantDigits:4})+' ha')+' ');
    line.append(node('br'),link(a.name+' · '+distance(x),record(a,x)),' / ',link(b.name+' · '+distance(y),record(b,y)));
    const toggle=node('button','Highlight on both maps');
    toggle.setAttribute('aria-pressed','false');
    toggle.onclick=()=>{
      const active=toggle.getAttribute('aria-pressed')!=='true';
      for (const button of root.querySelectorAll('button')) {
        const selected=active && button===toggle;
        button.setAttribute('aria-pressed',String(selected));
        button.textContent=selected?'Show all outlines':'Highlight on both maps';
      }
      [...$('maps').children].forEach((card,j)=>{
        for (const shape of card.querySelectorAll('.perimeter')) {
          shape.classList.toggle('dim',active && Number(shape.dataset.index)!==[x,y][j].index);
        }
      });
      if (active) {
        $('highlight').textContent='Highlighted on both maps · '+line.firstChild.textContent;
        $('highlight').focus({preventScroll:true});
        $('highlight').scrollIntoView({block:'start'});
      } else $('highlight').textContent='';
    };
    line.append(node('br'),toggle);
    (i?more:root).append(line);
  });
  if (matches.length>1) root.append(more);
}
function census(pair) {
  const root=$('context');
  root.replaceChildren();
  const places=[...new Map(pair.filter(p=>p.census).map(p=>[p.census.id,p.census])).values()];
  if (!places.length) return;
  const url=new URL('https://coolcode.ca/census-lens/');
  url.searchParams.set('left',places[0].id);
  url.searchParams.set('right',places[1]?.id || '2021A000011124');
  const names=places.map(c=>c.name);
  if (names.length===1) names.push('Canada');
  root.append(link('Compare 2021 census profiles for '+names.join(' and '),url.href),
    '. These census areas have their own boundaries. Their populations cannot tell us how many people were affected by a fire.');
}
async function update(changed=false,focus=false) {
  const token=++revision;
  const [first,second,km,year]=fields.map(id=>$(id).value);
  const url=new URL(location.href);
  for (const id of fields) url.searchParams.set(id,$(id).value);
  if (changed) history.replaceState(null,'',url);
  url.hash='compare';
  $('permalink').href=url.href;
  $('notice').textContent='Loading maps…';
  try {
    const pair=await Promise.all([load(first),load(second)]);
    if (token!==revision) return;
    const all=pair.map(p=>nearby(p.records,km));
    const rows=all.map(r=>nearby(r,km,year));
    if (prefix==='../../') document.querySelector('h1').textContent='Wildfire history near '+pair.map(p=>p.name).join(' and ');
    $('highlight').textContent='';
    $('maps').replaceChildren(...pair.map((p,i)=>mapCard(p,rows[i],Number(km),year||start+'–'+end)));
    timeline(pair,all.map(r=>annual(r,Number(start),Number(end))),year);
    shared(pair,rows);
    census(pair);
    $('notice').textContent=(year||start+'–'+end)+' · '+pair.map((p,i)=>p.name+' '+rows[i].length).join(' · ')+' mapped records within '+km+' km.';
    $('comparison-output').hidden=false;
    if (focus) {
      $('when').focus({preventScroll:true});
      $('controls').scrollIntoView({block:'start'});
    }
  } catch {
    if (token!==revision) return;
    $('comparison-output').hidden=true;
    $('notice').textContent='The comparison could not load. Try again or open a community report below.';
  }
}
const params=new URLSearchParams(location.search);
for (const id of fields) {
  if (Array.from($(id).options).some(o=>o.value===params.get(id))) $(id).value=params.get(id);
  $(id).onchange=()=>update(true);
}
$('controls').hidden=false;
update();
