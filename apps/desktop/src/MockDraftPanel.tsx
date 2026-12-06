import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget} from "./campaignReviewSelection";
import {readMockDraftPreview,type MockDraftPreview} from "./backend";

export function MockDraftPanel({source}:{source:CampaignReviewSource}){
  const [campaign,setCampaign]=useState("");
  const [draft,setDraft]=useState("");
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState<MockDraftPreview|null>(null);
  const [error,setError]=useState("");
  const lock=useRef(false),hint=useId();
  const valid=validScopedReviewTarget(source.status,source.loading,campaign,draft);
  const clear=()=>{setResult(null);setError("");};
  async function check(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readMockDraftPreview(campaign,draft));}
    catch{setError("Preview unavailable. Check the stored draft identifiers and local state.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel"><h2>Offline publication draft preview</h2>
    <p>Create drafts using the local CLI, then explicitly inspect a stored draft here. No media is uploaded. Local processing eligibility is not publication permission.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void check();}}>
      <CampaignReviewSelector source={source} value={campaign} busy={busy} onChange={id=>{setCampaign(id);setDraft("");clear();}}/>
      <label>Draft ID<input required value={draft} maxLength={32} disabled={busy} aria-describedby={hint} onChange={e=>{setDraft(e.target.value);clear();}}/></label>
      <p id={hint}>{valid?"Selection ready for offline preview.":"Select a campaign and enter its exact 32-character lowercase hexadecimal draft ID."}</p>
      <button type="submit" disabled={busy||!valid}>{busy?"Checking…":"Run offline preview"}</button>
    </form>
    <p role="status">{busy?"Checking local draft records…":error||(result?"Offline preview loaded.":"")}</p>
    {result&&<article className="campaign"><h3>{result.draft.metadata.title}</h3><p>Campaign ID: <code>{result.draft.campaign_id}</code></p><p>Draft ID: <code>{result.draft.id}</code></p><p>{result.draft.metadata.description}</p>
      <p>Platform fixture: {result.draft.platform}</p><p>{result.mock_ready?"Local mock checks passed":"Mock review required"}</p>
      {result.reasons.map(r=><p key={r}>{r.replaceAll("_"," ")}</p>)}
      <p>Publication permission not verified. Live publishing disabled.</p></article>}
  </section>;
}
