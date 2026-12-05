export const queueReasons=["campaign_paused","attempt_limit","automatic_campaign_manual","automatic_policy_disabled",
  "render_policy_changed","request_or_policy_invalid","device_mismatch"] as const;
export type QueueKind="all"|"transcribe"|"render";
export type QueueDevice="all"|"cpu"|"cuda";
export interface QueueInspectionItem {
  id:string;kind:"transcribe"|"render";priority:number;attempts:number;automatic:boolean;
  required_device:"cpu"|"cuda"|null;reasons:(typeof queueReasons[number])[];
  status:"blocked"|"eligible_to_check";
}
export interface QueueInspectionPage {
  schema_version:1;campaign_id:string;page:number;page_size:25;total:number;kind:QueueKind;
  device:"cpu"|"cuda"|null;items:QueueInspectionItem[];read_only:true;permission_verified:false;
  resource_admission_verified:false;launch_authorized:false;publishing_enabled:false;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const count=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
const validId=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{32}$/.test(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function parseQueueInspection(v:unknown,campaignId:string,page:number,kind:QueueKind,device:QueueDevice):QueueInspectionPage{
  if(!validId(campaignId)||!count(page)||page>40000||!(kind==="all"||kind==="transcribe"||kind==="render")||
    !(device==="all"||device==="cpu"||device==="cuda"))throw new Error("Invalid queue inspection selection");
  const expectedDevice=device==="all"?null:device;
  if(!object(v)||!exact(v,["schema_version","campaign_id","page","page_size","total","kind","device","items","read_only",
    "permission_verified","resource_admission_verified","launch_authorized","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaignId||v.kind!==kind||v.device!==expectedDevice||
    !count(v.page)||v.page>40000||v.page_size!==25||!count(v.total)||
    v.page!==Math.min(page,Math.max(0,Math.floor((v.total-1)/25)))||
    v.read_only!==true||v.permission_verified!==false||v.resource_admission_verified!==false||
    v.launch_authorized!==false||v.publishing_enabled!==false||!Array.isArray(v.items)||
    v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25)))throw new Error("Invalid queue inspection response");
  const ids=new Set<string>();
  let previousPriority=101,paused:boolean|undefined;
  for(const item of v.items){
    if(!object(item)||!exact(item,["id","kind","priority","attempts","automatic","required_device","reasons","status"])||
      !validId(item.id)||ids.has(item.id)||!(item.kind==="transcribe"||item.kind==="render")||
      (kind!=="all"&&item.kind!==kind)||!count(item.priority)||item.priority>100||item.priority>previousPriority||
      !count(item.attempts)||item.attempts>3||typeof item.automatic!=="boolean"||
      !(item.required_device===null||item.required_device==="cpu"||item.required_device==="cuda")||
      !Array.isArray(item.reasons)||item.reasons.length>queueReasons.length||
      !item.reasons.every(r=>typeof r==="string"&&(queueReasons as readonly string[]).includes(r))||
      new Set(item.reasons).size!==item.reasons.length||
      item.status!==(item.reasons.length?"blocked":"eligible_to_check")||
      item.reasons.includes("attempt_limit")!==(item.attempts===3)||
      item.reasons.includes("device_mismatch")!==(expectedDevice!==null&&item.required_device!==null&&item.required_device!==expectedDevice)||
      item.reasons.includes("request_or_policy_invalid")!==(item.required_device===null)||
      (!item.automatic&&item.reasons.some(r=>r==="automatic_campaign_manual"||r==="automatic_policy_disabled"||r==="render_policy_changed"))||
      (item.kind!=="render"&&item.reasons.includes("render_policy_changed"))||
      (item.reasons.includes("render_policy_changed")&&item.reasons.includes("automatic_policy_disabled")))throw new Error("Invalid queue inspection item");
    const itemPaused=item.reasons.includes("campaign_paused");
    if(paused!==undefined&&paused!==itemPaused)throw new Error("Inconsistent campaign pause status");
    paused=itemPaused;
    previousPriority=item.priority;
    ids.add(item.id);
  }
  return v as unknown as QueueInspectionPage;
}
