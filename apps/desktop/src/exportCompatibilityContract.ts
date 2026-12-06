// Offline fixture limits only; not current platform requirements.
import type {DraftReviewIdentity} from "./draftReviewContract";
export const exportAspects=["9:16","16:9","1:1","4:5"] as const;
export type ExportAspect=typeof exportAspects[number];
type Platform=DraftReviewIdentity["platform"];
export type ExportPreset={schema_version:1;platform:Platform;aspect:ExportAspect;min_duration_ms:number;max_duration_ms:number;max_title_chars:number;max_description_chars:number;max_caption_chars:number;cover_required:boolean};
export type ExportCompatibility={preset:ExportPreset;preset_sha256:string;recorded_video:{width:number;height:number;duration_ms:number};caption_basis:"approved_export_revision"|"proposed_transcript_cues";caption_count:number;max_caption_chars:number;title_chars:number;description_chars:number;compatible_with_fixture:boolean;reasons:string[]};
const bounds:Record<Platform,[number,number]>={youtube:[100,5000],instagram:[100,2200],facebook:[100,2200],tiktok:[100,2200],snapchat:[80,250]};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&/^[0-9a-f]+$/.test(v);
const platform=(v:unknown):v is Platform=>typeof v==="string"&&Object.prototype.hasOwnProperty.call(bounds,v);
const keys=["schema_version","platform","aspect","min_duration_ms","max_duration_ms","max_title_chars","max_description_chars","max_caption_chars","cover_required"];
export function defaultExportPreset(p:Platform):ExportPreset{
  if(!platform(p))throw Error("Invalid fixture platform");
  return {schema_version:1,platform:p,aspect:"9:16",min_duration_ms:1000,max_duration_ms:60000,max_title_chars:bounds[p][0],max_description_chars:bounds[p][1],max_caption_chars:84,cover_required:false};
}
export function validExportPreset(v:unknown,p:Platform):v is ExportPreset{
  return platform(p)&&object(v)&&exact(v,keys)&&v.schema_version===1&&v.platform===p&&exportAspects.includes(v.aspect as ExportAspect)&&
    int(v.min_duration_ms,1000,120000)&&int(v.max_duration_ms,v.min_duration_ms,120000)&&
    int(v.max_title_chars,1,bounds[p][0])&&int(v.max_description_chars,0,bounds[p][1])&&int(v.max_caption_chars,1,500)&&typeof v.cover_required==="boolean";
}
export function parseExportCompatibility(v:unknown,d:DraftReviewIdentity,p:ExportPreset):ExportCompatibility{
  if(!validExportPreset(p,d.platform)||!hex(d.id,32)||!hex(d.campaign_id,32)||!hex(d.payload_sha256,64)||
    !object(v)||!exact(v,["schema_version","campaign_id","draft_id","draft_sha256","report","read_only","simulated","cover_inspection_performed","draft_written","platform_contacted","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==d.campaign_id||v.draft_id!==d.id||v.draft_sha256!==d.payload_sha256||
    v.read_only!==true||v.simulated!==true||v.cover_inspection_performed!==false||v.draft_written!==false||v.platform_contacted!==false||v.publishing_enabled!==false)throw Error("Invalid export compatibility response");
  const r=v.report;
  if(!object(r)||!exact(r,["schema_version","draft_id","preset","preset_sha256","recorded_video","caption_basis","caption_count","max_caption_chars","title_chars","description_chars","cover","compatible_with_fixture","reasons","fixture_limits_only","native_media_probe","publication_permission_verified","publishing_enabled"])||
    r.schema_version!==1||r.draft_id!==d.id||!validExportPreset(r.preset,d.platform)||!hex(r.preset_sha256,64)||
    !object(r.recorded_video)||!exact(r.recorded_video,["width","height","duration_ms"])||
    !int(r.recorded_video.width,1,16384)||!int(r.recorded_video.height,1,16384)||!int(r.recorded_video.duration_ms,1000,120250)||
    (r.caption_basis!=="approved_export_revision"&&r.caption_basis!=="proposed_transcript_cues")||
    !int(r.caption_count,r.caption_basis==="approved_export_revision"?1:0,r.caption_basis==="approved_export_revision"?2000:10000)||
    !int(r.max_caption_chars,r.caption_count===0?0:1,r.caption_count===0?0:r.caption_basis==="approved_export_revision"?500:20000)||
    r.title_chars!==Array.from(d.metadata.title).length||r.description_chars!==Array.from(d.metadata.description).length||
    r.cover!==null||r.fixture_limits_only!==true||r.native_media_probe!==false||r.publication_permission_verified!==false||r.publishing_enabled!==false||
    !Array.isArray(r.reasons))throw Error("Invalid fixture compatibility report");
  const actual=r.preset;
  if((Object.keys(p) as (keyof ExportPreset)[]).some(k=>actual[k]!==p[k]))throw Error("Preset changed");
  const video=r.recorded_video;
  const [a,b]=p.aspect.split(":").map(Number);
  const reasons:string[]=[];
  if(video.width*b!==video.height*a)reasons.push("aspect_mismatch");
  if(video.duration_ms<p.min_duration_ms||video.duration_ms>p.max_duration_ms)reasons.push("duration_outside_preset");
  const title=Array.from(d.metadata.title).length,description=Array.from(d.metadata.description).length;
  if(title>p.max_title_chars)reasons.push("title_too_long");
  if(description>p.max_description_chars)reasons.push("description_too_long");
  if(r.max_caption_chars>p.max_caption_chars)reasons.push("caption_too_long");
  if(p.cover_required)reasons.push("cover_required");
  const reported=r.reasons;
  if(reported.length!==reasons.length||!reasons.every((reason,i)=>reported[i]===reason)||r.compatible_with_fixture!==(reasons.length===0))throw Error("Inconsistent compatibility blockers");
  return {preset:{...p},preset_sha256:r.preset_sha256,recorded_video:{width:video.width,height:video.height,duration_ms:video.duration_ms},caption_basis:r.caption_basis,caption_count:r.caption_count,max_caption_chars:r.max_caption_chars,title_chars:title,description_chars:description,compatible_with_fixture:reasons.length===0,reasons};
}

const numericFields=["min_duration_ms","max_duration_ms","max_title_chars","max_description_chars","max_caption_chars"] as const;
export type ExportNumericField=typeof numericFields[number];
export type ExportPresetForm={aspect:string;cover_required:boolean}&Record<ExportNumericField,string>;
export function exportPresetForm(p:ExportPreset):ExportPresetForm{
  return {aspect:p.aspect,cover_required:p.cover_required,min_duration_ms:String(p.min_duration_ms),max_duration_ms:String(p.max_duration_ms),
    max_title_chars:String(p.max_title_chars),max_description_chars:String(p.max_description_chars),max_caption_chars:String(p.max_caption_chars)};
}
export function parseExportPresetForm(p:Platform,f:ExportPresetForm):ExportPreset|null{
  if(!platform(p)||!object(f)||!exact(f,["aspect","cover_required",...numericFields]))return null;
  const candidate:Record<string,unknown>={schema_version:1,platform:p,aspect:f.aspect,cover_required:f.cover_required};
  for(const k of numericFields){
    const value=f[k];
    if(typeof value!=="string"||!/^(0|[1-9][0-9]{0,5})$/.test(value))return null;
    candidate[k]=Number(value);
  }
  return validExportPreset(candidate,p)?candidate:null;
}
export function matchesExportPreset(a:ExportPreset,b:ExportPreset):boolean{
  return validExportPreset(a,b.platform)&&validExportPreset(b,b.platform)&&
    (Object.keys(b) as (keyof ExportPreset)[]).every(k=>a[k]===b[k]);
}
