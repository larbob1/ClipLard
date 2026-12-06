import {LongRunHistoryPanel} from "./LongRunHistoryPanel";
import {QueueInspectionPanel} from "./QueueInspectionPanel";
import {useInlineFocus} from "./useInlineFocus";
import { useEffect,useRef,useState } from "react";
import { readTasks,controlTask,taskStates,type TaskFilters,type TaskPage,type TaskRecord } from "./backend";

export function ProcessingTasks({refresh,onChanged}:{refresh:number;onChanged:()=>void}) {
  const [filters,setFilters]=useState<TaskFilters>({kind:"all",state:"all",search:""});
  const [search,setSearch]=useState("");
  const [page,setPage]=useState(0);
  const [result,setResult]=useState<TaskPage|null>(null);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [revision,setRevision]=useState(0);
  const [confirm,setConfirm]=useState<{task:TaskRecord;action:"cancel"|"retry"}|null>(null);
  const lock=useRef(false);
  const reviewFocus=useInlineFocus(confirm!==null);
  useEffect(()=>{
    let cancelled=false;
    setLoading(true);
    setConfirm(null);
    readTasks(page,filters).then(v=>{if(!cancelled)setResult(v);},()=>{if(!cancelled)setResult(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return ()=>{cancelled=true;};
  },[page,filters,revision,refresh]);
  function filter(next:TaskFilters) {setLoading(true);setPage(0);setFilters(next);setConfirm(null);}
  function navigate(next:number) {setLoading(true);setPage(next);setConfirm(null);}
  async function apply() {
    if(!confirm || lock.current || loading)return;
    const {task,action}=confirm;
    lock.current=true;setBusy(true);setConfirm(null);setNotice("");
    try {
      await controlTask(task,action);
      setNotice(action==="cancel"?"Queued task cancelled.":"Task returned to queue; no worker started.");
    } catch {
      setNotice("Action not confirmed. Review the refreshed state before retrying.");
    } finally {
      setLoading(true);setRevision(n=>n+1);onChanged();setBusy(false);lock.current=false;
    }
  }
  return <><section className="panel">
    <h2 ref={reviewFocus.fallback} tabIndex={-1}>Task history</h2>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();filter({...filters,search});}}>
      <label>Campaign name or ID<input value={search} maxLength={100} disabled={busy} onChange={e=>setSearch(e.target.value)}/></label>
      <label>Kind<select value={filters.kind} disabled={busy} onChange={e=>filter({...filters,kind:e.target.value as TaskFilters["kind"]})}>
        <option value="all">All kinds</option><option value="transcribe">Transcription</option><option value="render">Rendering</option></select></label>
      <label>State<select value={filters.state} disabled={busy} onChange={e=>filter({...filters,state:e.target.value as TaskFilters["state"]})}>
        <option value="all">All states</option>{taskStates.map(s=><option key={s} value={s}>{s.replaceAll("_"," ")}</option>)}</select></label>
      <button type="submit" disabled={busy}>Search</button>
    </form>
    <p role="status">{notice}</p>
    {confirm && <div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Media task confirmation" className="inline-review-focus"><div className="campaign"><h3>{confirm.action==="cancel"?"Cancel queued task?":"Retry transcription?"}</h3>
      <p>{confirm.task.campaign_name} · {confirm.task.id}</p>
      <p>Only the stored queue state changes. This does not stop a running process, delete files, or start a worker.</p>
      <div className="toolbar"><button disabled={busy||loading} onClick={()=>void apply()}>Confirm</button>
        <button disabled={busy} onClick={()=>setConfirm(null)}>Back</button></div></div></div>}
    {loading?<p role="status">Loading tasks…</p>:!result?<p role="status">Task history unavailable.</p>:<>
      <p>{result.total} matching tasks · Page {result.page+1} of {Math.max(1,Math.ceil(result.total/25))}</p>
      <div className="toolbar"><button disabled={busy||result.page===0} onClick={()=>navigate(result.page-1)}>Previous</button>
        <button disabled={busy||result.page>=40000||(result.page+1)*25>=result.total} onClick={()=>navigate(result.page+1)}>Next</button></div>
      {result.tasks.length===0?<p role="status">No matching tasks.</p>:<div className="table-wrap" tabIndex={0} role="region" aria-label="Media task history (scrollable)"><table><caption>Media task history</caption>
        <thead><tr><th scope="col">Campaign / Task</th><th scope="col">Kind</th><th scope="col">State</th><th scope="col">Attempts</th><th scope="col">Priority</th><th scope="col">Created</th><th scope="col">Action</th></tr></thead>
        <tbody>{result.tasks.map(t=><tr key={t.id}>
          <td>{t.campaign_name}<details><summary>Task ID / result</summary><code>{t.id}</code><p>Campaign ID: <code>{t.campaign_id}</code></p><p>{t.has_result?"Result recorded":"No result recorded"}</p></details></td>
          <td>{t.kind==="transcribe"?"Transcription":"Rendering"}</td><td>{t.state.replaceAll("_"," ")}</td>
          <td>{t.attempts}/3</td><td>{t.priority}</td><td>{new Date(t.created_at*1000).toLocaleString()}</td>
          <td>{t.state==="queued"?<button disabled={busy||!!confirm} onClick={e=>{reviewFocus.remember(e.currentTarget);setConfirm({task:t,action:"cancel"});}}>Cancel</button>:
            t.state==="failed"&&t.kind==="transcribe"&&t.attempts<3?<button disabled={busy||!!confirm} onClick={e=>{reviewFocus.remember(e.currentTarget);setConfirm({task:t,action:"retry"});}}>Retry</button>:
            t.state==="review_required"?"CLI review required":"—"}</td>
        </tr>)}</tbody></table></div>}
    </>}
    <p>Stored history only. Interrupted workers may remain running until explicitly recovered using the CLI.</p>
  </section><QueueInspectionPanel refresh={refresh+revision}/><LongRunHistoryPanel refresh={refresh+revision}/></>;
}
