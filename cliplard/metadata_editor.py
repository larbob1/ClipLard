"""Local metadata revisions and extractive fixture suggestions, never publication."""
import json
import re
import time
from . import publication_drafts as drafts
from .timeline_editor import _base
from .clip_candidates import _check_candidate
from .captions import build_cues
from .scheduler_config import _epoch

MAX_REVISIONS=1000
MAX_INPUT=32768

def _context(conn,cid,identifier,platform,clock):
    drafts._id(cid)
    drafts._id(identifier)
    if not isinstance(platform,str) or platform not in drafts.LIMITS:
        raise ValueError("Unknown fixture platform")
    candidate,base=_base(conn,cid,identifier,clock)
    stored=_check_candidate(conn,cid,candidate,clock=clock)
    cues=build_cues(stored.transcript,candidate["start_ms"],candidate["end_ms"])
    texts=tuple(c.text for c in cues)
    return base,texts

def _tags(tags):
    if (not isinstance(tags,list) or len(tags)>10 or
            any(not isinstance(t,str) or not re.fullmatch(r"#[A-Za-z0-9_]{1,40}",t) for t in tags)
            or len({t.casefold() for t in tags})!=len(tags)):
        raise ValueError("Invalid hashtag candidates")
    return tags

def _words(text):
    return re.findall(r"[A-Za-z0-9_]+",text.casefold())

def _validate(platform,metadata):
    if not isinstance(metadata,dict) or set(metadata)!={"title","description","hashtags"}:
        raise ValueError("Invalid authoring fields")
    drafts._metadata(platform,{k:metadata[k] for k in ("title","description")})
    _tags(metadata["hashtags"])
    return metadata

def _grounded(metadata,texts):
    # Strict extractive fixture: both text fields must be exact complete cue
    # text, not a bag-of-words claim test or a semantic truth guarantee.
    return (metadata["title"] in texts and
            (metadata["description"]=="" or metadata["description"] in texts) and
            all(tag[1:].casefold() in set(_words(" ".join(texts))) for tag in metadata["hashtags"]))

def suggest(conn,cid,identifier,platform,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Suggestion requires idle connection")
    with conn:
        conn.execute("BEGIN")
        base,texts=_context(conn,cid,identifier,platform,clock)
        return _suggestion(platform,base,texts)


def _suggestion(platform,base,texts):
    title_limit,desc_limit=drafts.LIMITS[platform]
    possible=[t for t in texts if t and len(t)<=title_limit]
    result={"base_sha256":base,"method":"extractive_fixture_v1","requires_review":True,
            "publishing_enabled":False,"metadata":None,"reason":"no_supported_cue"}
    for title in possible:
        metadata={"title":title,"description":title if len(title)<=desc_limit else "",
                  "hashtags":[]}
        try:
            _validate(platform,metadata)
        except ValueError:
            continue
        result.update(metadata=metadata,reason=None)
        break
    return result


def _head(conn,identifier,platform):
    return conn.execute("""SELECT revision,payload_json,payload_sha256,created_at,approved_at
        FROM metadata_revisions WHERE candidate_id=? AND platform=? ORDER BY revision DESC LIMIT 1""",
        (identifier,platform)).fetchone()

def _decode(row,platform):
    rev,raw,digest,created,approved=row
    if (not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_INPUT or drafts._digest(raw)!=digest):
        raise ValueError("Metadata integrity failed")
    data=json.loads(raw)
    if (not isinstance(data,dict) or set(data)!={"schema_version","base_sha256","origin","metadata"}
            or type(data["schema_version"]) is not int or data["schema_version"]!=1
            or not isinstance(data["base_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",data["base_sha256"])
            or data["origin"] not in ("manual","extractive_fixture_v1")):
        raise ValueError("Invalid stored metadata")
    _validate(platform,data["metadata"])
    return data

def _public(row,platform,base,texts):
    data=_decode(row,platform)
    stale=data["base_sha256"]!=base
    return {"revision":row[0],"sha256":row[2],"base_sha256":data["base_sha256"],
        "origin":data["origin"],"metadata":data["metadata"],"stale":stale,
        "extractive_match":not stale and _grounded(data["metadata"],texts),
        "approved":not stale and row[4] is not None,"publishing_enabled":False}

def open_editor(conn,cid,identifier,platform,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Editor requires idle connection")
    with conn:
        conn.execute("BEGIN")
        base,texts=_context(conn,cid,identifier,platform,clock)
        head=_head(conn,identifier,platform)
        return {"base_sha256":base,"current":_public(head,platform,base,texts) if head else None,
                "publishing_enabled":False}

def save(conn,cid,identifier,platform,payload,*,expected_revision,expected_base_sha256,clock=time.time):
    if (conn.in_transaction or type(expected_revision) is not int or not 0<=expected_revision<MAX_REVISIONS
            or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT):
        raise ValueError("Invalid metadata edit")
    try:
        value=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid metadata JSON") from exc
    if not isinstance(value,dict) or set(value)!={"origin","metadata"} or value["origin"] not in ("manual","extractive_fixture_v1"):
        raise ValueError("Invalid metadata origin")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_idle_writer_locked
        require_idle_writer_locked(conn,"metadata")
        base,texts=_context(conn,cid,identifier,platform,clock)
        head=_head(conn,identifier,platform)
        if expected_revision!=(head[0] if head else 0) or expected_base_sha256!=base:
            raise ValueError("Metadata changed; refresh before editing")
        if head:
            _decode(head,platform)
        metadata=_validate(platform,value["metadata"])
        if value["origin"]=="extractive_fixture_v1" and not _grounded(metadata,texts):
            raise ValueError("Fixture suggestion not extractively supported")
        raw=drafts._json({"schema_version":1,"base_sha256":base,**value})
        if len(raw.encode("utf-8"))>MAX_INPUT:
            raise ValueError("Oversized metadata revision")
        now=_epoch(int(clock()))
        if head and now<max(head[3],head[4] or 0):
            raise ValueError("Metadata clock regressed")
        row=(expected_revision+1,raw,drafts._digest(raw),now,None)
        conn.execute("INSERT INTO metadata_revisions VALUES (?,?,?,?,?,?,?)",(identifier,platform,*row))
        return _public(row,platform,base,texts)

def approve(conn,cid,identifier,platform,revision,digest,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or type(revision) is not int:
        raise ValueError("Explicit metadata review required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_idle_writer_locked
        require_idle_writer_locked(conn,"metadata")
        base,texts=_context(conn,cid,identifier,platform,clock)
        head=_head(conn,identifier,platform)
        if not head or (head[0],head[2])!=(revision,digest):
            raise ValueError("Metadata revision changed")
        data=_decode(head,platform)
        if data["base_sha256"]!=base:
            raise ValueError("Metadata provenance changed")
        if data["origin"]=="extractive_fixture_v1" and not _grounded(data["metadata"],texts):
            raise ValueError("Fixture grounding changed")
        now=_epoch(int(clock()))
        if now<max(head[3],head[4] or 0):
            raise ValueError("Metadata clock regressed")
        if head[4] is None:
            conn.execute("UPDATE metadata_revisions SET approved_at=? WHERE candidate_id=? AND platform=? AND revision=?",
                         (now,identifier,platform,revision))
            head=(*head[:4],now)
        return _public(head,platform,base,texts)
