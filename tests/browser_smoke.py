"""Exercise real community search, the record filters and a phone-sized subpath."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    screenshots = ROOT / "browser-checks"
    screenshots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / "dist", Path(tmp)/"firefootprints")
        server = ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=tmp))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
                page = browser.new_page(viewport={"width":390,"height":844})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{server.server_port}/firefootprints/")
                page.locator("#maps svg").first.wait_for()
                assert page.locator("#maps svg").count()==2
                page.locator("#shared button").first.click()
                assert page.locator(".perimeter:not(.dim)").count()==2
                page.locator('[data-y="2023"]').click()
                page.select_option("#radius","5")
                page.wait_for_function("document.querySelector('#notice').textContent.includes('5 km')")
                page.reload()
                page.locator("#maps svg").first.wait_for()
                assert page.locator("#when").input_value()=="2023"
                assert page.locator("#radius").input_value()=="5"
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.select_option("#first","jasper-ab")
                page.wait_for_function("document.querySelector('#context a')?.href.includes('2021A00054815033')")
                page.get_by_label("Community or province").fill("jasper")
                assert page.locator("[data-place]:visible").count()==1
                page.screenshot(path=str(screenshots/"mobile.png"))
                page.locator("[data-place]:visible a").click()
                assert "jasper-ab" in page.url
                fire = page.get_by_label("Fire name or reference")
                name = page.locator("tr[data-year] td:first-child").first.inner_text().splitlines()[1]
                fire.fill("no-such-reference")
                assert page.locator("tr[data-year]:visible").count()==0
                assert page.locator("[data-shape]:visible").count()==0
                fire.fill(name)
                assert page.locator("tr[data-year]:visible").count()>0
                page.locator("#reset").click()
                assert not fire.input_value()
                year = page.locator("#year option").nth(1).get_attribute("value") or page.locator("#year option").nth(1).inner_text()
                page.get_by_label("Year",exact=True).select_option(label=year)
                rows = page.locator("tr[data-year]:visible")
                assert rows.count() > 0
                assert all(item==year for item in rows.evaluate_all("(rows) => rows.map(r => r.dataset.year)"))
                page.get_by_role("button", name="Clear filters").click()
                assert page.locator("tr[data-year]:visible").count()==page.locator("tr[data-year]").count()
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
                page.set_viewport_size({"width":1200,"height":900})
                page.screenshot(path=str(screenshots/"desktop.png"))
                context = browser.new_context(java_script_enabled=False)
                static = context.new_page()
                static.goto(page.url)
                assert static.locator("tr[data-year]").count()>0
                assert static.get_by_role("link",name="All communities").is_visible()
                page.goto(f"http://127.0.0.1:{server.server_port}/firefootprints/hotspots/")
                page.locator("#explorer").wait_for()
                assert "worldwide" in page.inner_text("#today")
                page.screenshot(path=str(screenshots/"satellite-desktop.png"))
                page.set_viewport_size({"width":320,"height":844})
                page.fill("#town","Langley")
                page.locator("#suggestions button").first.click()
                assert "Langley" in page.inner_text("#focus")
                assert "within 250 km" in page.inner_text("#today")
                page.select_option("#range","25")
                page.click("#nearest")
                page.click("#records summary")
                page.locator("#rows tr").first.wait_for()
                page.select_option("#order","distance")
                assert page.locator("#rows tr").first.inner_text().endswith("0.0 km")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                with page.expect_download() as event:
                    page.click("#download")
                assert "VIIRS_NOAA20_NRT" in event.value.path().read_text()
                page.click("#records summary")
                page.click("#world")
                page.select_option("#light","night")
                page.select_option("#confidence","1")
                page.fill("#town","49.1, -122.6")
                page.press("#town","Enter")
                page.click("#backDay")
                day = page.inner_text("#day")
                page.click("#share")
                page.locator("#explorer").wait_for()
                assert day==page.inner_text("#day")
                assert page.input_value("#light")=="night" and page.input_value("#confidence")=="1"
                assert "49.10000, -122.60000" in page.inner_text("#mapHelp")
                assert "within 25 km" in page.inner_text("#today")
                page.screenshot(path=str(screenshots/"satellite-mobile.png"))
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()


if __name__=="__main__":
    main()
