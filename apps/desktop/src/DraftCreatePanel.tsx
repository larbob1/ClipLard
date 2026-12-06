import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readExportInventory,readMockAccounts,prepareMockDraft,createMockDraft} from "./backend";
import {selectedExport,makeDraftSelection,draftMetadataLimits,sameDraftSelection,draftConfirmationReady,type ExportInventory,type DraftSelection,type DraftPlan,type DraftCreated} from "./draftCreateContract";
import type {AccountSnapshot} from "./mockAccountContract";
import {useInlineFocus} from "./useInlineFocus";
import {MockDraftPanel} from "./MockDraftPanel";

export function DraftCreatePanel({source}:{source:CampaignReviewSource}){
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
  const [receipt,setReceipt]=useState<DraftCreated|null>(null);
  const [uncertain,setUncertain]=useState(false);
  const [notice,setNotice]=useState("");
  const [inspect,setInspect]=useState(false);
  const lock=useRef(false),hint=useId();
  const campaignValid=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const clip=selectedExport(inventory,campaign,clipId);
  const account=accounts?.accounts.find(a=>a.id===accountId)??null;
  const limits=account?draftMetadataLimits(account.platform):null;
  const selection=campaignValid&&clip&&account?makeDraftSelection(campaign,clip,account,{title,description}):null;
  const plan=prepared&&sameDraftSelection(selection,prepared.selection)?prepared.plan:null;
  const focus=useInlineFocus(plan!==null);
  const editingBlocked=busy!==null||uncertain||receipt!==null;
  const canConfirm=draftConfirmationReady(selection,prepared?.selection??null,plan,confirmed,editingBlocked);
  function clearPlan(){setPrepared(null);setConfirmed(false);setNotice("");}
  function resetInputs(){setClipId("");setAccountId("");setInventory(null);setAccounts(null);setTitle("");setDescription("");clearPlan();}
  async function loadExports(page:number){
    if(lock.current||editingBlocked||!campaignValid)return;
    lock.current=true;setBusy("exports");setInventory(null);setClipId("");clearPlan();
    try{setInventory(await readExportInventory(campaign,page));}
    catch{setNotice("Recorded exports unavailable. Refresh and check the local database.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function loadAccounts(){
    if(lock.current||editingBlocked||!campaignValid)return;
    lock.current=true;setBusy("accounts");setAccounts(null);setAccountId("");clearPlan();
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
    try{setReceipt(await createMockDraft(selection,plan,true));}
    catch{setUncertain(true);setNotice("Creation result could not be verified. A local draft may already exist. Inspect the separate draft inventory for this campaign and export/account pair before starting another preparation. Do not automatically retry.");}
    finally{setPrepared(null);lock.current=false;setBusy(null);}
  }
  function startAgain(){
    if(lock.current)return;
    setReceipt(null);setInspect(false);setUncertain(false);resetInputs();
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
    <p role="status">{busy==="exports"?"Reading recorded exports…":busy==="accounts"?"Reading simulated account records…":busy==="prepare"?"Checking local source and export provenance…":busy==="create"?"Confirming exact local draft creation…":notice||(receipt?"Local mock draft creation verified.":plan?"Read-only preparation completed.":"")}</p>
    {plan&&selection&&<div ref={focus.region} tabIndex={-1} role="group" aria-label="Exact mock draft confirmation" className="inline-review-focus"><div className="campaign">
      <h3>Review prepared local draft</h3>
      <p>Campaign: <code>{selection.campaign_id}</code> · Export: <code>{selection.clip_id}</code></p>
      <p>Simulated {selection.platform} account: <code>{selection.account_id}</code> · revision {selection.account_revision}</p>
      <p><strong>Title:</strong> {selection.metadata.title}</p><p><strong>Description:</strong> {selection.metadata.description||"Empty"}</p>
      <p>Plan SHA-256: <code>{plan.plan_sha256}</code></p>
      <p>Local checks passed at preparation time. Confirmation repeats the checks; nothing has been written yet.</p>
      <label><input type="checkbox" checked={confirmed} disabled={editingBlocked} onChange={e=>setConfirmed(e.target.checked)}/>I reviewed this exact selection and confirm saving one local simulated draft.</label>
      <div className="toolbar"><button type="button" disabled={!canConfirm} onClick={()=>void create()}>Confirm local mock draft creation</button><button type="button" disabled={editingBlocked} onClick={clearPlan}>Cancel preparation</button></div>
    </div></div>}
    {uncertain&&<div className="campaign"><h3>Unverified creation result</h3><p>Review the separate draft inventory below. A refresh or navigation is not evidence that the write failed. The backend rejects duplicate export/account pairs.</p><button type="button" disabled={busy!==null} onClick={startAgain}>I reviewed recorded drafts — reset selection</button></div>}
    {receipt&&<div className="campaign"><h3>Saved local mock draft</h3><p>Draft ID: <code>{receipt.draft.id}</code></p><p>Title: {receipt.draft.metadata.title}. No publication or reservation.</p>
      <div className="toolbar"><button type="button" onClick={()=>setInspect(v=>!v)}>{inspect?"Close saved draft inspection":"Inspect saved draft"}</button><button type="button" onClick={startAgain}>Start another draft</button></div>
      {inspect&&<MockDraftPanel key={receipt.draft.id} pinned={{campaign_id:receipt.draft.campaign_id,id:receipt.draft.id,platform:receipt.draft.platform}}/>}
    </div>}
  </section>;
}
