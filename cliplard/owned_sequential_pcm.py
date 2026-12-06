"""Experimental context for an already owned configured transcription attempt.

No worker/CLI integration, inference, receipt persistence, reservation mutation
or authority upgrade. An exact decoded length is not a validated source timeline.
Only the pinned window is exposed; the source copy and PCM spool are ephemeral.
"""
from contextlib import contextmanager
from pathlib import Path
import time

from .eligibility import _fingerprint
from .long_transcription import _plan
from .processing_input import _verified_input_observed
from .sequential_pcm_fence import pin_owned_spool
from .pcm_stream import decode_spooled_reference


def _snapshot_matches(snapshot,identity):
    # Bound size before hashing the private copy again. The existing
    # fingerprint helper verifies regular-file identity during the read.
    if snapshot.stat().st_size!=identity["source_size_bytes"]:
        raise ValueError("Sequential PCM private snapshot changed")
    digest,size,_=_fingerprint(snapshot)
    if (digest,size)!=(identity["source_sha256"],identity["source_size_bytes"]):
        raise ValueError("Sequential PCM private snapshot changed")


class _OwnedWindow:
    def __init__(self,fence,reference,window):
        self._fence=fence
        self._reference=reference
        self._window=window
        self._closed=False

    def _read(self,operation):
        if self._closed:
            raise ValueError("Owned sequential PCM context closed")
        try:
            self._fence.check(full=True)
            value=operation()
            self._fence.check(full=True)
            return value
        except BaseException:
            self._closed=True
            raise

    def window(self):
        """Only the exact window reserved by the configured attempt."""
        return self._read(lambda:self._reference.window(self._window))

    def reference_identity(self):
        return self._read(self._reference.identity)


@contextmanager
def owned_window_reference(conn,campaign_id,run_id,index,ffmpeg,*,attempt,slot,review,
                           byte_budget,sample,memory_estimate,confirmed=False,
                           timeout=600,clock=time.time):
    """Stage an ephemeral decode under a pre-existing reservation.

    Full original eligibility is rechecked before and after reads. The
    cooperative decoder callback checks fresh database metadata; it does not
    continuously hash source bytes or measure hardware. Source copying and
    disk writes are not hard deadline bounded. Caller still owns all runtime
    and source timeline validation, journal completion and slot recovery.
    """
    fence=pin_owned_spool(conn,campaign_id,run_id,index,attempt=attempt,slot=slot,
        review=review,byte_budget=byte_budget,sample=sample,memory_estimate=memory_estimate,
        confirmed=confirmed,clock=clock)
    run=fence._run
    window=_plan(run)[index]
    with _verified_input_observed(conn,campaign_id,Path(run["path"]),clock=clock) as (snapshot,identity):
        fence.check_snapshot_identity(identity)
        _snapshot_matches(snapshot,identity)
        fence.check()
        with decode_spooled_reference(ffmpeg,snapshot,run["total_ms"],byte_budget=byte_budget,
                confirmed=True,timeout=timeout,cancelled=fence.cancelled) as reference:
            _snapshot_matches(snapshot,identity)
            fence.check(full=True)
            access=_OwnedWindow(fence,reference,window)
            try:
                yield access
                # A caller must not treat a normal context exit as valid if
                # it caught an earlier access error or eligibility changed.
                if access._closed:
                    raise ValueError("Owned sequential PCM context invalidated")
                _snapshot_matches(snapshot,identity)
                fence.check(full=True)
            finally:
                access._closed=True
    fence.check(full=True)
