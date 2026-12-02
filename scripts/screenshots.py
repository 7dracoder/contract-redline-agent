"""Starts the local UI in-process (mock provider, 127.0.0.1) and captures screenshots with headless Chrome via Playwright."""
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from app.local import H

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 8765), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 900})
        pg.goto("http://127.0.0.1:8765/")
        pg.screenshot(path=str(OUT / "01-empty.png"))
        pg.fill("#text", (SAMPLES / "saas_vendor_risky.txt").read_text())
        pg.click("#go")
        pg.wait_for_selector("#out:not(.hidden)")
        pg.screenshot(path=str(OUT / "02-results.png"))
        pg.locator(".card.high").first.scroll_into_view_if_needed()
        pg.screenshot(path=str(OUT / "03-risk-cards.png"), full_page=True)
        b.close()
    srv.shutdown()


if __name__ == "__main__":
    main()
