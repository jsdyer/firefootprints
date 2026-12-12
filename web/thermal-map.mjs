import {projection,distance} from './thermal-model.mjs';
export function draw(canvas,countries,towns,points,place,km){
  const context=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
  const proj=projection(place,km,w,h);
  const {x,y,center}=proj;
  context.fillStyle='#102d3e';
  context.fillRect(0,0,w,h);
  context.save();
  context.translate(w/2-center.lon*x,h/2+center.lat*y);
  context.scale(x,y);
  context.fillStyle='#315b55';
  context.strokeStyle='#59837b';
  context.lineWidth=Math.min(.23,1.2/Math.max(x,y));
  for(const amount of place?[-360,0,360]:[0]){
    context.save();
    context.translate(amount,0);
    for(const [,bounds,path] of countries){
      const [lo,bt,hi,tp]=bounds;
      if(tp<center.lat-h/(2*y)||bt>center.lat+h/(2*y)||
        lo+amount>center.lon+w/(2*x)||hi+amount<center.lon-w/(2*x))continue;
      context.fill(path,'evenodd');context.stroke(path);
    }
    context.restore();
  }
  context.restore();
  if(!place){
    context.strokeStyle='#aecac829';context.lineWidth=1;
    context.beginPath();
    for(let i=1;i<12;i++){context.moveTo(w*i/12,0);context.lineTo(w*i/12,h);}
    for(let j=1;j<6;j++){context.moveTo(0,h*j/6);context.lineTo(w,h*j/6);}
    context.stroke();
  }
  const radius=place?Math.max(3,Math.min(8,7-Math.log10(points.length+1))):2.05;
  for(const night of [false,true]){
    context.fillStyle=night?'#7ce3ffcf':'#ff9949cf';
    for(const p of points){
      if(p.night!==night)continue;
      const [px,py]=proj.plot(p);
      context.fillRect(px-radius,py-radius,2*radius,2*radius);
    }
  }
  if(place){
    context.beginPath();
    context.arc(w/2,h/2,12,0,2*Math.PI);
    context.lineWidth=4;context.strokeStyle='white';context.stroke();
    const labels=[];
    context.font='600 27px system-ui';
    context.lineWidth=7;context.lineJoin='round';context.strokeStyle='#102d3e';
    context.fillStyle='#fffef5';
    for(const town of towns){
      if(Math.abs(town.lat-center.lat)>km/95)continue;
      const [px,py]=proj.plot(town);
      const label=town.name.split(',')[0],width=context.measureText(label).width;
      if(px<16||py<40||px+width+15>w||py>h-22||
        (Math.abs(py-h/2)<50&&px+width>w/2-34&&px<w/2+34)||
        labels.some(([l,t,r])=>Math.abs(py-t)<63&&px<r+40&&px+width>l-40))continue;
      labels.push([px,py,px+width]);
      context.strokeText(label,px+11,py);context.fillText(label,px+11,py);
      context.fillRect(px-3,py-4,7,7);
      if(labels.length>=9)break;
    }
  }
  return proj;
}
export function nearestTown(towns,place){
  let d=Infinity,near;
  for(const t of towns){
    if(Math.abs(t.lat-place.lat)>d/110)continue;
    const dd=distance(t,place);
    if(dd<d){d=dd;near=t;}
  }
  return {d,near};
}
