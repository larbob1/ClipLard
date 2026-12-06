// Recorded metadata only: never infer current approval, payload validity or eligibility.
export type RevisionReference={revision:number;sha256:string;created_at:number};
export type CaptionReference=RevisionReference&{approved_at:number|null};
export type BrandingReference=RevisionReference&{template_id:string};
export type ClipReferences={campaign_id:string;candidate_id:string;observed_at:number;candidate_state:"pending"|"approved"|"rejected";
  timeline:RevisionReference|null;caption:CaptionReference|null;branding:BrandingReference[];branding_truncated:boolean};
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
  if(!id(campaign,32)||!id(candidate,32)||!object(v)||!exact(v,["schema_version","campaign_id","candidate_id","observed_at","candidate_state","timeline","caption","branding","branding_truncated","read_only",...flags])||
    v.schema_version!==2||v.campaign_id!==campaign||v.candidate_id!==candidate||!integer(v.observed_at,0,4102444800)||
    (v.candidate_state!=="pending"&&v.candidate_state!=="approved"&&v.candidate_state!=="rejected")||
    v.read_only!==true||!flags.every(k=>v[k]===false))throw Error("Invalid recorded reference response");
  if(!Array.isArray(v.branding)||v.branding.length>25||typeof v.branding_truncated!=="boolean"||
    (v.branding_truncated&&v.branding.length!==25))throw Error("Invalid branding reference list");
  const branding:BrandingReference[]=[];
  let previous="";
  for(const item of v.branding){
    if(!object(item)||!exact(item,["template_id","revision","sha256","created_at"])||!id(item.template_id,32)||
      item.template_id<=previous)throw Error("Invalid branding reference identity");
    const reference=ref({revision:item.revision,sha256:item.sha256,created_at:item.created_at},v.observed_at,false);
    if(reference===null)throw Error("Missing branding reference");
    branding.push({template_id:item.template_id,...reference});
    previous=item.template_id;
  }
  return {campaign_id:campaign,candidate_id:candidate,observed_at:v.observed_at,candidate_state:v.candidate_state,
    timeline:ref(v.timeline,v.observed_at,false),caption:ref(v.caption,v.observed_at,true),branding,branding_truncated:v.branding_truncated};
}
export function usableClipReferences(v:ClipReferences|null,campaign:string,candidate:string,mode:string){
  const scope=v!==null&&v.campaign_id===campaign&&v.candidate_id===candidate&&v.candidate_state==="approved"&&(mode==="timeline"||mode==="composition");
  return {timeline:scope?v.timeline:null,caption:scope&&mode==="composition"&&v.caption?.approved_at!=null?v.caption:null};
}

export function usableBrandingReference(v:ClipReferences|null,campaign:string,candidate:string,mode:string,template:string):BrandingReference|null{
  if(!v||mode!=="composition"||v.candidate_state!=="approved"||v.campaign_id!==campaign||v.candidate_id!==candidate)return null;
  return v.branding.find(item=>item.template_id===template)??null;
}

export type RecordedReferenceConflict="scope_changed"|"candidate_not_approved"|"timeline_reference_mismatch"|"caption_reference_mismatch"|"branding_reference_mismatch";
const matches=(ref:RevisionReference|null,revision:unknown,digest:unknown)=>ref!==null&&ref.revision===revision&&ref.sha256===digest;
// A loaded snapshot may disprove a selection, never certify it. No lookup is
// required for manual entry. An omitted template beyond a truncated prefix is
// unknown, not a mismatch; the final backend still validates exact references.
export function recordedReferenceConflicts(v:ClipReferences|null,campaign:string,candidate:string,mode:string,options:Record<string,unknown>):RecordedReferenceConflict[]{
  if(!v||mode==="export")return [];
  if(v.campaign_id!==campaign||v.candidate_id!==candidate||!(mode==="timeline"||mode==="composition"))return ["scope_changed"];
  if(v.candidate_state!=="approved")return ["candidate_not_approved"];
  const conflicts:RecordedReferenceConflict[]=[];
  if(!matches(v.timeline,options.revision,options.revision_sha256))conflicts.push("timeline_reference_mismatch");
  if(mode==="composition"){
    if(v.caption?.approved_at==null||!matches(v.caption,options.caption_revision,options.caption_sha256))conflicts.push("caption_reference_mismatch");
    if(options.template_id!==null){
      const template=options.template_id;
      const known=v.branding.find(item=>item.template_id===template);
      const last=v.branding[v.branding.length-1];
      const omitted=id(template,32)&&v.branding_truncated&&last!==undefined&&template>last.template_id;
      if(known?!matches(known,options.template_revision,options.template_sha256):!omitted)conflicts.push("branding_reference_mismatch");
    }
  }
  return conflicts;
}
