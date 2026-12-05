"""Implemented local metadata capabilities, not live platform eligibility claims."""
from dataclasses import asdict,dataclass
from .metadata_parsers import MAX_BYTES,MAX_ITEMS,parse_youtube,parse_video_rss,parse_twitch


@dataclass(frozen=True)
class Capability:
    provider:str
    format:str
    requires_feed_id:bool
    offline_import:bool=True
    live_discovery:bool=False
    media_acquisition:bool=False
    rights_grant:bool=False
    publishing:bool=False


_CAPABILITIES=(Capability("youtube","video-resource-json",False),
               Capability("rss","video-enclosure-rss",True),
               Capability("twitch","video-metadata-json",False))
PROVIDERS=tuple(c.provider for c in _CAPABILITIES)
ERROR_CODES=("unsupported_provider","invalid_options","invalid_document","invalid_encoding","document_too_large")


class ProviderError(ValueError):
    def __init__(self,code):
        if code not in ERROR_CODES:
            raise ValueError("Unknown provider error")
        self.code=code
        super().__init__(code)


def capabilities():
    return {"schema_version":1,"providers":[asdict(c) for c in _CAPABILITIES],
            "max_document_bytes":MAX_BYTES,"max_items":MAX_ITEMS,
            "live_access_enabled":False,"publishing_enabled":False}


def parse_metadata_document(provider,payload,*,feed_id=None):
    if provider not in PROVIDERS:
        raise ProviderError("unsupported_provider")
    if (provider=="rss" and (not isinstance(feed_id,str) or not feed_id.strip() or len(feed_id)>200
            or any(ord(c)==0 or 0xD800<=ord(c)<=0xDFFF for c in feed_id))) or (provider!="rss" and feed_id is not None):
        raise ProviderError("invalid_options")
    if not isinstance(payload,bytes):
        raise ProviderError("invalid_document")
    if len(payload)>MAX_BYTES:
        raise ProviderError("document_too_large")
    try:
        if provider=="youtube":
            return parse_youtube(payload)
        if provider=="twitch":
            return parse_twitch(payload)
        return parse_video_rss(payload,feed_id)
    except UnicodeError:
        raise ProviderError("invalid_encoding") from None
    except (ValueError,RecursionError,TypeError):
        raise ProviderError("invalid_document") from None
