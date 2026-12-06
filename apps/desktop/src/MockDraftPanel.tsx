import {useState,useRef,useId} from "react";
import {DraftCompatibilityPanel} from "./DraftCompatibilityPanel";
import {ExportCompatibilityPanel} from "./ExportCompatibilityPanel";
import {ReservationPanel} from "./ReservationPanel";
import type {ReservationController} from "./useReservationSession";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,reviewSelection} from "./campaignReviewSelection";
import {readMockDraftPreview,readDraftInventory,type MockDraftPreview} from "./backend";
import {selectedDraft,matchesDraftIdentity,matchesCalendarDraft,type CalendarDraftTarget,type DraftInventory} from "./draftInventoryContract";

type DraftProps=({source:CampaignReviewSource;pinned?:never}|{source?:never;pinned:CalendarDraftTarget})&{reservation?:ReservationController};
export function MockDraftPanel({source,pinned,reservation}:DraftProps){
  const [campaign,setCampaign]=useState(pinned?.campaign_id??"");
  const [draft,setDraft]=useState(pinned?.id??"");
  const [inventory,setInventory]=useState<DraftInventory|null>(null);
  const [manual,setManual]=useState(false);
  const [busy,setBusy]=useState(false);
  const [browsing,setBrowsing]=useState(false);
  const [inventoryError,setInventoryError]=useState("");
  const [storedResult,setResult]=useState<MockDraftPreview|null>(null);
  const [error,setError]=useState("");
  const lock=useRef(false),hint=useId(),heading=useRef<HTMLHeadingElement>(null);
  const blocked=busy||browsing;
  const campaignValid=!!source&&campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const selected=selectedDraft(inventory,campaign,draft);
  const valid=pinned?matchesCalendarDraft(pinned,{campaign_id:campaign,id:draft,platform:pinned.platform}):!!source&&validScopedReviewTarget(source.status,source.loading,campaign,draft)&&(manual||selected!==null);
  const result=valid&&storedResult?.draft.campaign_id===campaign&&storedResult.draft.id===draft?storedResult:null;
  const clear=()=>{setResult(null);setError("");};
  function clearSelection(){setDraft("");setInventory(null);setInventoryError("");clear();}
  async function browse(page:number){
    if(lock.current||pinned||!campaignValid||manual)return;
    lock.current=true;heading.current?.focus();setBrowsing(true);clearSelection();
    try{setInventory(await readDraftInventory(campaign,page));}
    catch{setInventoryError("Draft inventory unavailable. Retry or explicitly enter an exact draft ID.");}
    finally{lock.current=false;setBrowsing(false);}
  }
  async function check(){
    if(lock.current||!valid)return;
    lock.current=true;heading.current?.focus();setBusy(true);clear();
    try{
      const value=await readMockDraftPreview(campaign,draft);
      if(pinned&&!matchesCalendarDraft(pinned,value.draft)){setError("Calendar draft identity changed. Close this preview and reload calendar records.");return;}
      if(!pinned&&!manual&&(!selected||!matchesDraftIdentity(selected,value.draft))){
        clearSelection();setInventoryError("Draft record changed. Reload the inventory before previewing.");return;
      }
      setResult(value);
    }
    catch{setError("Preview unavailable. Check the stored draft identifiers and local state.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel"><h2 ref={heading} tabIndex={-1}>Offline publication draft preview</h2>
    <p>Create drafts in Publishing or using the local CLI, then explicitly inspect a stored draft here. No media is uploaded. Local processing eligibility is not publication permission.</p>
    <form className="campaign-editor" aria-busy={blocked} onSubmit={e=>{e.preventDefault();void check();}}>
      {pinned?<><p>Calendar campaign: <code>{campaign}</code></p><p>Selected draft: <code>{draft}</code> · {pinned.platform}</p><p>Recorded reservation identity only. No posting or retry authorization.</p></>:source&&<>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{setCampaign(id);clearSelection();}}/>
      <label><input type="checkbox" checked={manual} disabled={blocked} onChange={e=>{setManual(e.target.checked);clearSelection();}}/>Enter exact draft ID manually</label>
      {manual?<label>Draft ID<input required value={draft} maxLength={32} disabled={blocked} aria-describedby={hint} onChange={e=>{setDraft(e.target.value);clear();}}/></label>:<>
        <button type="button" disabled={blocked||!campaignValid} onClick={()=>void browse(inventory?.page??0)}>{browsing?"Loading drafts…":inventory?"Refresh draft inventory":"Load recorded drafts"}</button>
        <p role="status">{browsing?"Loading recorded draft identities…":inventoryError||(inventory?inventory.total+" recorded drafts — page "+(inventory.page+1)+" of "+Math.max(1,Math.ceil(inventory.total/25)):"")}</p>
        {campaignValid&&inventory&&<><div className="toolbar" role="group" aria-label="Draft pagination">
          <button type="button" disabled={blocked||inventory.page===0} onClick={()=>void browse(inventory.page-1)}>Previous drafts</button>
          <button type="button" disabled={blocked||inventory.page>=39||(inventory.page+1)*25>=inventory.total} onClick={()=>void browse(inventory.page+1)}>Next drafts</button>
        </div><label>Recorded draft<select required disabled={blocked||!inventory.items.length} value={selected?.id??""} aria-describedby={hint} onChange={e=>{setDraft(e.target.value);clear();}}>
          <option value="">Select a draft</option>
          {inventory.items.map(item=><option key={item.id} value={item.id}>{item.platform} — {new Date(item.created_at*1000).toISOString()} — {item.id}</option>)}
        </select></label></>}
        {campaignValid&&selected&&<p>Selected clip: <code>{selected.clip_id}</code>. Fixture account: <code>{selected.account_id}</code>.</p>}
        <p>Inventory records are not eligibility, integrity or account readiness checks. Changing pages clears the selection.</p>
      </>}
      </>}
      <p id={hint}>{valid?"Selection ready for offline preview (not verified).":pinned?"Reload the calendar selection.":manual?"Select a campaign and enter its exact 32-character lowercase hexadecimal draft ID.":"Select a campaign, load recorded drafts and choose a draft."}</p>
      <button type="submit" disabled={blocked||!valid}>{busy?"Checking…":"Run offline preview"}</button>
    </form>
    <p role="status">{busy?"Checking local draft records…":error||(result?"Offline preview loaded.":"")}</p>
    {result&&<article className="campaign"><h3>{result.draft.metadata.title}</h3><p>Campaign ID: <code>{result.draft.campaign_id}</code></p><p>Draft ID: <code>{result.draft.id}</code></p><p>{result.draft.metadata.description}</p>
      <p>Platform fixture: {result.draft.platform}</p><p>{result.mock_ready?"Local mock checks passed at preview time":"Mock review required at preview time"}</p>
      {result.reasons.map(r=><p key={r}>{r.replaceAll("_"," ")}</p>)}
      <p>Publication permission not verified. Live publishing disabled.</p></article>}
    {result&&reservation&&!pinned&&<ReservationPanel key={"reservation:"+result.draft.campaign_id+":"+result.draft.id+":"+result.draft.payload_sha256} draft={result.draft} controller={reservation} ready={result.mock_ready}/>}
    {result&&<DraftCompatibilityPanel key={"metadata:"+result.draft.campaign_id+":"+result.draft.id+":"+result.draft.payload_sha256} draft={result.draft}/>}
    {result&&<ExportCompatibilityPanel key={"export:"+result.draft.campaign_id+":"+result.draft.id+":"+result.draft.payload_sha256} draft={result.draft}/>}

  </section>;
}
