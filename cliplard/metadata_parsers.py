"""Offline parsers for supplied YouTube video resources and video podcast RSS.

Inputs must be UTF-8 and bounded. No URLs are fetched or followed.
"""
import hashlib
import json
import re
import xml.etree.ElementTree as ET

from .metadata import VideoMetadata

MAX_BYTES = 2 * 1024 * 1024
MAX_ITEMS = 1000


def _text(payload):
    if not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
        raise ValueError("Invalid or oversized metadata document")
    return payload.decode("utf-8-sig")


def _json_document(payload):
    """Reject ambiguous keys and nonfinite values, including exponent overflow."""
    import math
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:
                raise ValueError("Duplicate metadata document field")
            result[key]=value
        return result
    def constant(_value):
        raise ValueError("Nonfinite metadata number")
    def finite(value):
        number=float(value)
        if not math.isfinite(number):
            raise ValueError("Nonfinite metadata number")
        return number
    return json.loads(_text(payload),object_pairs_hook=pairs,parse_constant=constant,parse_float=finite)


def _duration(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"P(?:(\d{1,6})D)?(?:T(?:(\d{1,6})H)?(?:(\d{1,6})M)?(?:(\d{1,6})S)?)?", value)
    if match is None or not any(match.groups()):
        return None
    days, hours, minutes, seconds = (int(x or 0) for x in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def parse_youtube(payload: bytes) -> tuple[VideoMetadata, ...]:
    """Parse a supplied videos.list JSON page, not search results or media."""
    document = _json_document(payload)
    if not isinstance(document, dict) or not isinstance(document.get("items"), list):
        raise ValueError("Invalid video resource page")
    items = document["items"]
    if len(items) > MAX_ITEMS:
        raise ValueError("Too many video resources")
    result = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("snippet"), dict):
            raise ValueError("Invalid video resource")
        snippet = item["snippet"]
        details = item.get("contentDetails", {})
        if not isinstance(details, dict):
            raise ValueError("Invalid content details")
        result.append(VideoMetadata("youtube", item.get("id"), snippet.get("channelId"),
                                    snippet.get("title"), snippet.get("description", ""),
                                    _duration(details.get("duration"))))
    return tuple(result)


def _podcast_duration(value):
    if not value or not re.fullmatch(r"\d{1,6}(?::\d{1,2}){0,2}", value):
        return None
    parts = [int(part) for part in value.split(":")]
    if any(part >= 60 for part in parts[1:]):
        return None
    total = 0
    for part in parts:
        total = total * 60 + part
    return total


def parse_video_rss(payload: bytes, feed_id: str) -> tuple[VideoMetadata, ...]:
    """Parse video enclosures only, scoped to a caller-assigned stable feed ID."""
    if not isinstance(feed_id, str) or not feed_id.strip() or len(feed_id) > 200:
        raise ValueError("Invalid feed ID")
    text = _text(payload)
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", text, re.IGNORECASE):
        raise ValueError("DTD and entity declarations are forbidden")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("Invalid RSS XML") from exc
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise ValueError("Expected RSS channel")
    items = channel.findall("item")
    if len(items) > MAX_ITEMS:
        raise ValueError("Too many RSS items")
    result = []
    for item in items:
        if not any(e.get("type", "").lower().startswith("video/") and e.get("url")
                   for e in item.findall("enclosure")):
            continue
        guid = (item.findtext("guid") or "").strip()
        title = (item.findtext("title") or "").strip()
        if not guid or not title:
            continue
        # Do not persist enclosure URLs or treat them as download permission.
        identity = hashlib.sha256(json.dumps([feed_id, guid], ensure_ascii=False).encode("utf-8")).hexdigest()
        duration = item.findtext("{http://www.itunes.com/dtds/podcast-1.0.dtd}duration")
        result.append(VideoMetadata("rss", identity, feed_id, title,
                                    item.findtext("description") or "",
                                    _podcast_duration(duration)))
    return tuple(result)


def _twitch_duration(value):
    if not isinstance(value,str):
        return None
    match=re.fullmatch(r"(?:(\d{1,6})h)?(?:(\d{1,6})m)?(?:(\d{1,6})s)?",value)
    if match is None or not any(match.groups()):
        return None
    h,m,s=(int(n or 0) for n in match.groups())
    return h*3600+m*60+s


def parse_twitch(payload:bytes)->tuple[VideoMetadata,...]:
    """Parse an offline video-metadata fixture with a data array; no API calls."""
    document=_json_document(payload)
    if not isinstance(document,dict) or not isinstance(document.get("data"),list):
        raise ValueError("Invalid Twitch video document")
    items=document["data"]
    if len(items)>MAX_ITEMS:
        raise ValueError("Too many video resources")
    result=[]
    for item in items:
        if not isinstance(item,dict):
            raise ValueError("Invalid video resource")
        result.append(VideoMetadata("twitch",item.get("id"),item.get("user_id"),
                                    item.get("title"),item.get("description",""),
                                    _twitch_duration(item.get("duration"))))
    return tuple(result)
