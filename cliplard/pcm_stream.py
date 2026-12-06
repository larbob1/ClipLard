"""Internal bounded stdout stream for a trusted, fixed decoder command.

Separate from the existing in-memory runner. A small queue provides
backpressure; only the caller writes the spool. No shell or public command
interface. Timeouts/cancellation are cooperative between consumer writes,
not a hard limit on disk I/O or process teardown.
"""
from contextlib import closing,contextmanager
import math
import os
import queue
import signal
import subprocess
import threading
import time

from .media_tools import _input,_tool
from .sequential_pcm_spool import spool_reference,_expected,MAX_SPOOL_BYTES,MAX_CHUNK_BYTES

QUEUE_CHUNKS=2


def _validate(timeout,max_output,cancelled):
    if (type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0<timeout<=600
            or type(max_output) is not int or not 1<=max_output<=MAX_SPOOL_BYTES
            or (cancelled is not None and not callable(cancelled))):
        raise ValueError("Invalid PCM stream execution bounds")


def _chunks(args,timeout,max_output,*,cancelled=None):
    """Lazy generator; owner must close it on early exit.

    EOF is successful only after the reader finishes and the direct child
    exits successfully. Failed/abandoned streams kill and reap the child.
    On POSIX also signal its process group; Windows covers the direct child
    only. Trusted executables must not spawn detached pipe holders.
    """
    _validate(timeout,max_output,cancelled)
    if cancelled is not None and cancelled():
        raise ValueError("PCM stream cancelled")
    deadline=time.monotonic()+timeout
    pending=queue.Queue(maxsize=QUEUE_CHUNKS)
    stop=threading.Event()
    done=threading.Event()
    failed=threading.Event()
    try:
        child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,bufsize=0,start_new_session=(os.name=="posix"))
    except OSError as exc:
        raise ValueError("PCM stream launch failed") from exc

    def read():
        try:
            with child.stdout as stream:
                while not stop.is_set():
                    chunk=stream.read(MAX_CHUNK_BYTES)
                    if not chunk:
                        break
                    while not stop.is_set():
                        try:
                            pending.put(chunk,timeout=.05)
                            break
                        except queue.Full:
                            continue
        except Exception:
            failed.set()
        finally:
            done.set()

    reader=threading.Thread(target=read,name="cliplard-pcm-stream-reader",daemon=True)
    success=started=False
    received=0
    try:
        reader.start()
        started=True
        while True:
            if cancelled is not None and cancelled():
                raise ValueError("PCM stream cancelled")
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise ValueError("PCM stream timed out")
            if failed.is_set():
                raise ValueError("PCM stream read failed")
            # Once done is set the producer can no longer enqueue data.
            if done.is_set() and pending.empty():
                if child.poll() is not None:
                    if child.returncode!=0:
                        raise ValueError("PCM stream decoder failed")
                    success=True
                    return
                time.sleep(min(.05,remaining))
                continue
            try:
                chunk=pending.get(timeout=min(.05,remaining))
            except queue.Empty:
                continue
            received+=len(chunk)
            if received>max_output:
                raise ValueError("PCM stream output exceeded limit")
            yield chunk
    finally:
        stop.set()
        if not success:
            if os.name=="posix":
                try:
                    os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except OSError:
                    if child.poll() is None:
                        child.kill()
            elif child.poll() is None:
                child.kill()
        child.wait()
        if started:
            reader.join(timeout=2)
            if reader.is_alive():
                raise ValueError("PCM stream reader did not stop")
        else:
            child.stdout.close()


@contextmanager
def decode_spooled_reference(ffmpeg,snapshot,duration_ms,*,byte_budget,confirmed=False,
                             timeout=600,cancelled=None):
    """Experimental sequential decode to an ephemeral PCM reference.

    Requires an already verified input and established audio timeline.
    Caller owns permission, resource admission and source identity fences.
    No seek/trim/pad, no cache, no production worker hook. The disk check in
    spool_reference happens before the lazy child generator starts.
    """
    if confirmed is not True:
        raise ValueError("Explicit sequential reference execution required")
    expected=_expected(duration_ms,byte_budget)
    _validate(timeout,expected,cancelled)
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin",*_input(snapshot),
          "-map","0:a:0","-vn","-sn","-dn","-ac","1","-ar","16000",
          "-c:a","pcm_s16le","-f","s16le","pipe:1"]
    with closing(_chunks(args,timeout,expected,cancelled=cancelled)) as chunks:
        with spool_reference(chunks,duration_ms,byte_budget=byte_budget) as ref:
            # The generator has reached successful child EOF and reaped the
            # process before the spool is sealed and exposed.
            if cancelled is not None and cancelled():
                raise ValueError("PCM stream cancelled")
            yield ref
