"""Optional end-to-end checks for the standalone browser report."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from gitapagos import evolve
from gitapagos.cli import STARTER
from gitapagos.report import save
from gitapagos.starter.experiment import experiment


@unittest.skipUnless(os.getenv("GITAPAGOS_BROWSER_TESTS"), "opt in to Playwright")
class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls.driver = sync_playwright().start()
        cls.addClassCleanup(cls.driver.stop)
        cls.browser = cls.driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH")
        )
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(3000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on(
            "request",
            lambda r: self.errors.append(r.url) if r.url.startswith("http") else None,
        )
        self.out = Path(tmp.name) / "output"

    def show(self, budget=8):
        save(evolve(experiment, STARTER, budget=budget), self.out, demo=True)
        self.page.goto((self.out / "report.html").as_uri())

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_inspection_and_exact_downloads(self):
        self.show()
        page = self.page
        for button, filename in [("#save", "candidate.patch"), ("#json", "run.json")]:
            with page.expect_download() as pending:
                page.click(button)
            downloaded = pending.value.path().read_bytes()
            original = (self.out / filename).read_bytes()
            if filename.endswith(".json"):
                self.assertEqual(json.loads(downloaded), json.loads(original))
            else:
                self.assertEqual(downloaded, original)
        page.get_by_text("Flag everything", exact=True).first.click()
        self.assertTrue(page.is_hidden("#save"))
        self.assertIn("3 regressions", page.inner_text("#tag").lower())
        page.click('[data-view="training"]')
        self.assertEqual(page.locator("#content .outcome.bad").count(), 3)
        page.locator("#content summary").first.click()
        self.assertIn("Expected", page.inner_text("#content"))
        page.click('[data-view="test"]')
        self.assertIn("Held back", page.inner_text("#content"))
        page.click("#return")
        page.click('[data-view="test"]')
        self.assertIn("6/6", page.inner_text("#content"))
        self.assertEqual(page.locator("#content details").count(), 6)

    def test_mobile_and_replay(self):
        page = self.page
        self.show()
        for width in (320, 390, 620, 768, 970, 1280):
            page.set_viewport_size({"width": width, "height": 810})
            self.assertLessEqual(page.evaluate("document.body.scrollWidth"), width)
        page.set_viewport_size({"width": 390, "height": 810})
        page.click("#prev")
        self.assertEqual(page.inner_text("#candidate"), "Require evidence")
        page.select_option("#chooser", "1")
        page.click("#next")
        self.assertEqual(page.inner_text("#candidate"), "Check the denominator")
        page.click("#replay")
        self.assertEqual(page.inner_text("#candidate"), "Original harness")
        page.click("#replay")
        self.assertEqual(page.inner_text("#replay"), "Replay")

    def test_no_patch_on_failure(self):
        self.show(budget=1)
        self.assertTrue(self.page.is_hidden("#save"))
        self.assertIn("Keep original", self.page.inner_text("#decision"))
