#!/usr/bin/env python3
"""Optional Playwright acceptance test; always uses an isolated temporary database."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
USERNAME = "demo-admin"
PASSWORD = "synthetic-password-123"


def serve(database, port):
    from datetime import date, datetime, timedelta
    from zoneinfo import ZoneInfo

    import uvicorn
    from app.api import kindle_landscape
    from app.core.config import Settings
    from app.db.database import Database
    from app.main import create_app
    from app.models.assistant import Briefing
    from app.models.dashboard import Deadline, Task
    from app.schemas.dashboard import Preferences
    from app.services.dashboard import save_preferences
    from app.services.prayer_times import PrayerDay, PrayerPreferences, save_prayer_preferences
    from app.services.weather import Weather
    from app.setup_admin import create_admin

    if database.exists():
        raise RuntimeError("Smoke database must not already exist")
    settings = Settings(_env_file=None, database_path=database, admin_cookie_secure=False,
                        app_timezone="America/Toronto", trmnl_access_token="synthetic-preview-device",
                        log_destination="stdout")
    db = Database(database)
    db.migrate()
    create_admin(db, USERNAME, PASSWORD)
    with db.sessions() as session:
        prefs = Preferences(kindle_data_enabled=True)
        for widget in prefs.widgets:
            if widget.key == "briefing":
                widget.visible = True
        save_preferences(session, prefs)
        save_prayer_preferences(session, PrayerPreferences(enabled=True, school=0))
        for index, title in enumerate(("Draft research abstract", "Review project notes",
                                       "Prepare meeting agenda", "Read journal article",
                                       "Send weekly update", "Organize desk", "Plan next week")):
            session.add(Task(title=title, position=index, priority="high" if index == 0 else "normal",
                             completed=index == 1, kindle_visible=True, description=""))
        today = datetime.now(ZoneInfo("America/Toronto")).date()
        for index, title in enumerate(("Submit research proposal", "Team meeting", "Review presentation")):
            session.add(Deadline(title=title, due_date=today + timedelta(days=index * 3),
                                 priority="normal", completed=False, kindle_visible=True,
                                 description="", archived=False))
        session.add(Briefing(id=1, title="Today's priorities", lines=[
            "Review tomorrow’s agenda.", "Finish the project abstract.", "Prepare for the upcoming meeting."]))
        session.commit()
    db.close()
    app = create_app(settings)
    app.state.weather.get = lambda _: Weather("fresh", -2, "Partly cloudy", 1, -5)
    kindle_landscape.prayer_day = lambda *args, **kwargs: PrayerDay(
        ("5:45 AM", "11:44 AM", "1:53 PM", "4:12 PM", "5:41 PM"), "Dhuhr", sunrise="7:14 AM")
    app.state.prayers.refresh = lambda *args, **kwargs: None
    uvicorn.run(app, host="127.0.0.1", port=port)


def check_preview_layout(page, width, height, *, overview=False):
    """The screenshot must keep its native proportions and never overflow."""
    page.set_viewport_size({"width": width, "height": height})
    layout = page.evaluate("""() => {
        const bounds = selector => {
            const {width, height, top, bottom} = document.querySelector(selector).getBoundingClientRect();
            return {width, height, top, bottom};
        };
        return {scrollWidth: document.documentElement.scrollWidth,
                main: bounds('.workspace-main'),
                bezel: bounds('.kindle-bezel'),
                tabs: bounds('.preview-tabs'),
                screen: bounds('.kindle-screen')};
    }""")
    assert layout["scrollWidth"] <= width, (width, height, layout)
    assert layout["main"]["width"] <= 1121, layout
    assert layout["bezel"]["width"] <= 561, layout
    assert abs(layout["tabs"]["width"] - layout["bezel"]["width"]) < 1, layout
    screen = layout["screen"]
    assert abs(screen["width"] / screen["height"] - 1024 / 758) < .015, layout
    if overview and height >= 720 and (width >= 901 or height >= 844):
        assert layout["bezel"]["bottom"] <= height, layout
    print(f"{width}×{height}: preview {layout['bezel']['width']:.0f}px wide, "
          f"bottom {layout['bezel']['bottom']:.0f}px, no horizontal overflow")


def exercise(base, chromium, screenshots):
    from playwright.sync_api import sync_playwright, expect

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        page.get_by_label("Username").fill(USERNAME)
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page.get_by_role("heading", name="Dashboard overview")).to_be_visible()
        preview = page.get_by_role("region", name="Interactive Kindle preview")
        expect(preview.get_by_role("button", name="Complete Draft research abstract")).to_be_enabled()
        for width, height in ((2560, 1440), (1920, 1080), (1440, 900), (1366, 768),
                              (1280, 720), (1024, 768), (768, 1024), (390, 844), (320, 640)):
            check_preview_layout(page, width, height, overview=True)
        page.set_viewport_size({"width": 1366, "height": 768})
        if screenshots:
            page.screenshot(path=screenshots / "laptop.png", full_page=True)
        page.set_viewport_size({"width": 1440, "height": 900})
        if screenshots:
            page.screenshot(path=screenshots / "desktop.png", full_page=True)
        page.set_viewport_size({"width": 1366, "height": 768})
        for verb, inverse, expected in (("Complete", "Reopen", True), ("Reopen", "Complete", False)):
            preview.get_by_role("button", name=verb + " Draft research abstract").click()
            expect(preview.get_by_role("button", name=inverse + " Draft research abstract")).to_be_enabled()
            assert page.request.get(base + "/api/v1/tasks/1").json()["data"]["completed"] is expected
        preview.get_by_role("button", name="Next page", exact=True).click()
        expect(preview.locator("img")).to_have_attribute("alt", "Kindle Todo screen, page 2")
        preview.get_by_role("button", name="Previous page", exact=True).click()
        expect(preview.locator("img")).to_have_attribute("alt", "Kindle Todo screen, page 1")
        for tab in ("Calendar", "Pomodoro", "Muse", "Todo"):
            preview.get_by_role("button", name="Open " + tab, exact=True).click()
            expect(preview.locator("img")).to_have_attribute("alt", "Kindle " + tab + " screen, page 1")
            expect(preview.get_by_role("button", name="Open " + tab, exact=True)).to_be_enabled()
        expect(preview.get_by_role("button", name="Power is controlled on the physical Kindle")).to_be_disabled()
        page.get_by_role("link", name="New task", exact=True).click()
        expect(page.get_by_role("heading", name="Add task")).to_be_visible()
        page.get_by_label("Title", exact=True).fill("Browser smoke test")
        page.get_by_role("button", name="Save task").click()
        expect(page.get_by_text("Entry added.")).to_be_visible()
        expect(page.get_by_role("heading", name="Browser smoke test")).to_be_visible()
        page.get_by_role("link", name="Deadlines", exact=True).click()
        expect(page.get_by_role("region", name="Monthly deadlines calendar")).to_be_visible()
        page.get_by_role("button", name="Submit research proposal", exact=True).click()
        expect(page.get_by_role("heading", name="Edit deadline")).to_be_visible()
        page.get_by_role("button", name="Cancel").click()
        page.get_by_role("link", name="Kindle Display", exact=True).click()
        expect(page.get_by_role("heading", name="Kindle Display", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Open Todo")).to_be_enabled()
        for width, height in ((2560, 1440), (1366, 768), (390, 844), (320, 640)):
            check_preview_layout(page, width, height)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.get_by_role("link", name="Widgets", exact=True).click()
        expect(page.get_by_role("button", name="Open Todo")).to_be_enabled()
        for visible in (False, True):
            page.get_by_label("Briefing", exact=True).set_checked(visible)
            page.get_by_role("button", name="Save widgets").click()
            expect(page.get_by_text("Preferences saved.")).to_be_visible()
        page.get_by_role("link", name="Muse Briefing", exact=True).click()
        expect(page.get_by_role("heading", name="Today's priorities", exact=True)).to_be_visible()
        expect(preview.locator("img")).to_have_attribute("alt", "Kindle Muse screen, page 1")
        for width, height in ((2560, 1440), (320, 640)):
            page.set_viewport_size({"width": width, "height": height})
            for route, title in (("tasks", "Tasks"), ("deadlines", "Deadlines"),
                                 ("briefing", "Muse Briefing"), ("display", "Kindle Display"),
                                 ("widgets", "Widgets"), ("prayer-times", "Prayer Times"),
                                 ("settings", "Settings"), ("audit", "API Audit")):
                page.goto(base + "/#/" + route)
                expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
                page.wait_for_load_state("networkidle")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (route, width)
                assert page.locator(".workspace-main").bounding_box()["width"] <= 1121, (route, width)
                if route in ("briefing", "display", "widgets"):
                    expect(preview.locator("img")).to_be_visible()
                    check_preview_layout(page, width, height)
        page.goto(base + "/#/overview")
        expect(preview.locator("img")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        expect(preview.locator(".preview-mobile-actions")).to_be_visible()
        expect(preview.locator(".preview-mobile-actions").get_by_role("button", name="Complete Draft research abstract")).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal overflow"
        if screenshots:
            page.screenshot(path=screenshots / "mobile.png", full_page=True)
        page.get_by_role("button", name="Toggle navigation").click()
        expect(page.get_by_role("link", name="Tasks", exact=True)).to_be_visible()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Administrator sign-in")).to_be_visible()
        assert not errors, errors
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-python", default=str(ROOT / ".venv/bin/python"))
    parser.add_argument("--chromium")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if not (ROOT / "frontend/dist/index.html").is_file():
        parser.error("Build frontend first (npm run build).")
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="kindle-admin-smoke-") as tmp:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, PYTHONPATH=str(ROOT / "backend"))
        db = Path(tmp) / "synthetic.sqlite3"
        log_path = Path(tmp) / "server.log"
        with log_path.open("w+") as log:
            process = subprocess.Popen([args.backend_python, str(Path(__file__).resolve()), "--serve",
                                        str(db), str(port)], cwd=ROOT, env=env, stdout=log, stderr=log)
            try:
                until = monotonic() + 20
                while monotonic() < until:
                    if process.poll() is not None:
                        raise RuntimeError("Test server exited")
                    try:
                        with urlopen(base + "/api/v1/health", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        sleep(.2)
                else:
                    raise RuntimeError("Timed out starting test server")
                exercise(base, args.chromium, args.screenshots)
            except Exception:
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    print("Desktop/mobile administration smoke test passed.")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--serve":
        serve(Path(sys.argv[2]), int(sys.argv[3]))
    else:
        main()
