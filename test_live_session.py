import unittest
from unittest.mock import Mock, patch
import test_visual_mouse
from core.live_session import named_domain
from core.live_vision import LiveVision


class LiveTests(unittest.TestCase):
    def setUp(self):
        test_visual_mouse.MouseCommands.setUp(self)
        self.addCleanup(self.router.live.pool.shutdown)
        for name, value in (("GetCursorPos", (7, 7)), ("GetAsyncKeyState", 0)):
            p = patch("core.live_session.win32api." + name, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        self.run_goal = self.router.execute
        sensor = patch("core.live_session.VisualMemory")
        sensor.start().return_value.read.return_value = None
        self.addCleanup(sensor.stop)
        self.run_goal("start live mode")
        self.point = dict(action="click", value="Plum", x=500, y=500)

    def test_correct_before_click_and_verify_after(self):
        frames = []
        decisions = iter([self.point, dict(self.point, x=250, value="Olive"),
                          dict(action="done", value="Olive selected")])
        def decide(image, history, apps):
            frames.append(image.getpixel((0, 0)))
            return next(decisions)
        self.engine.next_action.side_effect = decide
        self.assertIn("Plum", self.run_goal("pick the darker one")[0])
        self.assertIn("Olive", self.run_goal("actually the other one")[0])
        self.mouse.click.assert_not_called()
        def change(*args, **kwargs):
            self.screen.putpixel((0, 0), (0, 0, 0))
            return True, "clicked"
        self.mouse.click.side_effect = change
        self.assertEqual(self.run_goal("confirm click")[0], "Olive selected")
        self.mouse.click.assert_called_once_with(120, 150, button="left")
        self.assertEqual(frames[-1], (0, 0, 0))
        self.assertIn({"user": "pick the darker one"}, self.engine.next_action.call_args.args[1])

    def test_cancel(self):
        self.engine.next_action.return_value = self.point
        self.run_goal("choose one")
        self.run_goal("stop")
        self.run_goal("confirm click")
        self.assertFalse(self.router.live.active)
        self.assertFalse(self.router.live.history)
        self.mouse.click.assert_not_called()

    def test_changed_pixels(self):
        self.engine.next_action.return_value = self.point
        self.run_goal("choose one")
        self.screen.putpixel((240, 150), (0, 0, 0))
        self.run_goal("confirm click")
        self.mouse.click.assert_not_called()
        self.engine.next_action.assert_called_once()

    def test_interrupted(self):
        self.engine.next_action.return_value = dict(action="open", value="brave")
        def redirect(future, interrupted):
            self.router.mouse_cancelled = lambda: True
        self.router.live.listen = redirect
        self.assertIn("Stopped", self.run_goal("open brave and find the search field")[0])
        self.router.app_controller.open_app.assert_not_called()

    def test_compound_goal_goes_to_visual_planner_intact(self):
        goal = "Search YouTube for piano lessons then play the first video"
        self.engine.next_action.return_value = dict(action="ask", value="Which lesson?")
        self.assertEqual(self.run_goal(goal)[0], "Which lesson?")
        self.engine.next_action.assert_called_once()
        self.assertEqual(self.engine.next_action.call_args.args[1], [{"user": goal}])
        self.assertIsNone(self.router.visual_mouse.pending)
        self.mouse.click.assert_not_called()
        self.router.app_controller.open_app.assert_not_called()

    def test_no_live_shortcuts(self):
        self.engine.next_action.return_value = dict(action="ask", value="Clarify")
        for i, goal in enumerate(("open brave", "click Back", "what buttons are visible",
                                  "click the first tab then count the tabs",
                                  "what color is the top bar", "switch to brave"), 1):
            self.assertEqual(self.run_goal(goal)[0], "Clarify")
            self.assertEqual(self.engine.next_action.call_count, i)
            self.assertEqual(self.engine.next_action.call_args.args[1][-1], {"user":goal})
        self.router.app_controller.open_app.assert_not_called()
        self.router.visual_mouse.elements.find.assert_not_called()

    def test_model_sees_changed_pixels_after_prefetch(self):
        vision = LiveVision()
        self.addCleanup(vision.close)
        with patch.object(vision.model, "chat", side_effect=["Observe", "blue"]) as chat:
            vision.warm(self.screen)
            vision.warming.result()
            self.screen.paste("blue", (0, 0, 480, 300))
            answer = vision.decide(self.screen, [{"user":"What changed?"}], {})
            self.assertEqual(answer, {"action":"done", "value":"blue"})
            pictures = [c.args[0][1]["content"][0] for c in chat.call_args_list]
            self.assertNotEqual(pictures[0], pictures[1])

    def test_spoken_domain_guard(self):
        self.assertTrue(named_domain("example.com", "visit ex ample dot com"))
        self.assertFalse(named_domain("example.com", "visit myexample.com"))
        self.assertFalse(named_domain("example.com", "visit example.com.other"))
        self.assertFalse(named_domain("example.com/path", "go to example.com/path"))

    def test_small_model_cannot_invent_apps_or_click(self):
        vision = LiveVision()
        self.addCleanup(vision.close)
        vision.router.compact = True
        apps = {"alpha":1, "beta":2}
        with patch.object(vision.router, "chat", side_effect=["beta","click","Alpha"]) as chat:
            self.assertIsNone(vision.focus(self.screen, "focus alpha", apps))
            self.assertIsNone(vision.focus(self.screen, "open alpha", apps))
            self.assertEqual(vision.focus(self.screen, "switch to alpha", apps),
                             {"action":"focus","value":"alpha"})
            self.assertIsNone(vision.focus(self.screen, "compare alpha and beta", apps))
            self.assertEqual(chat.call_count, 3)

    def test_local_read_requires_both_models_and_cannot_dispatch(self):
        vision = LiveVision()
        self.addCleanup(vision.close)
        vision.router.compact = True
        with patch.object(vision.router, "chat", side_effect=["Yes","Yes","No"]), patch.object(
                vision.model, "chat", side_effect=["blue","OPEN brave","red"]):
            self.assertEqual(vision.read_current(self.screen, "What color?"),
                             dict(action="done", value="blue"))
            self.assertIsNone(vision.read_current(self.screen, "What color now?"))
            self.assertIsNone(vision.read_current(self.screen, "What changed?"))

    def test_model_proposal_requires_new_visual_evidence(self):
        self.router.live.vision = Mock()
        self.router.live.vision.decide.return_value = None
        self.router.live.vision.verify.return_value = False
        self.engine.next_action.side_effect = [
            dict(self.point, proposal=dict(self.point, question="Is the next control visible?")),
            dict(action="ask", value="Which control?")]
        self.run_goal("select two controls")
        self.assertEqual(self.run_goal("confirm click")[0], "Which control?")
        self.router.live.vision.verify.assert_called_once()
        self.assertIsNone(self.router.visual_mouse.pending)
        self.mouse.click.assert_called_once()

    def test_verified_followup_click_still_needs_confirmation(self):
        vision = self.router.live.vision = Mock()
        vision.decide.return_value = None
        vision.verify.return_value = True
        self.engine.next_action.return_value = dict(self.point, proposal=dict(
            self.point, question="Is the label visible?", value="Next"))
        self.run_goal("select two controls")
        self.assertIn("Next", self.run_goal("confirm click")[0])
        self.run_goal("cancel")
        self.run_goal("confirm click")
        self.mouse.click.assert_called_once()
        self.assertIsNone(self.router.live.proposal)

    def test_second_prediction_requires_another_fresh_check(self):
        vision = self.router.live.vision = Mock()
        vision.decide.return_value = None
        vision.verify.side_effect = [True, False]
        last = dict(self.point, question="Is the third label visible?", value="Third")
        other = dict(self.point, question="Is the second label visible?", value="Second", proposal=last)
        self.engine.next_action.side_effect = [
            dict(self.point, proposal=other), dict(action="ask", value="Screen changed")]
        self.run_goal("choose three labels")
        self.assertIn("Second", self.run_goal("confirm click")[0])
        self.assertEqual(self.run_goal("confirm click")[0], "Screen changed")
        self.assertEqual(vision.verify.call_count, 2)
        self.assertEqual(self.mouse.click.call_count, 2)
        self.assertIsNone(self.router.visual_mouse.pending)

    def test_writable_combo_box_only(self):
        elements = self.router.visual_mouse.elements
        elements.api = Mock(UIA_EditControlTypeId=50004, UIA_ComboBoxControlTypeId=50003)
        field = Mock(CurrentControlType=50003)
        pattern = field.GetCurrentPattern.return_value.QueryInterface.return_value
        pattern.CurrentIsReadOnly = True
        self.assertFalse(elements.text_field(field))
        pattern.CurrentIsReadOnly = False
        self.assertTrue(elements.text_field(field))

    def test_wait_for_focus_does_not_type_or_ignore_interrupts(self):
        elements = self.router.visual_mouse.elements
        with patch.object(elements, "editable_focus", side_effect=[False, True]) as check:
            self.assertTrue(elements.wait_for_editor(20, lambda: False))
            self.assertEqual(check.call_count, 2)
            self.assertFalse(elements.wait_for_editor(20, lambda: True))
            self.assertFalse(elements.wait_for_editor(21, lambda: False))
            self.assertEqual(check.call_count, 2)

    def test_domain_navigation_uses_verified_https(self):
        elements = self.router.visual_mouse.elements
        elements.api = Mock(UIA_EditControlTypeId=50004)
        field = Mock(CurrentControlType=50004, CurrentName="Address bar", CurrentHasKeyboardFocus=True)
        elements.client = Mock()
        elements.client.GetFocusedElement.return_value = field
        keyboard = Mock()
        keyboard.hotkey.return_value = keyboard.press_key.return_value = (True, "ok")
        with patch("win32process.GetWindowThreadProcessId", return_value=(1, 2)), patch(
                "psutil.Process") as proc, patch.object(elements, "editable_focus", return_value=True), patch.object(
                elements, "search_focus", return_value=True) as verify:
            proc.return_value.name.return_value = "brave.exe"
            self.assertTrue(elements.visit_domain(20, "example.com", keyboard, lambda: False))
            verify.assert_called_once_with(20, "https://example.com")
            field.GetCurrentPattern.return_value.QueryInterface.return_value.SetValue.assert_called_once_with(
                "https://example.com")
            keyboard.press_key.assert_called_once_with("enter")

    def test_unrequested_app(self):
        self.engine.next_action.return_value = dict(action="open", value="brave")
        self.run_goal("find a label")
        self.router.app_controller.open_app.assert_not_called()

    def test_no_execution_of_arbitrary_output(self):
        self.engine.next_action.return_value = dict(action="execute", value="open chrome")
        self.assertIn("Unsupported", self.run_goal("read this")[0])
        self.router.app_controller.open_app.assert_not_called()
