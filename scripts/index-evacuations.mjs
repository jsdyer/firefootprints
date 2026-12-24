import {readFileSync} from 'node:fs';
import {covers,candidate} from '../web/evacuation-model.mjs';
const {records,shapes,places}=JSON.parse(readFileSync(0,'utf8'));
const hits=places.map(({lon,lat})=>records.flatMap(({shape,box},i)=>
  candidate(box,lon,lat)&&covers(shapes[shape],lon,lat)?[i]:[]));
process.stdout.write(JSON.stringify(hits));
