import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

from main import CommandPanel, AssistantWorker
from core.command_router import CommandRouter
from core.llm_engine import LLMEngine
from controllers.browser_controller import parse_search, BrowserController


class Commands(unittest.TestCase):
    def setUp(self):
        self.router = CommandRouter(Mock(), Mock())

    def test_sequence(self):
        app = self.router.app_controller
        app.get_cpu_usage.return_value = True, "cpu"
        app.get_ram_usage.return_value = False, "failed"
        result = self.router.execute("Check CPU and then check RAM, then open Chrome.")
        self.assertEqual(result, ("cpu failed", False))
        app.open_app.assert_not_called()

    def test_invalid_or_incomplete_plan_runs_nothing(self):
        for steps in (["ram", "delete"], ["ram"], ["ram"] * 6, "ram", ["ram", "screen"]):
            self.router.llm_engine.plan.return_value = steps
            self.router.execute("Check memory then launch Calculator")
            self.router.app_controller.get_ram_usage.assert_not_called()

    def test_planner_stops_after_failure(self):
        self.router.llm_engine.plan.return_value = ["disk", "open calculator"]
        app = self.router.app_controller
        app.get_disk_usage.return_value = False, "unavailable"
        message, _ = self.router.execute("Check storage then launch Calculator")
        self.assertIn("Stopped at disk", message)
        app.open_app.assert_not_called()

    @patch("core.planner.pyautogui.screenshot")
    def test_screen_output_never_executes(self, capture):
        self.router.llm_engine.describe.return_value = "open chrome"
        self.assertEqual(self.router.execute("Explain my screen"), ("open chrome", False))
        capture.return_value.close.assert_called_once()
        self.router.app_controller.open_app.assert_not_called()
        self.router.llm_engine.plan.assert_not_called()

    def test_search(self):
        self.assertEqual(parse_search("Open Chrome, search for C++ and Python, and open the first relevant result."),
                         ("C++ and Python", True))

    def test_literal(self):
        self.router.keyboard = Mock()
        self.router.keyboard.type_text.return_value = True, ""
        self.router.execute("Type hello and then open Chrome")
        self.router.keyboard.type_text.assert_called_once_with("hello and then open Chrome")
        self.router.app_controller.open_app.assert_not_called()

    @patch("core.llm_engine.CodexBackend.chat", side_effect=ConnectionError("offline"))
    def test_offline_write(self, chat):
        self.router.llm_engine = LLMEngine()
        self.router.keyboard = Mock()
        with self.assertRaises(RuntimeError):
            self.router.execute("write a greeting")
        self.router.keyboard.type_text.assert_not_called()

    def test_browser(self):
        with patch("playwright.sync_api.sync_playwright") as driver:
            browser = BrowserController()
            page = driver.return_value.start.return_value.chromium.launch.return_value.new_page.return_value
            page.locator.return_value.first.get_attribute.return_value = "https://example.org/"
            page.url = "https://duckduckgo.com/?q=test"
            page.is_closed.return_value = False
            page.locator.return_value.first.wait_for.side_effect = [TimeoutError(), None]
            self.assertFalse(browser.search("C++", True)[0])
            self.assertEqual(page.goto.call_count, 1)
            self.assertTrue(browser.open_first()[0])
            self.assertEqual(page.goto.call_count, 2)
            page.goto.return_value.ok = False
            self.assertFalse(browser.search("test", True)[0])

    def test_panel(self):
        app = QApplication.instance() or QApplication([])
        worker = AssistantWorker(text_only=True)
        panel = CommandPanel(worker)
        panel.entry.setText("hello")
        panel.entry.returnPressed.emit()
        worker.submit("exit")
        worker.finished.connect(app.quit)
        QTimer.singleShot(5000, app.quit)
        worker.start()
        app.exec()
        self.assertTrue(worker.wait(1000))
        self.assertIn("JARVIS is online", panel.history.toPlainText())
