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
