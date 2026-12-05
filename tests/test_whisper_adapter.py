from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import wave

from cliplard.whisper_adapter import WhisperConfig,LocalWhisper


class WhisperAdapterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.model=self.root/"model"
        self.model.mkdir()
        for name in ("model.bin","config.json","tokenizer.json","preprocessor_config.json"):
            (self.model/name).write_bytes(b"synthetic")
        self.audio=self.root/"audio.wav"
        with wave.open(str(self.audio),"wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(bytes(32000))

    def test_complete_local_assets_required(self):
        (self.model/"tokenizer.json").unlink()
        with self.assertRaises(ValueError):
            WhisperConfig(self.model,"test")
        with self.assertRaises(ValueError):
            WhisperConfig(Path("tiny"),"test")

    def test_device_configuration(self):
        self.assertEqual(WhisperConfig(self.model,"test","cuda","float16").device,"cuda")
        for kwargs in ({"compute_type":"float16"},{"device":"cuda"},{"cpu_threads":0},{"language":"English"}):
            with self.assertRaises(ValueError):
                WhisperConfig(self.model,"test",**kwargs)

    def test_lazy_load_and_local_inference_contract(self):
        engine=Mock()
        item=SimpleNamespace(start=0,end=1,text=" Test text ",
            words=[SimpleNamespace(start=0,end=.4,word=" Test"),SimpleNamespace(start=.4,end=1,word=" text")])
        engine.transcribe.return_value=(iter([item]),SimpleNamespace(language="en"))
        factory=Mock(return_value=engine)
        with patch.dict(sys.modules,{"faster_whisper":SimpleNamespace(WhisperModel=factory)}):
            adapter=LocalWhisper(WhisperConfig(self.model,"test"))
            factory.assert_not_called()
            result=adapter.transcribe(self.audio)
            factory.assert_called_once_with(str(self.model),device="cpu",compute_type="int8",
                cpu_threads=4,num_workers=1,local_files_only=True)
            self.assertTrue(engine.transcribe.call_args.kwargs["word_timestamps"])
            self.assertEqual(result.language,"en")
            self.assertEqual(result.audio_ms,1000)
            self.assertEqual(result.segments[0].words[1].start_ms,400)
            self.assertEqual(adapter.simulated,False)

    def test_empty_speech(self):
        engine=Mock()
        engine.transcribe.return_value=(iter([]),SimpleNamespace(language="en"))
        with patch.object(LocalWhisper,"_load",return_value=engine):
            self.assertEqual(LocalWhisper(WhisperConfig(self.model,"test")).transcribe(self.audio).segments,())

    def test_invalid_model_timing_fails_closed(self):
        engine=Mock()
        engine.transcribe.return_value=(iter([SimpleNamespace(start=0,end=2,text="Bad",words=[])]),
                                        SimpleNamespace(language="en"))
        with patch.object(LocalWhisper,"_load",return_value=engine):
            with self.assertRaises(ValueError):
                LocalWhisper(WhisperConfig(self.model,"test")).transcribe(self.audio)

    def test_missing_optional_engine(self):
        with patch.dict(sys.modules,{"faster_whisper":None}):
            with self.assertRaises(ValueError):
                LocalWhisper(WhisperConfig(self.model,"test")).transcribe(self.audio)


    def test_language_confidence_measured_only_for_auto_language(self):
        engine=Mock()
        engine.transcribe.return_value=(iter([]),SimpleNamespace(language="en",language_probability=0.72))
        with patch.object(LocalWhisper,"_load",return_value=engine):
            auto=LocalWhisper(WhisperConfig(self.model,"test")).transcribe(self.audio)
            forced=LocalWhisper(WhisperConfig(self.model,"test",language="en")).transcribe(self.audio)
        self.assertEqual(auto.language_confidence,0.72)
        self.assertIsNone(forced.language_confidence)
