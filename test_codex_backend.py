import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch, Mock
from core.vision_server import VisionServer

from PIL import Image
from core.llm_engine import LLMEngine


class CodexTests(unittest.TestCase):
    def test_predictions_are_bounded_and_never_cross_navigation(self):
        engine = LLMEngine()
        image = Image.new("RGB", (120, 60))
        first = dict(action="click", value="A", question="Is A visible?")
        second = dict(action="click", value="B", question="Is B visible?")
        def decide(action, predictions):
            with patch.object(engine, "_visual_step", return_value=dict(
                    action=action, value="Begin", predictions=predictions)):
                return engine.next_action(image, [], {})
        result = decide("click", [first, second])
        self.assertEqual(result["proposal"]["proposal"]["value"], "B")
        self.assertNotIn("proposal", decide("click", [first, second, first]))
        self.assertNotIn("proposal", decide("navigate", [first]))
        self.assertNotIn("proposal", decide("click", [dict(action="open")]))

    def test_session_uses_current_turn_and_requires_completion(self):
        server = VisionServer("unused")
        server.thread = "session"
        server._rpc = Mock(return_value={"turn": {"id": "current"}})
        for turn in ("obsolete", "current"):
            server.inbox.put({"method": "item/completed", "params": {
                "threadId": "session", "turnId": turn, "item": {
                    "type": "agentMessage", "text": '{"value":"' + turn + '"}'}}})
        server.inbox.put({"method": "turn/completed", "params": {
            "threadId": "session", "turn": {"id": "current", "status": "completed"}}})
        self.assertEqual(server.infer("decide", "image", {}), '{"value":"current"}')
        self.assertTrue(server.inbox.empty())

    def test_session_failure_never_replays_an_action(self):
        engine = LLMEngine()
        server = engine.client.vision = Mock()
        server.infer.side_effect = TimeoutError()
        with patch.object(engine, "_request") as fallback, self.assertRaises(RuntimeError):
            engine.next_action(Image.new("RGB", (80, 60)), [{"user":"continue"}], {})
        fallback.assert_not_called()
        server.close.assert_called_once()
        self.assertIsNone(engine.client.vision)

    def test_api_login_rejected(self):
        engine = LLMEngine()
        with patch.object(engine.client, "_run", return_value=CompletedProcess(
                [], 0, "Logged in using an API key", "")) as run:
            with self.assertRaisesRegex(RuntimeError, "ChatGPT"):
                engine.generate_response("hello")
            run.assert_called_once()

    def test_image_cleanup(self):
        engine = LLMEngine()
        paths = []
        def run(args, cwd, *rest, **kwargs):
            if args[0] == "login":
                return CompletedProcess(args, 0, "", "Logged in using ChatGPT")
            self.assertIn("read-only", args)
            self.assertIn("--ephemeral", args)
            path = Path(args[args.index("--image")+1])
            self.assertTrue(path.exists())
            paths.append(path)
            return CompletedProcess(args, 0, '{"point_2d":[500,500]}', "")
        with patch.object(engine.client, "_run", side_effect=run):
            self.assertEqual(engine.locate(Image.new("RGB", (101, 81)), "OK"), (50, 40))
        self.assertFalse(paths[0].exists())
