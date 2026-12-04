export function searchable(value) {
  return String(value).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}
export function placeMatches(place, query) {
  const name = searchable(place);
  return searchable(query).split(/\s+/).every(word => name.includes(word));
}
export function recordMatches(record, year, cause) {
  return (!year || record.year === year) && (!cause || record.cause === cause);
}

export function nearby(rows, km, year = '') {
  return rows.filter(r => r.m <= km * 1000 && (!year || r.year === Number(year)));
}

export function annual(rows, start, end) {
  const counts = Array(end - start + 1).fill(0);
  for (const r of rows) if (r.year >= start && r.year <= end) counts[r.year-start]++;
  return counts;
}

export function matchingReferences(a,b) {
  function unique(rows) {
    const map = new Map();
    for (const r of rows) {
      if (!r.ref) continue;
      const id = JSON.stringify([r.year,r.agency,r.ref,r.ha]);
      map.set(id, map.has(id) ? null : r);
    }
    return map;
  }
  const right = unique(b);
  return [...unique(a)].filter(([id,r]) => r && right.get(id))
    .map(([id,r]) => [r,right.get(id)]).sort(([x],[y]) => (y.ha ?? 0)-(x.ha ?? 0));
}
