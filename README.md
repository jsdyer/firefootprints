# Fire Footprints

Explore [historical fire perimeters near Canadian communities](https://coolcode.ca/firefootprints/). Pick a community or province, then filter mapped records by year, reported cause, fire name or reference. The [place directory](https://coolcode.ca/firefootprints/places/) and its reports work without JavaScript. Search and filtering run on device. The tool uses CoolCode’s shared aggregate visit counter.

<!-- coolcode:guide -->
Compare Halifax and Upper Tantallon to see how the same mapped fire can appear near two communities. Choose a year, change the distance or highlight a shared perimeter on both maps. Open either community to search by fire name or agency reference. The map and table narrow together. Census Lens links lead to the relevant municipalities. Coverage varies by agency and year and includes prescribed burns.
<!-- /coolcode:guide -->

## Sources and geography

Canadian Forest Service. 2025. Canadian National Fire Database – Agency Fire Data. Natural Resources Canada, Canadian Forest Service, Northern Forestry Centre, Edmonton, Alberta. [Catalogue](https://cwfis.cfs.nrcan.gc.ca/en/catalogue/results/668421c2-4477-410b-9dd0-aea980c5b4f0) · [data dictionary and licences](https://cwfis.cfs.nrcan.gc.ca/downloads/nfdb/fire_poly/current_version/NFDB_poly_shapefile_metadata.pdf) · [coverage notes](https://cwfis.cfs.nrcan.gc.ca/downloads/nfdb/fire_poly/current_version/NFDB_poly_update_log.txt). Records include prescribed burns. Unknown cause can include both undetermined and missing causes. Each source polygon is counted once in the global count even if it matches several communities. Separate agency records may describe the same incident. Areas use the national archive’s calculated GIS hectares.

Coordinates in `config/places.json` are labelled reference points from the [Canadian Geographical Names Database](https://toponymes.rncan.gc.ca/search-place-names/search). Distances are approximate minimum distances to original polygon surfaces in a WGS84 azimuthal equidistant projection centred on each reference point. Native edges are densified at one kilometre before reprojection. Polygon holes and multipart geometry are preserved. A reference point in the mapped area has distance zero. The generalized display outlines are separate from these calculations. This historical archive has no live emergency information.

Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada). BC perimeters are published by the BC Ministry of Forests, Lands and Natural Resource Operations, BC Wildfire Service, under the [Open Government Licence – British Columbia](https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc). Ontario data produced by Natural Resources Canada under licence with the Ontario Ministry of Natural Resources © Queen’s Printer for Ontario, 2025. [Québec open data licence](https://www.donneesquebec.ca/fr/licence/#cc-by).

## Comparing two places

The archive supplies a separate distance for each place. Each map uses the same radius and scale. A click on a year changes both maps while the chart keeps the full period for comparison. No matching row means a gap in this selection. The outlines are simplified and clipped, and very small polygons may be invisible. Two records count as a shared reference only when year, agency, nonempty federal reference and full calculated area agree and that combination is unique on both sides. This conservative match may miss related records.

The browser retrieves a small local file per place and includes the selected public place slugs, year and distance in share links. Each mapped point has a reviewed Census Lens link to a 2021 census subdivision, labelled with the actual census geography. Where both points share one geography, the comparison uses Canada as a reference. These populations cannot measure evacuation, exposure or losses. Jasper also links to park attendance by fiscal year, a separate measure.

## Expand or customize

Edit `config/comparisons.json` to add a guide as a route slug and two configured community slugs. The first pair opens on the homepage. For a new community, optionally add its reviewed 2021 census subdivision DGUID and published label from Census Lens to the census map. The tool accepts places without a census match. The offline build regenerates the comparison guides, small map files and sitemap.


1. Add a name, region abbreviation, federal place ID, latitude, longitude and concise place type from an official CGNDB record to `config/places.json`. The manifest holds the chosen reference points. `config/search.json` sets the start year and search radius. Uniqueness is checked during collection.
2. Run `sudo apt-get install python3-gdal` on Debian/Ubuntu and `/usr/bin/python3 scripts/refresh.py`. The national ZIP is large. Allow about 4 GB of temporary space. An already downloaded official ZIP can be supplied using `--archive path/to/NFDB_poly.zip`.
3. The collector checks the published archive monthly at 13:27 UTC on the 12th, and supports manual dispatch. It checks unchanged HTTP ETags where available. The public `data/status.json` distinguishes the archive check date, source layer names, and latest national fire year. Git history preserves earlier snapshots. The committed data pair updates only after validation in the refresh job.
4. Run `node --test tests/*.test.mjs`, `/usr/bin/python3 -m unittest discover -s tests -v`, and `python3 scripts/build.py`. To run the browser check, install `tests/browser-requirements.txt`, install Playwright Chromium and run `python3 tests/browser_smoke.py`. Preview the built site with `python3 -m http.server --directory dist`.
5. Commit the config and derived files together. Push to `main` to deploy through Pages. The tool sitemap contains the directory and community pages with recorded perimeters. Zero-result communities remain available in the directory, with an explanation of source coverage.
