"""Fixed ASS styling for private, clip-relative burn-in. No raw filter inputs."""
import textwrap
from types import MappingProxyType

from .captions import Cue, _clean

EMPHASIS_STYLES=frozenset(("word-highlight","word-pop"))
# Fixed 1080x1920 lower safe-zone policy; actual glyph metrics vary by font.
STYLES=MappingProxyType({
    "word-highlight": "Default,DejaVu Sans,52,&H0000E8FF,&H0000E8FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,160,160,440,1",
    "word-pop": "Default,DejaVu Sans,52,&H0000E8FF,&H0000E8FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,160,160,440,1",
    "outline": "Default,DejaVu Sans,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,1,2,100,100,300,1",
    "box": "Default,DejaVu Sans,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,8,0,2,100,100,300,1",
})
HEADER="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
EVENTS="""
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _stamp(cs):
    hours,cs=divmod(cs,360000)
    minutes,cs=divmod(cs,6000)
    seconds,cs=divmod(cs,100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{cs:02d}"


def encode_ass(cues,*,duration_ms,style):
    if not isinstance(style,str) or style not in STYLES:
        raise ValueError("Unknown caption style")
    if type(duration_ms) is not int or not 1<=duration_ms<=120000:
        raise ValueError("Invalid caption duration")
    if not isinstance(cues,tuple) or len(cues)>10000:
        raise ValueError("Invalid cues")
    lines=[]
    previous=0
    for cue in cues:
        if not isinstance(cue,Cue) or cue.start_ms<previous or cue.end_ms>duration_ms:
            raise ValueError("Invalid caption timing")
        previous=cue.end_ms
        start=(cue.start_ms+9)//10
        end=cue.end_ms//10
        if end<=start:
            continue
        # Prevent ASS override tags and escape sequences from transcript text.
        text=_clean(cue.text).replace("\\","＼")
        emphasis=style in EMPHASIS_STYLES
        wrapped=textwrap.wrap(text,width=20 if emphasis else 26,
                              break_long_words=True,break_on_hyphens=False)
        if not wrapped or len(wrapped)>(2 if emphasis else 3):
            raise ValueError("Caption exceeds preset layout; use shorter transcript segments")
        text=r"\N".join(wrapped)
        if style=="word-pop":
            # Only fixed numeric transforms; never interpolate user text in tags.
            # A short cue gets a static highlight rather than a truncated animation.
            if (end-start)*10>=160:
                text=r"{\fscx85\fscy85\t(0,80,\fscx100\fscy100)}"+text
        lines.append(f"Dialogue: 0,{_stamp(start)},{_stamp(end)},Default,,0,0,0,,{text}\n")
    payload=(HEADER+"Style: "+STYLES[style]+"\n"+EVENTS+"".join(lines)).encode("utf-8")
    if not lines or len(payload)>1024*1024:
        raise ValueError("Empty or oversized captions")
    return payload
