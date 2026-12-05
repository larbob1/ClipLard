"""Bounded desktop media history and explicit safe queue transitions."""
import re
from .automation import TASK_STATES
from .media_tasks import change_task

PAGE_SIZE=25


def list_desktop_tasks(conn,*,page=0,kind="all",state="all",search=""):
    if (conn.in_transaction or type(page) is not int or not 0<=page<=40000 or
        kind not in ("all","transcribe","render") or state not in ("all",*TASK_STATES) or
        not isinstance(search,str) or len(search)>100 or any(ord(c)<32 for c in search)):
        raise ValueError("Invalid task filters")
    where=""" FROM media_tasks t JOIN campaigns c ON c.id=t.campaign_id
        WHERE (?='all' OR t.kind=?) AND (?='all' OR t.state=?)
        AND (?='' OR instr(lower(c.name),lower(?))>0 OR c.id=?)"""
    args=(kind,kind,state,state,search,search,search)
    fields=("id","campaign_id","campaign_name","kind","state","priority","attempts","created_at","has_result")
    with conn:
        conn.execute("BEGIN")
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("""SELECT t.id,t.campaign_id,c.name,t.kind,t.state,t.priority,
            t.attempts,t.created_at,t.result_id IS NOT NULL"""+where+
            " ORDER BY t.created_at DESC,t.id LIMIT ? OFFSET ?",(*args,PAGE_SIZE,page*PAGE_SIZE))
        tasks=[]
        for row in rows:
            item=dict(zip(fields,row))
            item["has_result"]=bool(item["has_result"])
            tasks.append(item)
    return {"schema_version":1,"page":page,"page_size":PAGE_SIZE,"total":total,
            "tasks":tasks,"publishing_enabled":False}


def control_desktop_task(conn,task_id,action,*,attempts):
    if (not isinstance(task_id,str) or not re.fullmatch(r"[0-9a-f]{32}",task_id) or
        action not in ("cancel","retry") or type(attempts) is not int or not 0<=attempts<=3):
        raise ValueError("Invalid desktop task request")
    task=change_task(conn,task_id,action,expected_attempts=attempts)
    return {"id":task["id"],"state":task["state"],"attempts":task["attempts"],
            "publishing_enabled":False}
