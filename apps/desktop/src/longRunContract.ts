// Read-only history response; not a permission, runtime or launch decision.
export interface LongRunHistoryItem {
  id:string; simulated:boolean; device:"cpu"|"cuda"; config_sha256:string; created_at:number;
  total_ms:number; window_count:number; window_counts:{queued:number;running:number;completed:number;failed:number};
  completed_core_ms:number; complete:boolean;
}
export interface LongRunHistory {
  schema_version:1; campaign_id:string; campaign_paused:boolean; page:number; page_size:25; total:number;
  items:LongRunHistoryItem[]; read_only:true; payload_integrity_verified:false; permission_verified:false;
  duration_verified:false; runtime_verified:false; launch_authorized:false; publishing_enabled:false;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const count=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
const id=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{32}$/.test(v)&&v.length===32;
const digest=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{64}$/.test(v)&&v.length===64;
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function parseLongRunHistory(v:unknown,campaignId:string,page:number):LongRunHistory {
  if(!id(campaignId)||!count(page)||page>40000)throw new Error("Invalid long run history selection");
  if(!object(v)||!exact(v,["schema_version","campaign_id","campaign_paused","page","page_size","total","items","read_only",
    "payload_integrity_verified","permission_verified","duration_verified","runtime_verified","launch_authorized","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaignId||typeof v.campaign_paused!=="boolean"||!count(v.page)||v.page_size!==25||!count(v.total)||
    v.page!==Math.min(page,Math.max(0,Math.floor((v.total-1)/25)))||v.read_only!==true||v.payload_integrity_verified!==false||
    v.permission_verified!==false||v.duration_verified!==false||v.runtime_verified!==false||v.launch_authorized!==false||v.publishing_enabled!==false||
    !Array.isArray(v.items)||v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25)))throw new Error("Invalid long run history response");
  const ids=new Set<string>();
  let previous:LongRunHistoryItem|undefined;
  for(const item of v.items){
    if(!object(item)||!exact(item,["id","simulated","device","config_sha256","created_at","total_ms","window_count","window_counts","completed_core_ms","complete"])||
      !id(item.id)||ids.has(item.id)||typeof item.simulated!=="boolean"||!(item.device==="cpu"||item.device==="cuda")||!digest(item.config_sha256)||
      !count(item.created_at)||!count(item.total_ms)||item.total_ms<1||item.total_ms>7200000||!count(item.window_count)||item.window_count<1||item.window_count>256||
      item.window_count<Math.ceil(item.total_ms/600000)||item.window_count>Math.ceil(item.total_ms/1000)||!count(item.completed_core_ms)||
      item.completed_core_ms>item.total_ms||typeof item.complete!=="boolean"||!object(item.window_counts)||!exact(item.window_counts,["queued","running","completed","failed"]))throw new Error("Invalid long run history item");
    const {queued,running,completed,failed}=item.window_counts;
    if(!count(queued)||!count(running)||!count(completed)||!count(failed)||running>1||queued>256||completed>256||failed>256||
      queued+running+completed+failed!==item.window_count||item.complete!==(completed===item.window_count)||
      item.complete!==(item.completed_core_ms===item.total_ms)||(completed===0)!==(item.completed_core_ms===0)||
      item.completed_core_ms<completed||item.completed_core_ms>completed*600000||item.total_ms-item.completed_core_ms<item.window_count-completed||
      (previous!==undefined&&(item.created_at>previous.created_at||(item.created_at===previous.created_at&&item.id<=previous.id))))throw new Error("Invalid long run history consistency");
    ids.add(item.id);
    previous=item as unknown as LongRunHistoryItem;
  }
  return v as unknown as LongRunHistory;
}
