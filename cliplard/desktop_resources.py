"""Typed desktop preferences and point-in-time admission diagnostics."""
import hashlib
import json
import time

from .settings import DEFAULTS,read_settings,write_setting,validate
from .resources import resource_status
from .media_slots import running_count

MAX_INPUT=4096

def _revision(values):
    return hashlib.sha256(json.dumps(values,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def snapshot(conn,sample,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Resource snapshot requires idle connection")
    with conn:
        conn.execute("BEGIN")
        values=read_settings(conn)
        running=running_count(conn,int(clock()))
        return {"schema_version":1,"settings":values,"revision":_revision(values),
                "running":running,**resource_status(values,sample,running=running),
                "publishing_enabled":False}

def save(conn,payload):
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid settings request")
    request=json.loads(payload)
    if not isinstance(request,dict) or set(request)!={"revision","settings"}:
        raise ValueError("Invalid settings request")
    values=request["settings"]
    if not isinstance(values,dict) or set(values)!=set(DEFAULTS):
        raise ValueError("Invalid settings fields")
    for key,value in values.items():
        validate(key,value)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if request["revision"]!=_revision(read_settings(conn)):
            raise ValueError("Settings changed; refresh before saving")
        for key,value in values.items():
            write_setting(conn,key,value)
        result=read_settings(conn)
        return {"settings":result,"revision":_revision(result),"publishing_enabled":False}
