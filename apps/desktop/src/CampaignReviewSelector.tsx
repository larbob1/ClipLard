import {useId} from "react";
import {reviewSelection,type CampaignReviewPage} from "./campaignReviewSelection";
export type CampaignReviewSource={status:CampaignReviewPage|null;loading:boolean;onPage:(page:number)=>void};
export function CampaignReviewSelector({source,value,onChange,busy}:{source:CampaignReviewSource;value:string;onChange:(id:string)=>void;busy:boolean}){
  const hint=useId();
  const {status,loading,onPage}=source;
  const state=reviewSelection(status,loading,value);
  return <div className="campaign-editor">
    <label>Campaign<select required value={state.selected} disabled={busy||loading||!status?.campaigns.length}
      aria-describedby={hint} onChange={e=>onChange(e.target.value)}>
      <option value="">Select a campaign</option>
      {!loading&&status?.campaigns.map(c=><option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
    </select></label>
    <p id={hint}>{loading?"Loading campaign records…":!status?"Campaign records unavailable. Refresh status.":
      status.campaign_count===0?"No campaigns registered. Create a campaign in Campaigns.":
      "Campaign page "+(status.page+1)+" of "+Math.ceil(status.campaign_count/status.page_size)+". Changing pages clears review selections."}</p>
    {status&&status.campaign_count>status.page_size&&<div className="toolbar" role="group" aria-label="Campaign list pagination">
      <button type="button" disabled={busy||!state.previous} onClick={()=>onPage(status.page-1)}>Previous campaigns</button>
      <button type="button" disabled={busy||!state.next} onClick={()=>onPage(status.page+1)}>Next campaigns</button>
    </div>}
  </div>;
}
