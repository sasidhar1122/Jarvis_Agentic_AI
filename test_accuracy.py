import unittest
from unittest.mock import patch, Mock
import win32con

from controllers.window_elements import caption_point, control_name, WindowElements
from voice.streaming import needs_review, review_command


class AccuracyTests(unittest.TestCase):
    def test_logged_minimize(self):
        self.assertTrue(needs_review("or minimise"))
        self.assertEqual(review_command("or minimise", "Click, minimize."), "click minimize")
        self.assertEqual(review_command("or minimise", "Click maximize."), "or minimise")
        self.assertEqual(review_command("or minimise", "Don't click minimize"), "or minimise")

    def test_installed_apps(self):
        self.assertTrue(needs_review("open chrom"))
        self.assertFalse(needs_review("open chrome"))
        self.assertEqual(review_command("open chrom", "Open Chrome."), "open chrome")
        self.assertEqual(review_command("open chrom", "Close Chrome."), "open chrom")
        self.assertEqual(review_command("open chrom", "Open calculator."), "open chrom")

    @patch("controllers.window_elements.win32gui")
    def test_native_minimize_without_vision(self, win):
        win.GetWindowRect.return_value = (0, 0, 1000, 700)
        win.WindowFromPoint.return_value = 1
        def hit(hwnd, msg, wp, lp, *args):
            self.assertEqual(msg, win32con.WM_NCHITTEST)
            return 1, win32con.HTMINBUTTON if 840 < (lp & 65535) < 885 else 1
        win.SendMessageTimeout.side_effect = hit
        elements = WindowElements()
        points = elements.find(1, "Minimise button", (1200, 800))
        self.assertEqual(len(points), 1)
        self.assertTrue(840 < next(iter(points))[0] < 885)
        self.assertIsNone(elements.client)
        win.WindowFromPoint.return_value = 2
        self.assertIsNone(caption_point(1, "minimize", (1200, 800)))

    @patch("controllers.window_elements.win32gui")
    def test_maximize_and_restore_are_distinct(self, win):
        win.GetWindowPlacement.return_value = (0, win32con.SW_SHOWMAXIMIZED)
        self.assertIsNone(caption_point(1, "maximize", (1000, 600)))
        self.assertEqual(control_name("Restore Down button"), "restore")

    @patch("controllers.window_elements.win32gui.WindowFromPoint", return_value=1)
    def test_named_profile(self, owner):
        e = WindowElements()
        e.client = Mock()
        e.api = Mock()
        matches = Mock(Length=2)
        def item(name, x):
            return Mock(CurrentName=name, CurrentIsEnabled=True, CurrentIsOffscreen=False,
                        CurrentBoundingRectangle=Mock(left=x, right=x+80, top=20, bottom=60))
        matches.GetElement.side_effect = [item("Profile: Alice Lee", 100), item("Profile: Sam", 200)]
        e.client.ElementFromHandle.return_value.FindAll.side_effect = [Mock(Length=0), matches]
        self.assertEqual(e._lookup(1, "Alice Lee profile", (800, 600)), {(140, 40)})
