// Recorded metadata only: never infer current approval, payload validity or eligibility.
export type RevisionReference={revision:number;sha256:string;created_at:number};
export type CaptionReference=RevisionReference&{approved_at:number|null};
export type ClipReferences={campaign_id:string;candidate_id:string;observed_at:number;candidate_state:"pending"|"approved"|"rejected";
  timeline:RevisionReference|null;caption:CaptionReference|null};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const id=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&/^[0-9a-f]+$/.test(v);
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
function ref(v:unknown,now:number,caption:false):RevisionReference|null;
function ref(v:unknown,now:number,caption:true):CaptionReference|null;
function ref(v:unknown,now:number,caption:boolean):RevisionReference|CaptionReference|null{
  if(v===null)return null;
  if(!object(v)||!exact(v,caption?["revision","sha256","created_at","approved_at"]:["revision","sha256","created_at"])||
    !integer(v.revision,1,10000)||!id(v.sha256,64)||!integer(v.created_at,0,now))throw Error("Invalid recorded reference");
  const result={revision:v.revision,sha256:v.sha256,created_at:v.created_at};
  if(!caption)return result;
  if(v.approved_at!==null&&!integer(v.approved_at,v.created_at,now))throw Error("Invalid recorded caption approval");
  return {...result,approved_at:v.approved_at};
}
export function parseClipReferences(v:unknown,campaign:string,candidate:string):ClipReferences{
  const flags=["payload_integrity_checked","current_eligibility_checked","source_bytes_checked","rendering_enabled","launch_authorized","publishing_enabled"];
  if(!id(campaign,32)||!id(candidate,32)||!object(v)||!exact(v,["schema_version","campaign_id","candidate_id","observed_at","candidate_state","timeline","caption","read_only",...flags])||
    v.schema_version!==1||v.campaign_id!==campaign||v.candidate_id!==candidate||!integer(v.observed_at,0,4102444800)||
    (v.candidate_state!=="pending"&&v.candidate_state!=="approved"&&v.candidate_state!=="rejected")||
    v.read_only!==true||!flags.every(k=>v[k]===false))throw Error("Invalid recorded reference response");
  return {campaign_id:campaign,candidate_id:candidate,observed_at:v.observed_at,candidate_state:v.candidate_state,
    timeline:ref(v.timeline,v.observed_at,false),caption:ref(v.caption,v.observed_at,true)};
}
export function usableClipReferences(v:ClipReferences|null,campaign:string,candidate:string,mode:string){
  const scope=v!==null&&v.campaign_id===campaign&&v.candidate_id===candidate&&v.candidate_state==="approved"&&(mode==="timeline"||mode==="composition");
  return {timeline:scope?v.timeline:null,caption:scope&&mode==="composition"&&v.caption?.approved_at!=null?v.caption:null};
}
