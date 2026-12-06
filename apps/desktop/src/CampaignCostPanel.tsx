import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readCampaignCost,validCostAssumptions,type CampaignCostReport,type CostMode} from "./backend";
const epoch=(v:string)=>Date.parse(v+"T00:00:00Z")/1000;
const day=(n:number)=>new Date(n).toISOString().slice(0,10);
const hours=(ms:number|null)=>ms===null?"Unknown":(ms/3600000).toFixed(3)+" h";
export function CampaignCostPanel({source}:{source:CampaignReviewSource}){
  const [campaign,setCampaign]=useState("");
  const [start,setStart]=useState(()=>day(Date.now()-7*86400000));
  const [end,setEnd]=useState(()=>day(Date.now()));
  const [mode,setMode]=useState<CostMode>("none");
  const [low,setLow]=useState("");
  const [high,setHigh]=useState("");
  const [rate,setRate]=useState("");
  const [currency,setCurrency]=useState("USD");
  const [result,setResult]=useState<CampaignCostReport|null>(null);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const lock=useRef(false);
  const hint=useId();
  const clear=()=>{setResult(null);setNotice("");};
  const from=epoch(start),to=epoch(end);
  const a={low_watts:Number(low),high_watts:Number(high),rate_microunits_per_kwh:Math.round(Number(rate)*1000000),currency};
  const validScenario=/^\d+$/.test(low)&&/^\d+$/.test(high)&&/^\d+(?:\.\d{1,6})?$/.test(rate)&&validCostAssumptions(a);
  const valid=reviewSelection(source.status,source.loading,campaign).selected!==""&&Number.isSafeInteger(from)&&Number.isSafeInteger(to)&&from>=0&&to<=4102444800&&to>from&&to-from<=31*86400&&(mode!=="inline"||validScenario);
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readCampaignCost(campaign,from,to,mode,mode==="inline"?a:null));}
    catch{setNotice("Cost report unavailable. Check the campaign, UTC interval and assumptions. Saved mode requires a previously configured scenario.");}
    finally{lock.current=false;setBusy(false);}
  }
  const i=result?.inspection;
  const e=i?.estimate;
  return <section className="panel"><h2>Campaign operating cost review</h2>
    <p>Inspection electricity scenarios only. Queued task durations are separate and may overlap. No measured electricity, total device cost, bill or revenue forecast is available.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={ev=>{ev.preventDefault();void load();}}>
      <CampaignReviewSelector source={source} value={campaign} busy={busy} onChange={id=>{setCampaign(id);clear();}}/>
      <label>Start UTC date<input required type="date" value={start} disabled={busy} onChange={ev=>{setStart(ev.target.value);clear();}}/></label>
      <label>End UTC date (exclusive)<input required type="date" value={end} disabled={busy} onChange={ev=>{setEnd(ev.target.value);clear();}}/></label>
      <label>Electricity assumptions<select value={mode} disabled={busy} onChange={ev=>{setMode(ev.target.value as CostMode);clear();}}>
        <option value="none">Runtime only — no estimate</option><option value="saved">Previously saved local scenario</option><option value="inline">One-time scenario</option>
      </select></label>
      {mode==="inline"&&<><label>Low assumed watts<input required type="number" min={0} max={5000} step={1} value={low} disabled={busy} onChange={ev=>{setLow(ev.target.value);clear();}}/></label>
      <label>High assumed watts<input required type="number" min={0} max={5000} step={1} value={high} disabled={busy} onChange={ev=>{setHigh(ev.target.value);clear();}}/></label>
      <label>Assumed price per kWh (currency units)<input required inputMode="decimal" value={rate} disabled={busy} maxLength={12} onChange={ev=>{setRate(ev.target.value);clear();}}/></label>
      <label>Currency code<input required maxLength={3} value={currency} disabled={busy} onChange={ev=>{setCurrency(ev.target.value.toUpperCase());clear();}}/></label></>}
      <p id={hint}>{valid?"Selection ready. No preferences will be saved.":"Select a campaign, a positive range up to 31 UTC days, and valid scenario values if selected."}</p>
      <button aria-describedby={hint} disabled={busy||!valid} type="submit">{busy?"Loading…":"View cost report"}</button>
    </form>
    <p role="status">{busy?"Loading recorded runtime…":notice||(result?"Report loaded.":"")}</p>
    {result&&i&&<><article className="campaign"><h3>Inspection coverage</h3>
      <p>{i.run_counts.completed} completed · {i.run_counts.failed} failed · {i.run_counts.running} recorded running; {i.zero_resolution_runs} zero-resolution records.</p>
      <dl><dt>Non-overlapping known inspection time</dt><dd>{hours(i.covered_wall_seconds*1000)}</dd>
        <dt>Summed known inspection time</dt><dd>{hours(i.summed_wall_seconds*1000)}</dd></dl>
      {e?<><p>Assumed {e.low_watts}–{e.high_watts} W; {e.currency} {(e.rate_microunits_per_kwh/1000000).toFixed(6)} per kWh.</p>
        <dl><dt>Estimated inspection energy</dt><dd>{(e.energy_mwh_low/1000000).toFixed(6)}–{(e.energy_mwh_high/1000000).toFixed(6)} kWh</dd>
        <dt>Estimated inspection electricity cost</dt><dd>{e.currency} {(e.cost_microunits_low/1000000).toFixed(6)}–{(e.cost_microunits_high/1000000).toFixed(6)}</dd></dl></>:<p>Estimate unavailable: no assumed rate or known positive inspection intervals.</p>}
      <p>Open intervals and subsecond unknowns are excluded. This is not total operating cost.</p></article>
      <article className="campaign"><h3>Journaled queued worker attempts</h3>
        {(["transcribe","render"] as const).map(kind=>{const v=result.queued_workers.by_kind[kind];return <div key={kind}><h4>{kind==="transcribe"?"Transcription":"Rendering"}</h4><p>{v.attempt_count} attempts · {v.known_count} known durations · {v.unknown_count} unknown · {hours(v.summed_task_ms)} summed task time.</p></div>;})}
        <p>Whole attempts selected by admission time, not prorated. Do not add worker and inspection durations or extrapolate device energy from them.</p>
      </article></>}
  </section>;
}
