import test from "node:test";
import assert from "node:assert/strict";
import { placeMatches, recordMatches } from "../web/model.mjs";

test("search handles accents, punctuation, regions and arbitrary new communities", () => {
  assert.ok(placeMatches("Sept-Îles QC Quebec", "quebec sept iles"));
  assert.ok(placeMatches("Val-d'Or Quebec", "Val d'or"));
  assert.ok(placeMatches("A New Community, Alberta", "community alberta"));
  assert.ok(!placeMatches("Jasper AB Alberta", "Ottawa"));
});
test("filters intersect a year and an explicit reported cause", () => {
  const row = { year: "2023", cause: "Unknown or unreported" };
  assert.ok(recordMatches(row, "", ""));
  assert.ok(recordMatches(row, "2023", row.cause));
  assert.ok(!recordMatches(row, "2022", row.cause));
  assert.ok(!recordMatches(row, "", "Human"));
});

import { nearby, annual, matchingReferences } from "../web/model.mjs";
test("distance includes the boundary, annual bins retain blank years",()=>{
  const rows=[{year:2021,m:0},{year:2023,m:5000},{year:2023,m:5000.01}];
  assert.deepEqual(nearby(rows,5,'2023'),[rows[1]]);
  assert.deepEqual(annual(nearby(rows,5),2020,2023),[0,1,0,1]);
});
test("shared records require matching agency, reference, area and year, with no ambiguity",()=>{
  const a={year:2023,agency:'NS',ref:'a',ha:50,m:100}, b={...a,m:200};
  assert.deepEqual(matchingReferences([a],[b]),[[a,b]]);
  for (const change of [{ref:''},{year:2021},{agency:'PC'},{ha:52}])
    assert.deepEqual(matchingReferences([a],[{...b,...change}]),[]);
  assert.deepEqual(matchingReferences([a,a],[b]),[]);
  assert.deepEqual(matchingReferences([a],[b,b]),[]);
});
