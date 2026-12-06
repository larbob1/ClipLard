// Timing heuristics only: no source text, speech accuracy or silence claims.
export type TranscriptQualitySelection={mode:"transcript"|"long_run";campaign_id:string;record_id:string};
export const qualityCodes=["short_word","long_word","long_gap","missing_word_timing","text_normalization_needed","invalid_text","low_language_confidence","no_segments","merge_conflict"] as const;
export type QualityCode=typeof qualityCodes[number];
export type QualityIndicator={code:QualityCode;start_ms:number|null;end_ms:number|null};
export type TimingQuality={audio_ms:number;segment_coverage_ms:number;segment_coverage_ratio:number;word_coverage_ms:number;largest_untranscribed_gap_ms:number;segments:number;segments_with_word_timing:number;words:number;language:string;language_confidence:number|null;merge_conflicts:number;context_segments_discarded:number;review_counts:Record<QualityCode,number>;review_indicators:QualityIndicator[];omitted_indicators:number};
export type TranscriptQualityResult=TranscriptQualitySelection&{observed_at:number;simulated:boolean;journal_sha256:string|null;quality:TimingQuality};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,ks:readonly string[])=>Object.keys(v).length===ks.length&&ks.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const ratio=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1;
export function validTranscriptQualitySelection(v:unknown):v is TranscriptQualitySelection{
  return obj(v)&&exact(v,["mode","campaign_id","record_id"])&&(v.mode==="transcript"||v.mode==="long_run")&&hex(v.campaign_id,32)&&hex(v.record_id,32);
}
const keys=["audio_ms","segment_coverage_ms","segment_coverage_ratio","word_coverage_ms","largest_untranscribed_gap_ms","segments","segments_with_word_timing","words","language","language_confidence","merge_conflicts","context_segments_discarded","review_counts","review_indicators","omitted_indicators","accuracy_verified","publishing_enabled"];
export function parseTranscriptQuality(v:unknown,r:TranscriptQualitySelection):TranscriptQualityResult{
  const negatives=["speech_accuracy_verified","silence_verified","translation_accuracy_verified","text_rewritten","model_inference_performed","publishing_enabled"];
  if(!validTranscriptQualitySelection(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","record_id","observed_at","simulated","journal_sha256","quality","thresholds","read_only","record_eligibility_checked",...negatives])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.record_id!==r.record_id||!int(v.observed_at,0,4102444800)||
    typeof v.simulated!=="boolean"||(r.mode==="transcript"?(v.simulated||v.journal_sha256!==null):!hex(v.journal_sha256,64))||
    v.read_only!==true||v.record_eligibility_checked!==true||!negatives.every(k=>v[k]===false))throw Error("Invalid transcript quality receipt");
  const t=v.thresholds;
  if(!obj(t)||!exact(t,["short_word_ms","long_word_ms","long_gap_ms","low_language_confidence","max_indicators"])||t.short_word_ms!==40||t.long_word_ms!==2000||
    t.long_gap_ms!==5000||t.low_language_confidence!==0.6||t.max_indicators!==100)throw Error("Unknown timing thresholds");
  const q=v.quality,long=r.mode==="long_run";
  if(!obj(q)||!exact(q,keys)||!int(q.audio_ms,1,long?7200000:600000)||!int(q.segment_coverage_ms,0,q.audio_ms)||
    !ratio(q.segment_coverage_ratio)||Math.abs(q.segment_coverage_ratio-q.segment_coverage_ms/q.audio_ms)>0.000000500001||
    !int(q.word_coverage_ms,0,q.segment_coverage_ms)||!int(q.largest_untranscribed_gap_ms,0,q.audio_ms-q.segment_coverage_ms)||
    !int(q.segments,0,Math.min(q.segment_coverage_ms,long?100000:10000))||!int(q.segments_with_word_timing,0,q.segments)||
    !int(q.words,q.segments_with_word_timing,Math.min(q.word_coverage_ms,long?250000:q.segments_with_word_timing*2000))||
    (q.words===0)!==(q.word_coverage_ms===0)||(q.words===0)!==(q.segments_with_word_timing===0)||
    (q.segments===0)!==(q.segment_coverage_ms===0)||(q.segments===0&&q.largest_untranscribed_gap_ms!==q.audio_ms)||
    q.largest_untranscribed_gap_ms*(q.segments+1)<q.audio_ms-q.segment_coverage_ms||
    typeof q.language!=="string"||!q.language.trim()||Array.from(q.language).length>35||/[\p{Cc}\p{Cf}\p{Cs}]/u.test(q.language)||
    !(q.language_confidence===null||ratio(q.language_confidence))||(long&&q.language_confidence!==null)||
    !int(q.merge_conflicts,0,long?2560000:0)||!int(q.context_segments_discarded,0,long?2560000:0)||
    q.accuracy_verified!==false||q.publishing_enabled!==false)throw Error("Invalid transcript timing totals");
  const counts=q.review_counts;
  if(!obj(counts)||!exact(counts,qualityCodes)||!qualityCodes.every(k=>int(counts[k],0,10000000)))throw Error("Invalid quality indicator totals");
  const c=Object.fromEntries(qualityCodes.map(k=>[k,counts[k]])) as Record<QualityCode,number>;
  if(c.short_word+c.long_word>q.words||c.long_gap>q.segments+1||c.long_gap*5000>q.audio_ms-q.segment_coverage_ms||
    (c.long_gap>0)!==(q.largest_untranscribed_gap_ms>=5000)||c.missing_word_timing!==q.segments-q.segments_with_word_timing||
    c.text_normalization_needed+c.invalid_text>q.segments||c.low_language_confidence!==Number(q.language_confidence!==null&&q.language_confidence<0.6)||
    c.no_segments!==Number(q.segments===0)||c.merge_conflict!==Number(q.merge_conflicts>0))throw Error("Inconsistent quality indicator counts");
  const total=qualityCodes.reduce((n,k)=>n+c[k],0);
  if(!Array.isArray(q.review_indicators)||q.review_indicators.length!==Math.min(total,100)||q.omitted_indicators!==total-q.review_indicators.length)throw Error("Invalid quality indicator bound");
  const seen=Object.fromEntries(qualityCodes.map(k=>[k,0])) as Record<QualityCode,number>;
  const indicators:QualityIndicator[]=[];
  for(const raw of q.review_indicators){
    if(!obj(raw)||!exact(raw,["code","start_ms","end_ms"])||typeof raw.code!=="string"||!(qualityCodes as readonly string[]).includes(raw.code))throw Error("Invalid timing indicator");
    const code=raw.code as QualityCode;
    if(++seen[code]>c[code])throw Error("Indicator exceeds recorded count");
    const global=code==="low_language_confidence"||code==="no_segments"||code==="merge_conflict";
    if(global){
      if(raw.start_ms!==null||raw.end_ms!==null)throw Error("Invalid global indicator");
      indicators.push({code,start_ms:null,end_ms:null});
    }else{
      if(!int(raw.start_ms,0,q.audio_ms-1)||!int(raw.end_ms,raw.start_ms+1,q.audio_ms))throw Error("Invalid indicator timing");
      const span=raw.end_ms-raw.start_ms;
      if((code==="short_word"&&span>=40)||(code==="long_word"&&span<=2000)||(code==="long_gap"&&(span<5000||span>q.largest_untranscribed_gap_ms)))throw Error("Indicator threshold mismatch");
      indicators.push({code,start_ms:raw.start_ms,end_ms:raw.end_ms});
    }
  }
  return {mode:r.mode,campaign_id:r.campaign_id,record_id:r.record_id,observed_at:v.observed_at,simulated:v.simulated,journal_sha256:v.journal_sha256 as string|null,
    quality:{audio_ms:q.audio_ms,segment_coverage_ms:q.segment_coverage_ms,segment_coverage_ratio:q.segment_coverage_ratio,word_coverage_ms:q.word_coverage_ms,
      largest_untranscribed_gap_ms:q.largest_untranscribed_gap_ms,segments:q.segments,segments_with_word_timing:q.segments_with_word_timing,words:q.words,language:q.language,
      language_confidence:q.language_confidence,merge_conflicts:q.merge_conflicts,context_segments_discarded:q.context_segments_discarded,
      review_counts:c,review_indicators:indicators,omitted_indicators:total-indicators.length}};
}

export const qualityLabels:Record<QualityCode,string>={
  short_word:"Word shorter than 40 ms",long_word:"Word longer than 2 seconds",long_gap:"Uncovered interval of at least 5 seconds",
  missing_word_timing:"Segment without word timestamps",text_normalization_needed:"Segment text normalization indicator",
  invalid_text:"Invalid text indicator",low_language_confidence:"Recorded language confidence below 0.6",
  no_segments:"No recorded segments",merge_conflict:"Long-run merge conflict"
};
export function matchesQualitySelection(result:TranscriptQualityResult|null,selection:TranscriptQualitySelection,available:boolean):boolean{
  return available&&validTranscriptQualitySelection(selection)&&result!==null&&result.mode===selection.mode&&
    result.campaign_id===selection.campaign_id&&result.record_id===selection.record_id;
}
export function qualityBreakdown(q:TimingQuality){
  return {word_ms:q.word_coverage_ms,segment_only_ms:q.segment_coverage_ms-q.word_coverage_ms,
    uncovered_ms:q.audio_ms-q.segment_coverage_ms,untimed_segments:q.segments-q.segments_with_word_timing,
    total_indicators:qualityCodes.reduce((sum,k)=>sum+q.review_counts[k],0)};
}
export function qualityIndicatorView(q:TimingQuality,filter:QualityCode|"all"){
  const items=q.review_indicators.filter(item=>filter==="all"||item.code===filter);
  const total=filter==="all"?qualityBreakdown(q).total_indicators:q.review_counts[filter];
  return {items,total,omitted:total-items.length};
}
export function qualityTime(ms:number):string{
  if(!int(ms,0,7200000))throw Error("Invalid timing value");
  return [Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(v=>String(v).padStart(2,"0")).join(":")+"."+String(ms%1000).padStart(3,"0");
}

export type TranscriptInventoryRequest={mode:TranscriptQualitySelection["mode"];campaign_id:string;page:number};
export type TranscriptInventoryItem={id:string;duration_ms:number;created_at:number;simulated:boolean;recorded_completed_windows:number|null};
export type TranscriptInventory=TranscriptInventoryRequest&{observed_at:number;page_size:25;capacity:10000;total:number;truncated:boolean;items:TranscriptInventoryItem[]};
export function validTranscriptInventoryRequest(v:unknown):v is TranscriptInventoryRequest{
  return obj(v)&&exact(v,["mode","campaign_id","page"])&&(v.mode==="transcript"||v.mode==="long_run")&&hex(v.campaign_id,32)&&int(v.page,0,399);
}
export function parseTranscriptInventory(v:unknown,r:TranscriptInventoryRequest):TranscriptInventory{
  const negatives=["record_eligibility_checked","payload_integrity_checked","media_integrity_checked","speech_accuracy_verified","publishing_enabled"];
  if(!validTranscriptInventoryRequest(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","observed_at","page","page_size","capacity","total","truncated","items","read_only","recorded_only",...negatives])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||!int(v.observed_at,0,4102444800)||
    v.page_size!==25||v.capacity!==10000||!int(v.total,0,10000)||v.page!==Math.min(r.page,Math.max(0,Math.ceil(v.total/25)-1))||
    typeof v.truncated!=="boolean"||(v.truncated&&v.total!==10000)||v.read_only!==true||v.recorded_only!==true||!negatives.every(k=>v[k]===false))throw Error("Invalid transcript inventory");
  const page=v.page as number,total=v.total,long=r.mode==="long_run";
  if(!Array.isArray(v.items)||v.items.length!==Math.min(25,Math.max(0,total-page*25)))throw Error("Invalid inventory page length");
  const items:TranscriptInventoryItem[]=[],seen=new Set<string>();
  for(const row of v.items){
    if(!obj(row)||!exact(row,["id","duration_ms","created_at","simulated","recorded_completed_windows"])||
      !hex(row.id,32)||seen.has(row.id)||!int(row.duration_ms,1,long?7200000:600000)||!int(row.created_at,0,v.observed_at)||
      typeof row.simulated!=="boolean"||(long?!int(row.recorded_completed_windows,1,256):row.simulated||row.recorded_completed_windows!==null))throw Error("Invalid recorded transcript row");
    const previous=items[items.length-1];
    if(previous&&(previous.created_at<row.created_at||(previous.created_at===row.created_at&&previous.id>=row.id)))throw Error("Invalid inventory order");
    seen.add(row.id);
    items.push({id:row.id,duration_ms:row.duration_ms,created_at:row.created_at,simulated:row.simulated,recorded_completed_windows:row.recorded_completed_windows as number|null});
  }
  return {mode:r.mode,campaign_id:r.campaign_id,page,observed_at:v.observed_at,page_size:25,capacity:10000,total,truncated:v.truncated,items};
}
export function selectTranscriptInventory(page:TranscriptInventory|null,mode:TranscriptQualitySelection["mode"],campaign:string,id:string,available:boolean):TranscriptQualitySelection|null{
  if(!available||!page||page.mode!==mode||page.campaign_id!==campaign||page.items.filter(row=>row.id===id).length!==1)return null;
  const r={mode,campaign_id:campaign,record_id:id};
  return validTranscriptQualitySelection(r)?r:null;
}
