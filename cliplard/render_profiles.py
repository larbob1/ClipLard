"""Versioned fixed video layouts; no arbitrary user-provided filter strings."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class RenderProfile:
    filtergraph: str
    dimensions: tuple[int,int] | None


SOURCE = "source-h264-aac-v1"
VERTICAL_CROP = "vertical-crop-h264-aac-v1"
VERTICAL_PAD = "vertical-pad-h264-aac-v1"

PROFILES = MappingProxyType({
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
})


def get_profile(name):
    if not isinstance(name,str) or name not in PROFILES:
        raise ValueError("Unknown render profile")
    return PROFILES[name]
