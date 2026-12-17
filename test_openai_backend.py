import unittest
import wave
from io import BytesIO
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from core.llm_engine import LLMEngine
from core.openai_backend import OpenAIBackend
from voice.speech_recognition import SpeechRecognizer


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.backend = OpenAIBackend("testing")
        self.addCleanup(self.backend.close)
        self.post = Mock()
        self.backend.http.post = self.post
        self.post.return_value.status_code = 200

    @patch("voice.speech_recognition.WhisperModel")
    @patch("voice.speech_recognition.sd.InputStream")
    def test_voice_route(self, stream, whisper):
        recog = SpeechRecognizer(self.backend)
        whisper.assert_not_called()
        self.post.return_value.json.return_value = {"text": "Confirm click."}
        recog.vad = Mock()
        recog.vad.run.return_value = np.array(0.9), None, None
        def feed():
            for _ in range(7):
                stream.call_args.kwargs["callback"](np.zeros((512, 1), dtype=np.float32),
                                                   512, None, Mock(input_overflow=False))
        stream.return_value.__enter__.side_effect = feed
        self.assertEqual(recog.listen_and_transcribe(0.2), "Confirm click.")
        payload = self.post.call_args.kwargs
        self.assertEqual(payload["data"]["model"], "gpt-transcribe")
        with wave.open(BytesIO(payload["files"]["file"][1])) as audio:
            self.assertEqual((audio.getframerate(), audio.getnchannels(), audio.getsampwidth()),
                             (16000, 1, 2))

    def test_screen_coordinates(self):
        self.post.return_value.json.return_value = {"choices": [{
            "finish_reason": "stop", "message": {"content": '{"point_2d":[250,500]}'}
        }]}
        with patch("core.llm_engine.CodexBackend", return_value=self.backend):
            engine = LLMEngine()
        self.assertEqual(engine.locate(Image.new("RGB", (801, 601)), "Continue"), (200, 300))
        payload = self.post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "gpt-5.4-mini")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertTrue(payload["messages"][1]["content"][0]["image_url"]["url"]
                        .startswith("data:image/png;base64,"))

    def test_missing_key(self):
        self.backend.key = ""
        with self.assertRaisesRegex(RuntimeError, "setup_openai"):
            self.backend.chat([], 128)
        self.post.assert_not_called()

    def test_quota(self):
        self.post.return_value.status_code = 429
        with self.assertRaisesRegex(RuntimeError, "quota"):
            self.backend.chat([], 128)
