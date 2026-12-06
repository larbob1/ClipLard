// Recorded mock inventory only; no readiness or permission claims.
export type DraftIdentity={id:string;clip_id:string;account_id:string;platform:"youtube"|"instagram"|"facebook"|"tiktok"|"snapchat";created_at:number};
export type DraftInventory={campaign_id:string;page:number;page_size:25;total:number;items:DraftIdentity[]};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const id=(v:unknown):v is string=>typeof v==="string"&&v.length===32&&/^[0-9a-f]+$/.test(v);
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const platform=(v:unknown):v is DraftIdentity["platform"]=>v==="youtube"||v==="instagram"||v==="facebook"||v==="tiktok"||v==="snapchat";
export function validDraftInventorySelection(campaign:string,page:number):boolean{return id(campaign)&&integer(page,0,39);}
export function parseDraftInventory(v:unknown,campaign:string,requested:number):DraftInventory{
  const flags=["payload_integrity_checked","local_eligibility_checked","account_readiness_checked","publication_permission_verified","publishing_enabled"];
  if(!validDraftInventorySelection(campaign,requested)||!object(v)||!exact(v,["schema_version","campaign_id","page","page_size","total","items","read_only","simulated",...flags])||
    v.schema_version!==1||v.campaign_id!==campaign||v.page_size!==25||!integer(v.total,0,1000)||
    !integer(v.page,0,39)||v.page!==Math.min(requested,Math.max(0,Math.ceil(v.total/25)-1))||
    !Array.isArray(v.items)||v.items.length!==Math.min(25,Math.max(0,v.total-v.page*25))||
    v.read_only!==true||v.simulated!==true||!flags.every(k=>v[k]===false))throw Error("Invalid recorded draft inventory");
  const items:DraftIdentity[]=[];
  const seen=new Set<string>();
  for(const item of v.items){
    if(!object(item)||!exact(item,["id","clip_id","account_id","platform","created_at"])||!id(item.id)||!id(item.clip_id)||
      !id(item.account_id)||!platform(item.platform)||!integer(item.created_at,0,4102444800)||seen.has(item.id))throw Error("Invalid draft record");
    const prior=items[items.length-1];
    if(prior&&(prior.created_at<item.created_at||prior.created_at===item.created_at&&prior.id>=item.id))throw Error("Invalid draft ordering");
    seen.add(item.id);
    items.push({id:item.id,clip_id:item.clip_id,account_id:item.account_id,platform:item.platform,created_at:item.created_at});
  }
  return {campaign_id:campaign,page:v.page,page_size:25,total:v.total,items};
}
export function selectedDraft(page:DraftInventory|null,campaign:string,draft:string):DraftIdentity|null{
  return page?.campaign_id===campaign?page.items.find(item=>item.id===draft)??null:null;
}
export function matchesDraftIdentity(expected:DraftIdentity,actual:DraftIdentity):boolean{
  return expected.id===actual.id&&expected.clip_id===actual.clip_id&&expected.account_id===actual.account_id&&expected.platform===actual.platform&&expected.created_at===actual.created_at;
}

export type CalendarDraftTarget={campaign_id:string;id:string;platform:DraftIdentity["platform"]};
export function selectCalendarDraft(campaign:string,items:readonly {draft_id:string|null;state:string;platform?:unknown}[],draft:string):CalendarDraftTarget|null{
  if(!id(campaign)||!id(draft))return null;
  const matches=items.filter(item=>item.draft_id===draft);
  if(matches.length!==1)return null;
  const item=matches[0];
  if(item.state==="invalid_record"||!platform(item.platform))return null;
  return {campaign_id:campaign,id:draft,platform:item.platform};
}
export function matchesCalendarDraft(expected:CalendarDraftTarget,actual:{campaign_id:string;id:string;platform:string}):boolean{
  return expected.campaign_id===actual.campaign_id&&expected.id===actual.id&&expected.platform===actual.platform;
}
