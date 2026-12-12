// Coordinates are decimal degrees. A single binary observation is 15 bytes.
const RAD=Math.PI/180, R=6371.0088;
export const wrap = lon => ((lon+540)%360+360)%360-180;
export const quality=['Low','Nominal','High'];
export const clock=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
export const coords=p=>p.lat.toFixed(5)+', '+p.lon.toFixed(5);
export const fold=text=>text.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
export function point(lat,lon){
  if(lat==null||lon==null||!String(lat).trim()||!String(lon).trim())return null;
  lat=Number(lat);lon=Number(lon);
  return Math.abs(lat)<=90&&Math.abs(lon)<=180?{lat,lon}:null;
}
export function distance(a,b) {
  const dy=(a.lat-b.lat)*RAD/2,dx=(a.lon-b.lon)*RAD/2;
  const hav=Math.sin(dy)**2+Math.cos(a.lat*RAD)*Math.cos(b.lat*RAD)*Math.sin(dx)**2;
  return 2*R*Math.asin(Math.sqrt(Math.min(1,hav)));
}
export function decode(buffer,n){
  if(buffer.byteLength!==n*15)throw new Error('File size changed');
  const data=new DataView(buffer),points=[];
  for(let i=0;i<buffer.byteLength;i+=15){
    const lat=data.getInt32(i,true)/1e5,lon=data.getInt32(i+4,true)/1e5;
    const time=data.getUint16(i+8,true),flag=data.getUint8(i+10),power=data.getUint32(i+11,true)/100;
    if(Math.abs(lat)>90||Math.abs(lon)>180||time>=1440||flag>6||flag%4===3)throw new Error('Invalid observation');
    points.push({lat,lon,time,power,confidence:flag%4,night:flag>=4});
  }
  return points;
}
export function select(points,place,km,light,confidence){
  const result=[];
  for(const p of points){
    if(confidence>p.confidence||(light==='night'&&!p.night)||(light==='day'&&p.night))continue;
    if(place){
      if(Math.abs(place.lat-p.lat)>km/110)continue;
      const d=distance(place,p);
      if(d<=km)result.push({...p,distance:d});
    }else result.push(p);
  }
  return result;
}
export function projection(place,km,w,h){
  const c=place||{lat:0,lon:0};
  const span=km/R/RAD;
  const polar=Math.abs(c.lat)+span>=90;
  const cos=Math.max(.01,Math.cos(c.lat*RAD));
  const horizontal=polar?180:Math.asin(Math.min(1,Math.sin(span*RAD)/cos))/RAD;
  const x=place?Math.min(w/(horizontal*2.32),h*cos/(span*2.32)):w/360;
  const y=place?h/(span*2.32):h/180;
  return {x,y,center:c,
    plot:p=>[w/2+x*wrap(p.lon-c.lon),h/2-y*(p.lat-c.lat)],
    invert:(X,Y)=>point(c.lat+(h/2-Y)/y,wrap(c.lon+(X-w/2)/x))};
}
export function townsMatching(towns,input){
  const query=fold(input.trim()),words=query.split(/[ ,]+/).filter(Boolean);
  if(!words.length)return [];
  return towns.filter(t=>words.every(w=>t.key.includes(w))).sort((a,b)=>rank(b)-rank(a));
  function rank(t){return (t.key.startsWith(query+',')?4:t.key.startsWith(words[0])?2:0)+(t.slug?1:0);}
}
export function csvRow(day,p){
  return [day,clock(p.time),p.lat,p.lon,p.night?'N':'D',quality[p.confidence],p.power.toFixed(2),
    p.distance==null?'':p.distance.toFixed(3),'VIIRS_NOAA20_NRT'].join(',');
}
