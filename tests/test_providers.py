import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.events import emit_event
from cliplard.providers import (DiscoveryCandidate, LocalDiscoveryProvider,
                                MockDiscoveryProvider, MockPublishingProvider,
                                PublishDraft)


class ProviderTests(unittest.TestCase):
    def test_local_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clip.mp4").touch()
            (root / "notes.txt").touch()
            candidates = list(LocalDiscoveryProvider(root).discover())
            self.assertEqual(candidates, [DiscoveryCandidate("local", str(root.resolve() / "clip.mp4"), root.resolve() / "clip.mp4")])

    def test_mock_discovery(self):
        candidate = DiscoveryCandidate("mock", "source-1")
        self.assertEqual(list(MockDiscoveryProvider((candidate,)).discover()), [candidate])
        self.assertIsNone(candidate.local_path)

    def test_preview_never_publishes(self):
        provider = MockPublishingProvider()
        draft = PublishDraft("job-1", "clip-1", "account-1")
        result = provider.preview(draft)
        self.assertTrue(result.simulated)
        self.assertFalse(result.published)
        self.assertEqual(provider.preview(draft), result)
        self.assertFalse(hasattr(provider, "publish"))

    def test_blank_draft_rejected(self):
        with self.assertRaises(ValueError):
            PublishDraft("", "clip", "account")

    def test_event_allowlist(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            emit_event("discovery.completed", scanned=2)
            with self.assertRaises(ValueError):
                emit_event("command.failed", token="secret")
            with self.assertRaises(ValueError):
                emit_event("discovery.completed", scanned="private/path")
        record = json.loads(err.getvalue())
        self.assertEqual(record["scanned"], 2)
        self.assertEqual(set(record), {"timestamp", "event", "scanned"})

    def test_cli_failure_does_not_leak_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()) as out:
                code = main(["--data-dir", str(root / "data"), "discover", str(root / "private-name")])
            self.assertEqual(code, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(json.loads(err.getvalue())["event"], "command.failed")
            self.assertNotIn("private-name", err.getvalue())
