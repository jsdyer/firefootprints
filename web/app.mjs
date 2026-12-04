import { placeMatches, recordMatches } from "./model.mjs";

const query = document.querySelector("#q");
if (query) {
  const places = [...document.querySelectorAll("[data-place]")];
  const count = document.querySelector("#search-count");
  function update() {
    let matches = 0;
    for (const item of places) {
      item.hidden = !placeMatches(item.dataset.place, query.value);
      if (!item.hidden) matches += 1;
    }
    count.textContent = matches ? `${matches} ${matches === 1 ? "community" : "communities"}` : "No indexed community matches. Try a province or clear the search.";
  }
  query.closest(".search").hidden = false;
  query.addEventListener("input", update);
  update();
}

const filters = document.querySelector("#filters");
if (filters) {
  const year = document.querySelector("#year");
  const cause = document.querySelector("#cause");
  const records = [...document.querySelectorAll("[data-record]")];
  const shapes = new Map([...document.querySelectorAll("[data-shape]")].map(shape => [shape.dataset.shape, shape]));
  function update() {
    let matches = 0;
    for (const row of records) {
      const visible = recordMatches(row.dataset, year.value, cause.value);
      row.hidden = !visible;
      const shape = shapes.get(row.dataset.record);
      if (shape) shape.style.display = visible ? "" : "none";
      if (visible) matches += 1;
    }
    document.querySelector("#count").textContent = matches ? `${matches} mapped ${matches === 1 ? "record" : "records"}, nearest first.` : "No records match these filters.";
  }
  filters.hidden = false;
  filters.addEventListener("change", update);
  document.querySelector("#reset").addEventListener("click", () => {
    year.value = "";
    cause.value = "";
    update();
  });
  update();
}

if (document.querySelector('#compare')) import('./compare.mjs');
