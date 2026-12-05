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


SOURCE = "source-h264-aac-v1"
DYNAMIC = "vertical-subject-h264-aac-v1"
DYNAMIC_OUTLINE = "vertical-subject-outline-h264-aac-v1"
DYNAMIC_BOX = "vertical-subject-box-h264-aac-v1"
VERTICAL_CROP = "vertical-crop-h264-aac-v1"
VERTICAL_PAD = "vertical-pad-h264-aac-v1"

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

_CPU = {
    **_BASE,
    DYNAMIC: RenderProfile("",(1080,1920),dynamic=True),
    DYNAMIC_OUTLINE: RenderProfile("",(1080,1920),"outline",dynamic=True),
    DYNAMIC_BOX: RenderProfile("",(1080,1920),"box",dynamic=True),
    VERTICAL_CROP_CAPTIONS: RenderProfile(_BASE[VERTICAL_CROP].filtergraph,(1080,1920),"outline"),
    VERTICAL_PAD_CAPTIONS: RenderProfile(_BASE[VERTICAL_PAD].filtergraph,(1080,1920),"box"),
}

# Preserve the exact layout and caption style when changing encoding device.
NVENC_FALLBACK = MappingProxyType({
    "source-nvenc-aac-v1": SOURCE,
    "vertical-subject-nvenc-aac-v1": DYNAMIC,
    "vertical-subject-outline-nvenc-aac-v1": DYNAMIC_OUTLINE,
    "vertical-subject-box-nvenc-aac-v1": DYNAMIC_BOX,
    "vertical-crop-nvenc-aac-v1": VERTICAL_CROP,
    "vertical-pad-nvenc-aac-v1": VERTICAL_PAD,
    "vertical-crop-outline-nvenc-aac-v1": VERTICAL_CROP_CAPTIONS,
    "vertical-pad-box-nvenc-aac-v1": VERTICAL_PAD_CAPTIONS,
})
PROFILES = MappingProxyType({
    **_CPU,
    **{name:RenderProfile(_CPU[cpu].filtergraph,_CPU[cpu].dimensions,
                          _CPU[cpu].caption_style,"h264_nvenc",_CPU[cpu].dynamic)
       for name,cpu in NVENC_FALLBACK.items()},
})


def get_profile(name):
    if not isinstance(name,str) or name not in PROFILES:
        raise ValueError("Unknown render profile")
    return PROFILES[name]
