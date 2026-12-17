import unittest
from unittest.mock import Mock
from PIL import Image
from core.visual_memory import VisualMemory
from core.llm_engine import LLMEngine


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.m = VisualMemory()
        self.red = Image.new("RGB", (120, 60), "red")
        self.blue = Image.new("RGB", (120, 60), "blue")

    def test_freshness_and_window(self):
        self.m.publish(1, 1, self.red, 0)
        self.assertIsNone(self.m.read(1.1, 1, 0))
        self.assertIsNone(self.m.read(1, 2, 0))
        self.m.publish(2, 1, self.blue, 0)
        image, past, _ = self.m.read(2, 1)
        self.assertEqual(image.getpixel((0,0)), (0,0,255))
        self.assertEqual(past[0][1].getpixel((0,0)), (255,0,0))
        self.m.publish(3, 2, self.red, 0)
        self.assertFalse(self.m.frames)

    def test_bounds_and_cancel(self):
        for n in range(20):
            self.m.publish(n, 1, self.red if n%2 else self.blue, 0)
        self.assertEqual(len(self.m.frames), 8)
        self.m.publish(51, 1, self.red, 0)
        self.assertFalse(self.m.frames)
        self.m.clear()
        self.m.publish(52, 1, self.blue, 0)
        self.assertIsNone(self.m.latest)
        self.m.publish(53, 1, self.blue, 1)
        self.m.stop()
        self.assertIsNone(self.m.latest)
        self.assertIsNone(self.m.anchor)

    def test_recall_read_only(self):
        engine = LLMEngine()
        engine.client = Mock()
        infer = engine.client.vision.infer
        infer.side_effect = ['{"action":"recall"}', '{"action":"done","value":"red"}',
                             '{"action":"recall"}', '{"action":"click"}']
        memory = ([{"age_ms":800}], [(1, self.red, [], 100)])
        self.assertEqual(engine.next_action(self.blue, [], {}, memory)["value"], "red")
        self.assertEqual(len(infer.call_args.args[1]), 2)
        with self.assertRaises(RuntimeError):
            engine.next_action(self.blue, [], {}, memory)

    def test_long_capture_gap_forgets_previous_state(self):
        self.m.publish(1, 1, self.red, 0)
        self.m.publish(34, 1, self.blue, 0)
        self.assertFalse(self.m.frames)

