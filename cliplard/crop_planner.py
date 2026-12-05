"""Offline crop planning from anonymous detector boxes; no detector or renderer."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SubjectBox:
    x: float
    y: float
    width: float
    height: float
    confidence: float

    def __post_init__(self):
        values=(self.x,self.y,self.width,self.height,self.confidence)
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
            raise ValueError("Invalid subject observation")
        if not (0<=self.x<1 and 0<=self.y<1 and 0<self.width<=1-self.x+1e-9
                and 0<self.height<=1-self.y+1e-9 and 0<=self.confidence<=1):
            raise ValueError("Subject box outside frame")


@dataclass(frozen=True)
class Observation:
    time_ms: int
    boxes: tuple[SubjectBox,...]=()

    def __post_init__(self):
        if type(self.time_ms) is not int or not 0<=self.time_ms<=120000:
            raise ValueError("Invalid observation time")
        if not isinstance(self.boxes,tuple) or len(self.boxes)>64 or any(
                not isinstance(b,SubjectBox) for b in self.boxes):
            raise ValueError("Invalid subject boxes")


@dataclass(frozen=True)
class CropPoint:
    time_ms: int
    x: int
    y: int
    width: int
    height: int


def plan_crop(width,height,observations,*,confidence=.6,speed=1.0):
    """Produce even in-bounds 9:16 crop positions from bounded observations.

    Choose highest-confidence box, hold on missing detections, center initially.
    Speed caps movement per axis in crop widths/heights per second.
    This is not identity tracking or speaker selection.
    """
    if any(type(v) is not int or not 32<=v<=16384 for v in (width,height)):
        raise ValueError("Unsupported frame dimensions")
    if not isinstance(observations,tuple) or not 1<=len(observations)<=2400:
        raise ValueError("Invalid observations")
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (confidence,speed)) or not (
            0<=confidence<=1 and .1<=speed<=4):
        raise ValueError("Invalid tracking settings")
    scale=min(width//18,height//32)
    cw,ch=18*scale,32*scale
    x,y=(width-cw)/2,(height-ch)/2
    previous=None
    points=[]
    for observation in observations:
        if not isinstance(observation,Observation) or (previous is not None and observation.time_ms<=previous):
            raise ValueError("Observations must have increasing timestamps")
        boxes=[b for b in observation.boxes if b.confidence>=confidence]
        if boxes:
            b=max(boxes,key=lambda b:(b.confidence,b.width*b.height))
            tx=min(width-cw,max(0,(b.x+b.width/2)*width-cw/2))
            ty=min(height-ch,max(0,(b.y+b.height/2)*height-ch/2))
            if previous is None:
                x,y=tx,ty
            else:
                dt=(observation.time_ms-previous)/1000
                x+=max(-cw*speed*dt,min(cw*speed*dt,tx-x))
                y+=max(-ch*speed*dt,min(ch*speed*dt,ty-y))
        points.append(CropPoint(observation.time_ms,int(x//2)*2,int(y//2)*2,cw,ch))
        previous=observation.time_ms
    return tuple(points)
