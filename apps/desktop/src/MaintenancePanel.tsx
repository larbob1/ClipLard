import {useState,useRef,useId} from "react";
import {readMaintenanceReview,type MaintenanceReview,type MaintenanceMode} from "./backend";
const human=(v:string)=>v.replaceAll("_"," ");
const bytes=(v:number|null)=>v===null?"Unknown":(v/1048576).toFixed(2)+" MiB";
const number=(v:number|null)=>v===null?"Unknown":v.toLocaleString();
export function MaintenancePanel(){
  const [mode,setMode]=useState<MaintenanceMode>("health");
  const [date,setDate]=useState(()=>new Date(Date.now()-30*86400000).toISOString().slice(0,10));
  const [result,setResult]=useState<MaintenanceReview|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  const hint=useId();
  const cutoff=Date.parse(date+"T00:00:00Z")/1000;
  const valid=mode!=="retention"||(Number.isSafeInteger(cutoff)&&cutoff>=0&&cutoff<=4102444800);
  const clear=()=>{setResult(null);setError("");};
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readMaintenanceReview(mode,mode==="retention"?cutoff:null));}
    catch{setError("Diagnostic response unavailable. Check the local installation and try again.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel"><h2>Database maintenance review</h2>
    <p>Local database diagnostics only. No repair, migration, deletion, index changes, or reservation recovery. Results reflect separate point-in-time checks.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={ev=>{ev.preventDefault();void load();}}>
      <label>Diagnostic<select value={mode} disabled={busy} onChange={ev=>{setMode(ev.target.value as MaintenanceMode);clear();}}>
        <option value="health">Database health</option><option value="plans">Fixed query plans</option><option value="retention">Retention review</option>
      </select></label>
      {mode==="retention"&&<label>Review records before UTC date<input type="date" required value={date} disabled={busy} aria-invalid={!valid} aria-describedby={hint} onChange={ev=>{setDate(ev.target.value);clear();}}/></label>}
      <p id={hint}>{mode==="retention"?"All campaigns and global records. Age is not disposal eligibility.":mode==="plans"?"Synthetic query bindings; no execution of the selected data queries.":"Schema inventory, quick check and foreign-key check; not a complete integrity audit."}</p>
      <button disabled={busy||!valid} type="submit">{busy?"Checking…":"Run read-only diagnostic"}</button>
    </form>
    <p role="status">{busy?"Checking local database…":error||(result?"Diagnostic: "+human(result.report.status)+(result.report.reason?" — "+human(result.report.reason):"")+".":"")}</p>
    {result&&<p>Recorded database schema: {number(result.report.database_schema)}. {result.report.status==="incomplete"?"Partial results are not zero or a passing check.":""}</p>}
    {result?.mode==="health"&&<article className="campaign"><h3>Health results</h3><dl>
      <dt>Expected schema</dt><dd>{result.report.expected_database_schema}</dd>
      <dt>Schema inventory</dt><dd>{human(result.report.checks.schema_inventory)}</dd>
      <dt>Quick check</dt><dd>{human(result.report.checks.quick_check)}</dd>
      <dt>Foreign keys</dt><dd>{human(result.report.checks.foreign_keys)}</dd>
      <dt>Recorded execution observations</dt><dd>{human(result.report.checks.execution_observations)}</dd>
      {result.report.observation_audit&&<><dt>Receipts checked</dt><dd>{result.report.observation_audit.checked_observations}</dd>
        <dt>Receipt audit coverage</dt><dd>{human(result.report.observation_audit.status)}</dd></>}
      <dt>Foreign key issues (at least)</dt><dd>{number(result.report.foreign_key_issues_at_least)}</dd>
      <dt>Unexpected schema objects</dt><dd>{number(result.report.unexpected_object_count)}</dd>
      <dt>Logical database size</dt><dd>{bytes(result.report.logical_database_bytes)}</dd>
      <dt>Freelist pages (bytes)</dt><dd>{bytes(result.report.freelist_bytes)}</dd>
      </dl>
      {result.report.missing_expected_tables.length>0&&<p>Missing tables: {result.report.missing_expected_tables.join(", ")}</p>}
      {result.report.missing_expected_indexes.length>0&&<p>Missing indexes: {result.report.missing_expected_indexes.join(", ")}</p>}
      <p>Freelist space is not a reclaimable file-size estimate. If checks fail, review a trusted backup before considering any maintenance. External files are not verified.</p>
    </article>}
    {result?.mode==="plans"&&<article className="campaign"><h3>Representative query plans</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Query plans (scrollable)"><table><caption>Available plan summaries</caption><thead><tr><th scope="col">Query</th><th scope="col">Scans</th><th scope="col">Searches</th><th scope="col">Temporary sorts</th><th scope="col">Known indexes</th></tr></thead><tbody>
        {result.report.plans.map(p=><tr key={p.query}><td>{human(p.query)}</td><td>{p.scan_steps}</td><td>{p.search_steps}</td><td>{p.temporary_sort_steps}</td><td>{p.known_indexes.join(", ")||"None reported"}</td></tr>)}
      </tbody></table></div><p>Plans do not measure latency. A scan does not necessarily imply a full table scan. Review representative workloads before proposing index changes.</p>
    </article>}
    {result?.mode==="retention"&&<article className="campaign"><h3>Retention groups (review only)</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Retention groups (scrollable)"><table><caption>Available record counts</caption><thead><tr><th scope="col">Group</th><th scope="col">Age field</th><th scope="col">Matches</th></tr></thead><tbody>
        {result.report.groups.map(g=><tr key={g.group}><td>{human(g.group)}</td><td>{g.age_field?human(g.age_field):"No age filter"}</td><td>{g.count_exact?"":"At least "}{g.matches_at_least.toLocaleString()}</td></tr>)}
      </tbody></table></div><p>Groups overlap. Task age is creation time, not completion time. Unlinked worker reservations may still be active. Do not delete or recover based on these counts.</p>
    </article>}
  </section>;
}
