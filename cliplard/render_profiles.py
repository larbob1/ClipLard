"""Versioned fixed video layouts; no arbitrary user-provided filter strings."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class RenderProfile:
    filtergraph: str
    dimensions: tuple[int,int] | None
    caption_style: str | None = None
    encoder: str = "libx264"
    dynamic: bool = False
    composite: bool = False
    audio_normalized: bool = False


SOURCE = "source-h264-aac-v1"
DYNAMIC = "vertical-subject-h264-aac-v1"
DYNAMIC_OUTLINE = "vertical-subject-outline-h264-aac-v1"
DYNAMIC_BOX = "vertical-subject-box-h264-aac-v1"
VERTICAL_CROP = "vertical-crop-h264-aac-v1"
VERTICAL_PAD = "vertical-pad-h264-aac-v1"
VERTICAL_NORMALIZED = "vertical-crop-loudnorm-h264-aac-v1"
LOUDNORM_FILTER = "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000"
VERTICAL_SPLIT = "vertical-split-h264-aac-v1"
VERTICAL_BLUR = "vertical-blur-h264-aac-v1"

# Single input, fixed left/right panels; no speaker recognition or extra media.
_PANEL = ("scale=1080:960:force_original_aspect_ratio=decrease:"
          "force_divisible_by=2,pad=1080:960:(ow-iw)/2:(oh-ih)/2:black")
_SPLIT_GRAPH = ("setsar=1,split=2[l][r];"
    "[l]crop=w='2*floor(iw/4)':h=ih:x=0:y=0,"+_PANEL+"[top];"
    "[r]crop=w='2*floor(iw/4)':h=ih:x=iw-ow:y=0,"+_PANEL+"[bottom];"
    "[top][bottom]vstack=inputs=2,setsar=1")
# Crop before scaling; blur a small image to bound filter work.
_BLUR_GRAPH = ("setsar=1,split=2[bg][fg];"
    "[bg]crop=w='18*floor(min(iw/18,ih/32))':h='32*floor(min(iw/18,ih/32))',"
    "scale=270:480,boxblur=12:2,scale=1080:1920[back];"
    "[fg]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2[front];"
    "[back][front]overlay=(W-w)/2:(H-h)/2:shortest=1,setsar=1")

_BASE = {
    SOURCE: RenderProfile(
        "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
        None),
    # Crop before scaling to avoid a potentially enormous intermediate image.
    # Exact 9:16 crop with even dimensions, centered by FFmpeg.
    VERTICAL_CROP: RenderProfile(
        "setsar=1,crop=w='18*floor(min(iw/18,ih/32))':h='32*floor(min(iw/18,ih/32))',scale=1080:1920,setsar=1",
        (1080,1920)),
    VERTICAL_PAD: RenderProfile(
        "setsar=1,scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
        (1080,1920)),
}

VERTICAL_CROP_CAPTIONS = "vertical-crop-outline-h264-aac-v1"
VERTICAL_PAD_CAPTIONS = "vertical-pad-box-h264-aac-v1"
VERTICAL_WORD_HIGHLIGHT = "vertical-crop-word-highlight-h264-aac-v1"
VERTICAL_WORD_POP = "vertical-crop-word-pop-h264-aac-v1"

_CPU = {
    **_BASE,
    VERTICAL_NORMALIZED: RenderProfile(_BASE[VERTICAL_CROP].filtergraph,(1080,1920),audio_normalized=True),
    VERTICAL_SPLIT: RenderProfile(_SPLIT_GRAPH,(1080,1920),composite=True),
    VERTICAL_BLUR: RenderProfile(_BLUR_GRAPH,(1080,1920),composite=True),
    DYNAMIC: RenderProfile("",(1080,1920),dynamic=True),
    DYNAMIC_OUTLINE: RenderProfile("",(1080,1920),"outline",dynamic=True),
    DYNAMIC_BOX: RenderProfile("",(1080,1920),"box",dynamic=True),
    VERTICAL_CROP_CAPTIONS: RenderProfile(_BASE[VERTICAL_CROP].filtergraph,(1080,1920),"outline"),
    VERTICAL_PAD_CAPTIONS: RenderProfile(_BASE[VERTICAL_PAD].filtergraph,(1080,1920),"box"),
    VERTICAL_WORD_HIGHLIGHT: RenderProfile(_BASE[VERTICAL_CROP].filtergraph,(1080,1920),"word-highlight"),
    VERTICAL_WORD_POP: RenderProfile(_BASE[VERTICAL_CROP].filtergraph,(1080,1920),"word-pop"),
}

# Preserve the exact layout and caption style when changing encoding device.
NVENC_FALLBACK = MappingProxyType({
    "source-nvenc-aac-v1": SOURCE,
    "vertical-subject-nvenc-aac-v1": DYNAMIC,
    "vertical-subject-outline-nvenc-aac-v1": DYNAMIC_OUTLINE,
    "vertical-subject-box-nvenc-aac-v1": DYNAMIC_BOX,
    "vertical-crop-nvenc-aac-v1": VERTICAL_CROP,
    "vertical-crop-loudnorm-nvenc-aac-v1": VERTICAL_NORMALIZED,
    "vertical-pad-nvenc-aac-v1": VERTICAL_PAD,
    "vertical-split-nvenc-aac-v1": VERTICAL_SPLIT,
    "vertical-blur-nvenc-aac-v1": VERTICAL_BLUR,
    "vertical-crop-outline-nvenc-aac-v1": VERTICAL_CROP_CAPTIONS,
    "vertical-pad-box-nvenc-aac-v1": VERTICAL_PAD_CAPTIONS,
    "vertical-crop-word-highlight-nvenc-aac-v1": VERTICAL_WORD_HIGHLIGHT,
    "vertical-crop-word-pop-nvenc-aac-v1": VERTICAL_WORD_POP,
})
PROFILES = MappingProxyType({
    **_CPU,
    **{name:RenderProfile(_CPU[cpu].filtergraph,_CPU[cpu].dimensions,
                          _CPU[cpu].caption_style,"h264_nvenc",_CPU[cpu].dynamic,_CPU[cpu].composite,_CPU[cpu].audio_normalized)
       for name,cpu in NVENC_FALLBACK.items()},
})


def get_profile(name):
    if not isinstance(name,str) or name not in PROFILES:
        raise ValueError("Unknown render profile")
    return PROFILES[name]
