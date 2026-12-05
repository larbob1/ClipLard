import {useState} from "react";
import {readMockDraftPreview,type MockDraftPreview} from "./backend";

export function MockDraftPanel(){
  const [campaign,setCampaign]=useState("");
  const [draft,setDraft]=useState("");
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState<MockDraftPreview|null>(null);
  const [error,setError]=useState("");
  async function check(){
    if(busy)return;
    setBusy(true);setResult(null);setError("");
    try{setResult(await readMockDraftPreview(campaign,draft));}
    catch{setError("Preview unavailable. Check the stored draft identifiers and local state.");}
    finally{setBusy(false);}
  }
  return <section className="panel"><h2>Offline publication draft preview</h2>
    <p>Create drafts using the local CLI, then explicitly inspect a stored draft here. No media is uploaded. Local processing eligibility is not publication permission.</p>
    <form className="campaign-editor" onSubmit={e=>{e.preventDefault();void check();}}>
      <label>Campaign ID<input value={campaign} maxLength={32} disabled={busy} onChange={e=>{setCampaign(e.target.value);setResult(null);}}/></label>
      <label>Draft ID<input value={draft} maxLength={32} disabled={busy} onChange={e=>{setDraft(e.target.value);setResult(null);}}/></label>
      <button disabled={busy||!(/^[0-9a-f]{32}$/.test(campaign)&&/^[0-9a-f]{32}$/.test(draft))}>{busy?"Checking…":"Run offline preview"}</button>
    </form>
    {error&&<p role="status">{error}</p>}
    {result&&<article className="campaign"><h3>{result.draft.metadata.title}</h3><p>{result.draft.metadata.description}</p>
      <p>Platform fixture: {result.draft.platform}</p><p>{result.mock_ready?"Local mock checks passed":"Mock review required"}</p>
      {result.reasons.map(r=><p key={r}>{r.replaceAll("_"," ")}</p>)}
      <p>Publication permission not verified. Live publishing disabled.</p></article>}
  </section>;
}
