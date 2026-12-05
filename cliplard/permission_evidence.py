"""Versioned structured local assertions; not a license or legal verification."""
import json

PREFIX="cliplard-evidence-v1:"
KINDS=("ownership","written_permission","license","other")


def _text(value,limit,required=False):
    if (not isinstance(value,str) or len(value)>limit or (required and not value.strip()) or
            any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in value)):
        raise ValueError("Invalid evidence field")
    return value.strip()


def encode_evidence(value):
    if not isinstance(value,dict) or set(value)!={"kind","reference","attribution"} or value["kind"] not in KINDS:
        raise ValueError("Invalid structured evidence")
    attribution=value["attribution"]
    if not isinstance(attribution,dict) or set(attribution)!={"creator","title","credit"}:
        raise ValueError("Invalid attribution")
    normalized={"kind":value["kind"],"reference":_text(value["reference"],1000,True),
                "attribution":{"creator":_text(attribution["creator"],200),
                               "title":_text(attribution["title"],300),
                               "credit":_text(attribution["credit"],400)}}
    encoded=PREFIX+json.dumps(normalized,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    if len(encoded)>2000:
        raise ValueError("Evidence exceeds storage limit")
    return encoded


def evidence_summary(value):
    """Expose declared attribution, never the private evidence reference."""
    if isinstance(value,str) and value.startswith(PREFIX):
        try:
            parsed=json.loads(value[len(PREFIX):])
            canonical=encode_evidence(parsed)
            if canonical==value:
                return {"kind":parsed["kind"],"attribution":parsed["attribution"]}
        except (ValueError,RecursionError,TypeError):
            pass
    return {"kind":"legacy","attribution":None}
