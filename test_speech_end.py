import unittest
import json
from unittest.mock import Mock, patch

import numpy as np

from voice.speech_recognition import SpeechEnd, SpeechRecognizer, UnclearSpeech, check_reply
from voice.streaming import StreamingSpeech, click_intent


class SpeechTiming(unittest.TestCase):
    def test_misheard_window_controls(self):
        for phrase in ["lick minimize", "liquor minimise", "Click, minimize."]:
            self.assertEqual(click_intent(phrase), "click minimize")
        for phrase in ["don't click minimize", "type click minimize", "quick question"]:
            self.assertEqual(click_intent(phrase), phrase)

    def test_unicode_reply_on_legacy_console(self):
        from io import BytesIO, TextIOWrapper
        from voice.speech_output import SpeechOutput
        speaker = SpeechOutput.__new__(SpeechOutput)
        speaker.voice = Mock()
        with patch("sys.stdout", TextIOWrapper(BytesIO(), encoding="cp1252")):
            speaker.speak("Click the − symbol.")
        speaker.voice.Speak.assert_called_once()

    def test_wake_sustained_scores_and_isolated_spike(self):
        from voice.wake_word import WakeWordDetector
        detector = WakeWordDetector.__new__(WakeWordDetector)
        detector.model = Mock()
        detector.model.predict.side_effect = [{"hey_jarvis": x} for x in
                                              [0]*6 + [0.38, 0.02, 0.27, 0.29]]
        detector.sample_rate, detector.chunk_size = 16000, 1280
        detector.threshold, detector.streaming = 0.25, None
        with patch("voice.wake_word.sd.InputStream") as stream, patch(
                "voice.wake_word.sd.query_devices", return_value={"name": "fixture"}):
            read = stream.return_value.__enter__.return_value.read
            read.return_value = np.zeros((1280, 1), dtype=np.int16), False
            self.assertTrue(detector.wait_for_wake_word())
            self.assertEqual(read.call_count, 4)

    def test_only_a_corroborated_click_can_be_corrected(self):
        engine = StreamingSpeech.__new__(StreamingSpeech)
        engine.model = Mock()
        engine.model.vosk_model_find_word.return_value = 1
        engine.vosk = Mock()
        decoder = engine.vosk.KaldiRecognizer.return_value
        decoder.FinalResult.return_value = json.dumps({
            "text": "click banana", "result": [{"conf": 1.0}, {"conf": 0.98}]})
        audio = np.zeros(512)
        labels = lambda: {"banana", "close"}
        for phrase in ["Click, Vannana.", "luke banana"]:
            self.assertEqual(engine.clarify_click(phrase, audio, labels), "click banana")
        for phrase in ["banana", "don't click banana", "confirm click", "cancel"]:
            self.assertEqual(engine.clarify_click(phrase, audio, labels), phrase)
        decoder.FinalResult.return_value = '{"text":"[unk]"}'
        self.assertEqual(engine.clarify_click("luke banana", audio, labels), "luke banana")

    def check_confirmation(self, main, check, confidence=1.0):
        engine = StreamingSpeech.__new__(StreamingSpeech)
        engine.main, engine.check = Mock(), Mock()
        engine.parts, engine.check_parts = [], []
        for decoder, text in [(engine.main, main), (engine.check, check)]:
            decoder.FinalResult.return_value = json.dumps({
                "result": [{"word": word, "conf": confidence} for word in text.split()]
            })
        return engine.finish()

    def test_confirmation_requires_both_decoders(self):
        self.assertEqual(self.check_confirmation("confirm click", "confirm click"), "confirm click")
        for main, check in [("confirm click", "cancel"), ("click", "confirm click"),
                            ("cancel", "confirm click")]:
            self.assertIsNone(self.check_confirmation(main, check))
        self.assertIsNone(self.check_confirmation("confirm click", "confirm click", 0.6))

    def test_negative_and_explicit_cancel(self):
        for text in ["cancel", "don't confirm click", "do not click"]:
            self.assertEqual(self.check_confirmation(text, "cancel"), "cancel click")
        self.assertEqual(self.check_confirmation("don't confirm click", "confirm click"),
                         "cancel click")

    def test_uncertain_confirmation_needs_corroboration(self):
        engine = Mock(confirm_supported=False, conflicting_reply=False)
        for text in ["Confirm click.", "click", ""]:
            with self.assertRaises(UnclearSpeech):
                check_reply(text, engine)
        engine.confirm_supported = True
        self.assertEqual(check_reply("Confirm click.", engine), "confirm click")
        self.assertEqual(check_reply("Don't confirm click.", engine), "cancel click")
        engine.conflicting_reply = True
        for text in ["confirm click", "cancel click"]:
            with self.assertRaises(UnclearSpeech):
                check_reply(text, engine)

    def test_short_pause_does_not_end_command(self):
        session = Mock()
        scores = [0.8] * 4 + [0.1] * 21 + [0.9] * 5 + [0.1] * 25
        session.run.side_effect = [(np.array(score), None, None) for score in scores]
        detector = SpeechEnd(session)
        result = [detector.finished(np.zeros(512, dtype=np.float32)) for _ in scores]
        self.assertFalse(any(result[:-1]))
        self.assertTrue(result[-1])

    @patch("voice.speech_recognition.sd.InputStream")
    def test_resumed_speech_discards_first_draft(self, stream):
        recog = SpeechRecognizer.__new__(SpeechRecognizer)
        recog.backend = None
        recog.button_labels = None
        recog.streaming = Mock()
        recog.streaming.parts = []
        recog.streaming.partial.return_value = "open"
        recog.streaming.finish.return_value = None
        recog.vad = Mock()
        scores = [0.9] * 5 + [0.0] * 20 + [0.9] * 5 + [0.0] * 25
        recog.vad.run.side_effect = [(np.array(s), None, None) for s in scores]
        recog.block_size, recog.sample_rate = 512, 16000
        first, second = Mock(), Mock()
        first.result.return_value = "open"
        second.result.return_value = "open calculator"
        recog.decoder = Mock()
        recog.decoder.submit.side_effect = [first, second]
        def feed():
            for _ in scores:
                stream.call_args.kwargs["callback"](np.zeros(512).reshape(-1, 1),
                                                   512, None, Mock(input_overflow=False))
        stream.return_value.__enter__.side_effect = feed
        partials = []
        self.assertEqual(recog.listen_and_transcribe(partial_callback=partials.append),
                         "open calculator")
        self.assertEqual(partials, ["open", ""])
        first.cancel.assert_called_once()
        first.result.assert_not_called()
        second.result.assert_called_once()

    @patch("voice.speech_recognition.sd.InputStream")
    def test_late_speech_with_empty_transcript_requests_retry(self, stream):
        recog = SpeechRecognizer.__new__(SpeechRecognizer)
        recog.backend = None
        recog.button_labels = None
        recog.streaming = Mock()
        recog.streaming.parts = []
        recog.streaming.finish.return_value = None
        recog.decoder = Mock()
        recog.decoder.submit.return_value.result.return_value = ""
        recog.vad = Mock()
        scores = [0.0] * 150 + [0.9] * 20 + [0.0] * 25
        recog.vad.run.side_effect = [(np.array(s), None, None) for s in scores]
        recog.block_size, recog.sample_rate = 512, 16000
        def feed():
            for _ in scores:
                stream.call_args.kwargs["callback"](np.zeros((512, 1)), 512, None,
                                                   Mock(input_overflow=False))
        stream.return_value.__enter__.side_effect = feed
        with self.assertRaises(UnclearSpeech):
            recog.listen_and_transcribe()
        self.assertEqual(recog.streaming.feed.call_count, 12 + 20 + 25)

    @patch("voice.speech_recognition.sd.InputStream")
    def test_silence_skips_decoder(self, stream):
        recog = SpeechRecognizer.__new__(SpeechRecognizer)
        recog.vad = Mock()
        recog.vad.run.return_value = (np.array(0.0), None, None)
        recog.block_size = 512
        recog.sample_rate = 16000
        recog.model = Mock()
        recog.backend = None
        recog.streaming = None
        def feed():
            for _ in range(32):
                stream.call_args.kwargs["callback"](np.zeros((512, 1), dtype=np.float32),
                                                   512, None, Mock(input_overflow=False))
        stream.return_value.__enter__.side_effect = feed
        self.assertEqual(recog.listen_and_transcribe(1), "")
        recog.model.transcribe.assert_not_called()
