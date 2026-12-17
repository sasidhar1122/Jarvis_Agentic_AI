import unittest
from unittest.mock import Mock, patch

from core.command_router import CommandRouter
from core.diagnostics import command_label
import test_visual_mouse


class Workflows(unittest.TestCase):
    def setUp(self):
        self.apps = Mock()
        self.router = CommandRouter(self.apps, Mock())
        self.run_command = self.router.execute

    def test_arithmetic(self):
        for expr, expected in (("7+7+8", "22"), ("seven plus seven plus eight", "22"),
                               ("what is twenty two divided by two?", "11"),
                               ("calculate (7 + 7) * 8", "112"), ("2.5 minus 0.1", "2.4"),
                               ("2 plus 3 times four", "14")):
            self.assertEqual(self.run_command(expr), (expected, False))
        for expr in ("1 / 0", "9**99", "3 +"):
            self.assertIn("couldn't", self.run_command(expr)[0])
        self.router.llm_engine.generate_response.assert_not_called()

    @patch("playwright.sync_api.sync_playwright")
    @patch("controllers.browser_controller.brave_path", return_value="brave.exe")
    def test_browser_chain(self, path, driver):
        launch = driver.return_value.start.return_value.chromium.launch
        new_page = launch.return_value.new_page
        page = new_page.return_value
        page.is_closed.return_value = False
        page.url = "https://www.youtube.com/results?search_query=piano"
        page.locator.return_value.first.get_attribute.return_value = "/watch?v=music"
        for command in ("open brave next search for yt and in yt search for piano",
                        "Open Brave, next search for YT, and in YouTube, search for piano.",
                        "open brave search for youtube then search for piano",
                        "open, brave, then, search, YouTube, for piano",
                        "open Brave then search for piano on YouTube"):
            reply, _ = self.run_command(command)
            self.assertIn("piano", reply)
            self.assertEqual(page.goto.call_args.args[0], page.url)
        self.assertEqual(page.goto.call_count, 5)
        launch.assert_called_once_with(executable_path="brave.exe", headless=False)
        new_page.assert_called_once()
        self.apps.open_app.assert_not_called()
        self.run_command("play the first video")
        self.assertEqual(page.goto.call_args.args[0], "https://www.youtube.com/watch?v=music")

    def test_stop_before_unknown_step_or_inline_confirmation(self):
        for text in ("open brave then delete everything", "open brave then confirm click",
                     "open chrome then type", "open calculator then 1/0",
                     " then ".join(["open brave"] * 9)):
            self.run_command(text)
        self.apps.open_app.assert_not_called()

    def test_failed_search_stops(self):
        self.router.browser = Mock()
        self.router.browser.search.return_value = False, "offline"
        self.assertEqual(self.run_command("open Edge then search GitHub for C++ and Python then check CPU"),
                         ("offline", False))
        self.router.browser.search.assert_called_once_with("C++ and Python", site="github", browser="edge")
        self.apps.get_cpu_usage.assert_not_called()

    def test_screen_and_editor(self):
        self.router.keyboard = Mock()
        self.apps.open_app.return_value = True, "opened"
        self.apps.wait_for_foreground.return_value = False
        self.run_command("open Notepad then type Hello")
        self.router.keyboard.type_text.assert_not_called()
        self.apps.wait_for_foreground.return_value = True
        self.router.visual_mouse.elements.editable_focus = Mock(return_value=True)
        self.router.keyboard.type_text.return_value = True, "typed"
        self.run_command("open Notepad then type Hello and then open Chrome")
        self.router.keyboard.type_text.assert_called_once_with("Hello and then open Chrome")
        self.assertEqual(command_label("open notepad then type hello"), "[private command]")

    def test_multiple_metrics_and_math(self):
        self.apps.get_cpu_usage.return_value = True, "CPU"
        self.apps.get_ram_usage.return_value = True, "RAM"
        result = self.run_command("check CPU then 7+7+8 next check RAM")
        self.assertEqual(result, ("CPU 22 RAM", False))

    @patch("core.workflow.sleep")
    def test_desktop_actions(self, sleep):
        keyboard = self.router.keyboard = Mock()
        keyboard.select_all.return_value = True, "selected"
        keyboard.copy.return_value = True, "copied"
        keyboard.press_key.return_value = True, "scrolled"
        self.apps.set_volume.return_value = True, "adjusted"
        result = self.run_command("select all and copy then scroll down then set volume to 40%")
        self.assertEqual(result, ("selected copied scrolled adjusted", False))
        keyboard.press_key.assert_called_once_with("pagedown")
        self.apps.set_volume.assert_called_once_with(40)


class ChainedClicks(unittest.TestCase):
    setUp = test_visual_mouse.MouseCommands.setUp

    def test_individual_confirmation(self):
        self.router.app_controller.get_cpu_usage.return_value = True, "CPU"
        run = self.router.execute
        self.assertIn("confirm click", run("click File then click New then check CPU")[0])
        self.mouse.click.assert_not_called()
        self.assertIn("confirm click", run("confirm click")[0])
        self.mouse.click.assert_called_once()
        self.router.app_controller.get_cpu_usage.assert_not_called()
        self.assertIn("CPU", run("confirm click")[0])
        self.assertEqual(self.mouse.click.call_count, 2)

    def test_discard_tail(self):
        run = self.router.execute
        for cancel in ("cancel", "hello", "7+7+8"):
            run("click File then check CPU")
            run(cancel)
            run("confirm click")
        run("click File then check CPU")
        self.screen.putpixel((240, 150), (0, 0, 0))
        run("confirm click")
        self.mouse.click.assert_not_called()
        self.router.app_controller.get_cpu_usage.assert_not_called()

    def test_dispatch_failure(self):
        self.mouse.click.return_value = False, "blocked"
        self.router.execute("click File then check CPU")
        self.router.execute("confirm click")
        self.router.app_controller.get_cpu_usage.assert_not_called()
