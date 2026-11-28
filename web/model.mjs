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
