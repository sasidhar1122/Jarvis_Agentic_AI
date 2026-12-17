import unittest
from unittest.mock import Mock, patch

from PIL import Image
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QFontDatabase, QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from core.command_router import CommandRouter
from core.llm_engine import LLMEngine


class MouseCommands(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.locate.return_value = (240, 150)
        self.router = CommandRouter(Mock(), self.engine)
        self.router.visual_mouse.elements.find = Mock(return_value=set())
        self.screen = Image.new("RGB", (480, 300), "white")
        for name, args in [
            ("pyautogui.screenshot", dict(side_effect=lambda: self.screen.copy())),
            ("pyautogui.size", dict(return_value=self.screen.size)),
            ("win32gui.WindowFromPoint", dict(return_value=10)),
            ("win32gui.GetForegroundWindow", dict(return_value=20)),
            ("time.sleep", {}),
        ]:
            item = patch("controllers.visual_mouse." + name, **args)
            item.start()
            self.addCleanup(item.stop)
        mouse = patch("controllers.visual_mouse.MouseController")
        self.mouse = mouse.start().return_value
        self.addCleanup(mouse.stop)
        self.mouse.click.return_value = (True, "clicked")
        self.mouse.double_click.return_value = (True, "double")
        self.mouse.move_to.return_value = (True, "moved")

    def test_confirm_once(self):
        run = self.router.execute
        self.assertIn("confirm click", run("Please right-click on the Back button.")[0])
        self.mouse.click.assert_not_called()
        run("Confirm click.")
        run("confirm click")
        self.mouse.click.assert_called_once_with(240, 150, button="right")

    def test_animation_settles_once(self):
        self.router.execute("click Back")
        changed = self.screen.copy()
        changed.putpixel((240, 150), (0, 0, 0))
        with patch("controllers.visual_mouse.pyautogui.screenshot",
                   side_effect=[changed, self.screen.copy()]), patch("time.sleep") as sleep:
            self.router.execute("confirm click")
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [0.25, 0.55])
        self.mouse.click.assert_called_once_with(240, 150, button="left")

    def test_no_retry_for_stable_or_different_window(self):
        for foreground in (20, 21):
            self.router.execute("click Back")
            with patch("controllers.visual_mouse.win32gui.GetForegroundWindow",
                       return_value=foreground), patch("time.sleep") as sleep:
                self.router.execute("confirm click")
            sleep.assert_called_once_with(0.25)
            self.mouse.click.assert_called_once()

    def test_expired_during_retry(self):
        visual = self.router.visual_mouse
        self.router.execute("click Back")
        item = visual.pending
        self.screen.putpixel((240, 150), (0, 0, 0))
        def settle(delay):
            if delay == 0.55:
                self.screen.putpixel((240, 150), (255, 255, 255))
                item.expires = 0
        with patch("time.sleep", side_effect=settle):
            self.router.execute("confirm click")
        self.assertEqual(item.expires, 0)
        self.mouse.click.assert_not_called()

    def test_click_with_punctuation_never_goes_to_chat(self):
        message, _ = self.router.execute("Click, add or switch the profile.")
        self.assertIn("one visible target", message)
        self.router.visual_mouse.elements.find.return_value = {(240, 150)}
        message, _ = self.router.execute("Click, minimize.")
        self.assertIn("confirm click", message)
        self.router.llm_engine.generate_response.assert_not_called()
        self.mouse.click.assert_not_called()

    @patch("controllers.visual_mouse.win32gui.GetWindowText", return_value="Test")
    def test_voice_test_signal_only_during_dispatch(self, title):
        import win32event
        event = win32event.CreateEvent(None, False, False, "JARVIS.TestClick.10")
        self.addCleanup(event.Close)
        self.router.visual_mouse.test_title = "Test"
        received = []
        def click(*args, **kwargs):
            received.append(win32event.WaitForSingleObject(event, 0))
            return True, "clicked"
        self.mouse.click.side_effect = click
        self.router.execute("click Banana")
        self.assertEqual(win32event.WaitForSingleObject(event, 0), win32event.WAIT_TIMEOUT)
        self.router.execute("confirm click")
        self.assertEqual(received, [win32event.WAIT_OBJECT_0])
        self.assertEqual(win32event.WaitForSingleObject(event, 0), win32event.WAIT_TIMEOUT)

    def test_cancel_or_change(self):
        run = self.router.execute
        for other in ("cancel", "hello"):
            run("click Back")
            run(other)
            run("confirm click")
        run("click Back")
        self.screen.putpixel((240, 150), (0, 0, 0))
        run("confirm click")
        run("click Back")
        self.router.visual_mouse.pending.expires = 0
        run("confirm click")
        self.mouse.click.assert_not_called()

    def test_mismatch(self):
        self.engine.matches_target.return_value = False
        self.router.execute("click Save")
        self.router.execute("confirm click")
        self.mouse.click.assert_not_called()

    def test_native_label_skips_vision_and_requires_confirmation(self):
        self.router.visual_mouse.elements.find.return_value = {(240, 150)}
        self.router.execute("click Continue")
        self.engine.locate.assert_not_called()
        self.engine.matches_target.assert_not_called()
        self.mouse.click.assert_not_called()
        self.router.execute("confirm click")
        self.mouse.click.assert_called_once_with(240, 150, button="left")

    def test_duplicate_label(self):
        self.router.visual_mouse.elements.find.return_value = {(240, 150), (240, 200)}
        self.router.execute("click Continue")
        self.router.execute("confirm click")
        self.engine.locate.assert_not_called()
        self.mouse.click.assert_not_called()

    def test_move_and_double(self):
        self.router.execute("move the mouse to Continue")
        self.mouse.move_to.assert_called_once_with(240, 150)
        self.router.execute("double click Continue")
        self.router.execute("confirm click")
        self.mouse.double_click.assert_called_once_with(240, 150)

    def test_offscreen_button(self):
        app = QApplication.instance() or QApplication([])
        window = QWidget()
        window.resize(480, 300)
        button = QPushButton("Continue", window)
        font = QFontDatabase.addApplicationFont("C:/Windows/Fonts/arial.ttf")
        button.setFont(QFont(QFontDatabase.applicationFontFamilies(font)[0], 14))
        button.setGeometry(160, 110, 160, 80)
        clicked = Mock()
        button.clicked.connect(clicked)
        # The mocked display and QTest coordinates use logical pixels at every DPI.
        self.screen = Image.fromqimage(window.grab().toImage().scaled(window.size()))
        def simulate(x, y, button):
            widget = window.childAt(x, y)
            QTest.mouseClick(widget, Qt.MouseButton.LeftButton,
                             pos=widget.mapFrom(window, QPoint(x, y)))
            return True, "clicked"
        self.mouse.click.side_effect = simulate
        self.router.execute("Click Continue")
        clicked.assert_not_called()
        self.router.execute("confirm click")
        clicked.assert_called_once()
        window.close()

    def test_bounds(self):
        engine = LLMEngine()
        with patch.object(engine, "_request", return_value='{"point_2d":[1001,0]}'):
            self.assertIsNone(engine.locate(self.screen, "Back"))
        engine.client.close()
