"""Optional local anonymous face-box detection; no identity or embedding output."""
from pathlib import Path
import hashlib
import tempfile

from .crop_planner import SubjectBox

MAX_MODEL_BYTES=16*1024**2


class LocalCascade:
    name="opencv-cascade-v1"
    simulated=False

    def __init__(self,model,*,expected_sha256=None):
        model=Path(model)
        if not model.is_absolute() or model.suffix.lower()!=".xml" or not model.is_file():
            raise ValueError("Expected trusted absolute cascade XML")
        if expected_sha256 is not None and (not isinstance(expected_sha256,str) or len(expected_sha256)!=64
                or any(c not in "0123456789abcdef" for c in expected_sha256)):
            raise ValueError("Invalid cascade digest")
        self.expected_sha256=expected_sha256
        self.model=model
        self.model_sha256=None
        self._engine=None
        self._numpy=None

    def _load(self):
        try:
            with self.model.open("rb") as source:
                payload=source.read(MAX_MODEL_BYTES+1)
            if not payload or len(payload)>MAX_MODEL_BYTES:
                raise ValueError("Invalid cascade asset size")
            digest=hashlib.sha256(payload).hexdigest()
            if self.expected_sha256 is not None and digest!=self.expected_sha256:
                raise ValueError("Cascade asset changed")
            import cv2
            import numpy
            with tempfile.TemporaryDirectory(prefix="cliplard-cascade-") as tmp:
                snapshot=Path(tmp)/"cascade.xml"
                snapshot.write_bytes(payload)
                engine=cv2.CascadeClassifier(str(snapshot))
                if engine.empty():
                    raise ValueError("Invalid cascade model")
            self.model_sha256=digest
            self._numpy=numpy
            self._engine=engine
        except Exception as exc:
            raise ValueError("Local cascade initialization failed") from exc

    def detect(self,pixels,width,height):
        if type(width) is not int or type(height) is not int or not (
            32<=width<=480 and 32<=height<=480) or not isinstance(pixels,bytes) or len(pixels)!=width*height:
            raise ValueError("Invalid grayscale frame")
        if self._engine is None:
            self._load()
        try:
            image=self._numpy.frombuffer(pixels,dtype=self._numpy.uint8).reshape((height,width))
            rectangles=self._engine.detectMultiScale(image,scaleFactor=1.1,minNeighbors=5,minSize=(24,24))
            if len(rectangles)>64:
                raise ValueError("Too many detections")
            boxes=[]
            for rect in rectangles:
                x,y,w,h=(int(v) for v in rect)
                if not (0<=x<x+w<=width and 0<=y<y+h<=height):
                    raise ValueError("Invalid detector rectangle")
                # Cascade acceptance is binary here; 1.0 is not calibrated confidence.
                boxes.append(SubjectBox(x/width,y/height,w/width,h/height,1.0))
            return tuple(boxes)
        except Exception as exc:
            raise ValueError("Local cascade detection failed") from exc
