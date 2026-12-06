import {useEffect,useId,useState} from "react";
import {HighlightTimeline} from "./HighlightTimeline";
import {LongProposalPreflightPanel} from "./LongProposalPreflightPanel";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import {readLongHighlightReview} from "./backend";
import {validateLongHighlightSelection,type LongHighlightReview,type LongHighlightSettings} from "./longHighlightContract";

type Query={settings:LongHighlightSettings;expected:string|null};
type Outcome={query:Query;result:LongHighlightReview|null};
type Draft={min:string;target:string;max:string;limit:string};
const defaults:Draft={min:"15",target:"30",max:"60",limit:"5"};
const fields=[["min","Minimum seconds"],["target","Target seconds"],["max","Maximum seconds"],["limit","Proposal limit"]] as const;

/** Explicit local review only; parent remounts when the selected history changes. */
export function LongHighlightPanel({campaignId,runId,totalMs,simulated,configSha256}:{campaignId:string;runId:string;totalMs:number;simulated:boolean;configSha256:string}){
  const heading=useId();
  const [draft,setDraft]=useState<Draft>(defaults);
  const [query,setQuery]=useState<Query|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [invalid,setInvalid]=useState(false);
  const [proposalSelection,setProposalSelection]=useState<{review:LongHighlightReview;proposalSha256:string}|null>(null);
  useEffect(()=>{
    if(!query)return;
    let cancelled=false;
    readLongHighlightReview(campaignId,runId,query.settings,query.expected).then(
      result=>{
        const matches=result.simulated===simulated&&result.audio_ms===totalMs;
        if(!cancelled)setOutcome({query,result:matches?result:null});
      },
      ()=>{if(!cancelled)setOutcome({query,result:null});});
    return ()=>{cancelled=true;};
  },[campaignId,runId,totalMs,simulated,query]);
  const visible=outcome?.query===query?outcome:null;
  const result=visible?.result;
  const loading=query!==null&&visible===null;
  const selected=result&&proposalSelection?.review===result?proposalSelection.proposalSha256:null;
  function submit(){
    if(loading)return;
    const settings={min_ms:Number(draft.min)*1000,target_ms:Number(draft.target)*1000,max_ms:Number(draft.max)*1000,limit:Number(draft.limit)};
    try{
      if(!Object.values(draft).every(s=>/^[0-9]{1,3}$/.test(s)&&!/[^0-9]/.test(s)))throw Error("Invalid settings");
      validateLongHighlightSelection(campaignId,runId,settings,null);
    }catch{setInvalid(true);setQuery(null);setOutcome(null);return;}
    setInvalid(false);setProposalSelection(null);setQuery({settings,expected:null});
  }
  function edit(key:keyof Draft,value:string){
    setDraft(old=>({...old,[key]:value}));setInvalid(false);setProposalSelection(null);setQuery(null);setOutcome(null);
  }
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Long highlight review</h3>
    <p>Run <code>{runId}</code> · {simulated?"Simulated fixture":"Non-simulated experimental run"} · Recorded duration {formatTime(totalMs)}</p>
    <p>Generate advisory suggestions from the complete local transcription journal. The offline heuristic considers speech coverage, target length and sentence endings, not predicted views or virality.</p>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();submit();}}>
      {fields.map(([key,label])=><label key={key}>{label}<input type="number" inputMode="numeric" min={1} max={key==="limit"?50:120} step={1} required disabled={loading} value={draft[key]} onChange={e=>edit(key,e.target.value)}/></label>)}
      <button type="submit" disabled={loading}>Generate advisory highlights</button>
    </form>
    {invalid&&<p role="alert">Use whole seconds from 1 to 120, minimum ≤ target ≤ maximum, and a proposal limit from 1 to 50.</p>}
    {loading?<p role="status">Reviewing the local journal…</p>:visible&&!result?<p role="status">{query?.expected?"Exact review no longer available or changed. Generate a new review to inspect current suggestions.":"Review unavailable. Check the run, current source eligibility, campaign status and backend limits."}</p>:result&&<>
      <p role="status">{result.candidates.length} suggestions · {result.expected_review_matched?"Exact review fingerprint matched at recheck.":"Fresh advisory review."}</p>
      <p>{result.all_completed_windows_have_evidence?"All completed windows have recorded attempt evidence.":"Full attempt evidence is not established."} Context segments discarded: {result.context_segments_discarded}; overlapping segments discarded: {result.overlapping_segments_discarded}.</p>
      <button type="button" disabled={loading} onClick={()=>{if(query){setProposalSelection(null);setQuery({settings:query.settings,expected:result.review_sha256});}}}>Recheck exact review</button>
      <details><summary>Review fingerprints</summary><p>Journal <code>{result.journal_sha256}</code></p><p>Review <code>{result.review_sha256}</code></p><p>Attempt evidence <code>{result.attempt_evidence_sha256}</code></p></details>
      <HighlightTimeline totalMs={result.audio_ms} candidates={result.candidates}/>
      {result.candidates.length===0?<p>No suggestions meet these settings.</p>:<div className="table-wrap" role="region" tabIndex={0} aria-label="Ranked highlight suggestions (scrollable)">
        <table><caption>Advisory highlights, ranked by heuristic score</caption><thead><tr><th scope="col">Rank</th><th scope="col">Source-relative range</th><th scope="col">Duration</th><th scope="col">Score</th><th scope="col">Speech coverage</th><th scope="col">Sentence ending</th><th scope="col">Proposal evidence</th></tr></thead>
          <tbody>{result.candidates.map((item,index)=><tr key={item.proposal_sha256}><td>{index+1}</td><td>{formatTime(item.start_ms)} – {formatTime(item.end_ms)}</td><td>{((item.end_ms-item.start_ms)/1000).toFixed(3)} s</td><td>{item.score}/100</td><td>{(item.speech_coverage*100).toFixed(2)}%</td><td>{item.sentence_ending?"Yes":"No"}</td><td><details><summary>Fingerprint</summary><code>{item.proposal_sha256}</code></details><button type="button" aria-expanded={selected===item.proposal_sha256} onClick={()=>setProposalSelection(selected===item.proposal_sha256?null:{review:result,proposalSha256:item.proposal_sha256})}>{selected===item.proposal_sha256?"Close preflight":"Inspect production eligibility"}</button></td></tr>)}</tbody>
        </table>
      </div>}
      {selected&&query&&<LongProposalPreflightPanel key={result.review_sha256+":"+selected} review={result} settings={query.settings} proposalSha256={selected} configSha256={configSha256}/>}
    </>}
    <p>Review only. Fingerprints identify recorded results, not verified inference provenance or continuing permission. No production candidate creation, rendering, publishing or cache authorization.</p>
  </section>;
}
