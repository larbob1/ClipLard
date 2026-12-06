import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readExportInventory,readMockAccounts,prepareMockDraft} from "./backend";
import {selectedExport,makeDraftSelection,draftMetadataLimits,sameDraftSelection,draftConfirmationReady,type ExportInventory,type DraftSelection,type DraftPlan} from "./draftCreateContract";
import type {AccountSnapshot} from "./mockAccountContract";
import {useInlineFocus} from "./useInlineFocus";
import {MockDraftPanel} from "./MockDraftPanel";
import type {DraftCreationController} from "./useDraftCreationSession";

export function DraftCreatePanel({source,creation}:{source:CampaignReviewSource;creation:DraftCreationController}){
  const [campaign,setCampaign]=useState("");
  const [inventory,setInventory]=useState<ExportInventory|null>(null);
  const [clipId,setClipId]=useState("");
  const [accounts,setAccounts]=useState<AccountSnapshot|null>(null);
  const [accountId,setAccountId]=useState("");
  const [title,setTitle]=useState("");
  const [description,setDescription]=useState("");
  const [busy,setBusy]=useState<"exports"|"accounts"|"prepare"|"create"|null>(null);
  const [prepared,setPrepared]=useState<{selection:DraftSelection;plan:DraftPlan}|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const session=creation.state;
  const receipt=session.state==="saved"?session:null;
  const uncertain=session.state==="uncertain"?session:null;
  const pending=session.state==="pending"?session:null;
  const recovery=creation.recovery;
  const recoveryBusy=recovery.state==="checking";
  const recovered=uncertain&&recovery.state==="observed"&&recovery.owner===session?recovery.result:null;
  const [recoveryInspect,setRecoveryInspect]=useState(false);
  const [recoveryAcknowledged,setRecoveryAcknowledged]=useState(false);
  const [notice,setNotice]=useState("");
  const [inspect,setInspect]=useState(false);
  const lock=useRef(false),hint=useId();
  const campaignValid=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const clip=selectedExport(inventory,campaign,clipId);
  const account=accounts?.accounts.find(a=>a.id===accountId)??null;
  const limits=account?draftMetadataLimits(account.platform):null;
  const selection=campaignValid&&clip&&account?makeDraftSelection(campaign,clip,account,{title,description}):null;
  const plan=prepared&&sameDraftSelection(selection,prepared.selection)?prepared.plan:null;
  const focus=useInlineFocus(plan!==null&&session.state==="idle");
  const editingBlocked=busy!==null||session.state!=="idle";
  const canConfirm=creation.writeAvailable&&draftConfirmationReady(selection,prepared?.selection??null,plan,confirmed,editingBlocked);
  function clearPlan(){setPrepared(null);setConfirmed(false);setNotice("");}
  function resetInputs(){setClipId("");setAccountId("");setInventory(null);setAccounts(null);setTitle("");setDescription("");clearPlan();}
  async function loadExports(page:number){
    if(lock.current||editingBlocked||!campaignValid)return;
    lock.current=true;focus.fallback.current?.focus();setBusy("exports");setInventory(null);setClipId("");clearPlan();
    try{setInventory(await readExportInventory(campaign,page));}
    catch{setNotice("Recorded exports unavailable. Refresh and check the local database.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function loadAccounts(){
    if(lock.current||editingBlocked||!campaignValid)return;
    lock.current=true;focus.fallback.current?.focus();setBusy("accounts");setAccounts(null);setAccountId("");clearPlan();
    try{setAccounts(await readMockAccounts());}
    catch{setNotice("Simulated account inventory unavailable. Check Accounts or Settings → Setup diagnostics.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function prepare(){
    if(lock.current||editingBlocked||!selection)return;
    const selected=selection;
    lock.current=true;setBusy("prepare");clearPlan();
    try{setPrepared({selection:selected,plan:await prepareMockDraft(selected)});}
    catch{setNotice("Preparation unavailable or selection changed. Refresh export and fixture account inventories; verify local eligibility and metadata limits.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function create(){
    if(lock.current||!canConfirm||!selection||!plan)return;
    lock.current=true;setBusy("create");setNotice("");setConfirmed(false);
    try{if(!await creation.create(selection,plan,true))setNotice("Journal clearance unavailable. Refresh inventory and prepare again.");}
    finally{setPrepared(null);lock.current=false;setBusy(null);}
  }
  function startAgain(reviewed:boolean){
    if(lock.current||!creation.reset(reviewed))return;
    focus.fallback.current?.focus();setInspect(false);setRecoveryInspect(false);setRecoveryAcknowledged(false);resetInputs();
  }
  return <section className="panel"><h2 ref={focus.fallback} tabIndex={-1}>Create offline mock publication draft</h2>
    <p>Choose an existing exported clip and a simulated fixture account. Enter reviewed metadata, prepare, then explicitly confirm saving one immutable local draft. No real account login, posting, scheduling, or new rights.</p>
    <form className="campaign-editor" aria-busy={busy!==null} onSubmit={e=>{e.preventDefault();void prepare();}}>
      <CampaignReviewSelector source={source} value={campaign} busy={editingBlocked} onChange={id=>{setCampaign(id);resetInputs();}}/>
      <button type="button" disabled={editingBlocked||!campaignValid} onClick={()=>void loadExports(inventory?.page??0)}>{busy==="exports"?"Loading exports…":inventory?"Refresh recorded exports":"Load recorded exports"}</button>
      {campaignValid&&inventory&&<>
        <p>{inventory.total}{inventory.truncated?"+ (browsing capped at 10,000)":""} recorded exports · page {inventory.page+1} of {Math.max(1,Math.ceil(inventory.total/25))}.</p>
        <div className="toolbar" role="group" aria-label="Export pagination">
          <button type="button" disabled={editingBlocked||inventory.page===0} onClick={()=>void loadExports(inventory.page-1)}>Previous exports</button>
          <button type="button" disabled={editingBlocked||inventory.page>=399||(inventory.page+1)*25>=inventory.total} onClick={()=>void loadExports(inventory.page+1)}>Next exports</button>
        </div>
        <label>Exported clip<select required disabled={editingBlocked||!inventory.items.length} value={clip?.id??""} onChange={e=>{setClipId(e.target.value);clearPlan();}}>
          <option value="">Select a recorded export</option>
          {inventory.items.map(item=><option key={item.id} value={item.id}>{item.width} × {item.height} · {item.duration_ms/1000}s · {new Date(item.created_at*1000).toISOString()} · {item.id}</option>)}
        </select></label>
        {clip&&<p>Recorded profile: {clip.profile}. Export SHA-256: <code>{clip.output_sha256}</code>. These records are not current media integrity checks.</p>}
      </>}
      <button type="button" disabled={editingBlocked||!campaignValid} onClick={()=>void loadAccounts()}>{busy==="accounts"?"Loading fixtures…":accounts?"Refresh simulated accounts":"Load simulated accounts"}</button>
      {campaignValid&&accounts&&<>
        <p>Recorded account state at {new Date(accounts.as_of*1000).toISOString()}. Readiness must be checked again.</p>
        <label>Simulated fixture account<select required disabled={editingBlocked||!accounts.accounts.some(a=>a.health==="mock_ready")} value={accountId} onChange={e=>{setAccountId(e.target.value);clearPlan();}}>
          <option value="">Select a fixture account</option>
          {accounts.accounts.map(a=><option key={a.id} value={a.id} disabled={a.health!=="mock_ready"}>{a.platform} · {a.id} · revision {a.revision} · {a.health.replaceAll("_"," ")}</option>)}
        </select></label>
        {!accounts.accounts.some(a=>a.health==="mock_ready")&&<p>No recorded ready fixture accounts. Manage simulated fixtures in Accounts and refresh.</p>}
      </>}
      {limits&&<>
        <label>Reviewed title ({Array.from(title).length}/{limits.title} characters)<input required disabled={editingBlocked} value={title} maxLength={limits.title*2} onChange={e=>{setTitle(e.target.value);clearPlan();}}/></label>
        <label>Reviewed description ({Array.from(description).length}/{limits.description} characters)<textarea rows={5} disabled={editingBlocked} value={description} maxLength={limits.description*2} onChange={e=>{setDescription(e.target.value);clearPlan();}}/></label>
        <p>Fixture limits only. Review wording and reuse authorization independently; saving does not verify semantic accuracy or publication permission.</p>
      </>}
      <p id={hint}>{selection?"Exact recorded selection and metadata ready for preparation.":"Select a campaign, recorded export, ready simulated fixture and valid metadata within fixture and encoded-size limits."}</p>
      <button type="submit" disabled={editingBlocked||!selection} aria-describedby={hint} onClick={e=>focus.remember(e.currentTarget)}>{busy==="prepare"?"Preparing…":"Prepare read-only draft plan"}</button>
    </form>
    <p role="status">{busy==="exports"?"Reading recorded exports…":busy==="accounts"?"Reading simulated account records…":busy==="prepare"?"Checking local source and export provenance…":(busy==="create"||pending)?"Confirming exact local draft creation…":uncertain?"Creation result unverified; review stored records before another attempt.":notice||(receipt?"Local mock draft creation verified.":plan?"Read-only preparation completed.":"")}</p>
    {plan&&selection&&session.state==="idle"&&<div ref={focus.region} tabIndex={-1} role="group" aria-label="Exact mock draft confirmation" className="inline-review-focus"><div className="campaign">
      <h3>Review prepared local draft</h3>
      <p>Campaign: <code>{selection.campaign_id}</code> · Export: <code>{selection.clip_id}</code></p>
      <p>Simulated {selection.platform} account: <code>{selection.account_id}</code> · revision {selection.account_revision}</p>
      <p><strong>Title:</strong> {selection.metadata.title}</p><p><strong>Description:</strong> {selection.metadata.description||"Empty"}</p>
      <p>Plan SHA-256: <code>{plan.plan_sha256}</code></p>
      <p>Local checks passed at preparation time. Confirmation repeats the checks; nothing has been written yet.</p>
      <label><input type="checkbox" checked={confirmed} disabled={editingBlocked} onChange={e=>setConfirmed(e.target.checked)}/>I reviewed this exact selection and confirm saving one local simulated draft.</label>
      <div className="toolbar"><button type="button" disabled={!canConfirm} onClick={()=>void create()}>Confirm local mock draft creation</button><button type="button" disabled={editingBlocked} onClick={clearPlan}>Cancel preparation</button></div>
    </div></div>}
    {!creation.writeAvailable&&session.state==="idle"&&<p>Refresh Persistent write recovery and review any unresolved draft intent before confirming.</p>}
    {session.state!=="idle"&&<div className="campaign"><h3>{pending?"Pending local creation":uncertain?"Unverified creation result":"Saved local mock draft"}</h3>
      <p>Campaign: <code>{session.reference.campaign_id}</code> · Export: <code>{session.reference.clip_id}</code></p>
      <p>Simulated {session.reference.platform} fixture: <code>{session.reference.account_id}</code> · revision {session.reference.account_revision}</p>
      <p>Metadata SHA-256: <code>{session.reference.metadata_sha256}</code></p>
      <p>Prepared export provenance SHA-256: <code>{session.reference.export_provenance_sha256}</code></p>
      <p>Plan SHA-256: <code>{session.reference.plan_sha256}</code></p>
      <p>This record survives workspace navigation and refresh during the current app session only; it is not a persistent recovery journal.</p>
      {pending&&<p>Do not submit another creation while this request is pending.</p>}
      {!pending&&<p>Session reset does not clear the persistent journal. Refresh its inventory, review and explicitly acknowledge any unresolved draft intent, then refresh again.</p>}
      {uncertain&&<>
        <p>Inspect the exact recorded draft pair before resetting this session. The separate draft inventory is supplementary. Recovery does not establish which request created a row, current readiness or publication permission. Absence or an unavailable result does not prove the write failed.</p>
        <button type="button" disabled={busy!==null||recoveryBusy} onClick={()=>{setRecoveryInspect(false);setRecoveryAcknowledged(false);void creation.checkRecovery();}}>{recoveryBusy?"Looking up recorded draft…":"Check exact recorded draft pair"}</button>
        <p role="status">{recoveryBusy?"Reading stored draft identity and payload integrity…":recovery.state==="unavailable"?"Recovery unavailable. Retry only the read-only inspection; this session remains protected.":recovered?.state==="matching"?"A matching recorded draft exists; creation attempt not verified.":recovered?.state==="conflicting"?"A different valid draft exists for this pair.":recovered?.state==="absent"?"No corresponding row observed in this snapshot; not proof of failure.":""}</p>
        {recovered?.record&&<div className="campaign">
          <p>Recorded draft: <code>{recovered.record.id}</code> · {recovered.record.platform} · {new Date(recovered.record.created_at*1000).toISOString()}</p>
          <p>Recorded metadata SHA-256: <code>{recovered.record.payload_sha256}</code></p>
          <p>Recorded provenance SHA-256: <code>{recovered.record.export_provenance_sha256}</code></p>
          <button type="button" onClick={()=>setRecoveryInspect(v=>!v)}>{recoveryInspect?"Close recorded draft inspection":"Inspect recorded draft"}</button>
          {recoveryInspect&&<MockDraftPanel key={recovered.record.id} pinned={{campaign_id:uncertain.reference.campaign_id,id:recovered.record.id,platform:recovered.record.platform}}/>}
        </div>}
        <label><input type="checkbox" checked={recoveryAcknowledged} disabled={recoveryBusy||busy!==null||!recovered} onChange={e=>setRecoveryAcknowledged(e.target.checked)}/>I reviewed the recorded state and understand that recovery does not verify the creation attempt.</label>
        <button type="button" disabled={busy!==null||recoveryBusy||!recovered||!recoveryAcknowledged} onClick={()=>startAgain(true)}>Acknowledge and reset selection</button>
        <p>No automatic retry. The backend rejects duplicate export/account pairs.</p>
      </>}
      {receipt&&<><p>Draft ID: <code>{receipt.draft_id}</code>. No publication or reservation.</p>
        <div className="toolbar"><button type="button" onClick={()=>setInspect(v=>!v)}>{inspect?"Close saved draft inspection":"Inspect saved draft"}</button><button type="button" disabled={busy!==null} onClick={()=>startAgain(false)}>Start another draft</button></div>
        {inspect&&<MockDraftPanel key={receipt.draft_id} pinned={{campaign_id:receipt.reference.campaign_id,id:receipt.draft_id,platform:receipt.reference.platform}}/>}</>}
    </div>}
  </section>;
}
