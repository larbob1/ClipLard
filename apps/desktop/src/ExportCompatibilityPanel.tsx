import {useState,useRef,useId} from "react";
import {readExportCompatibility} from "./backend";
import {validDraftReviewIdentity,type DraftReviewIdentity} from "./draftReviewContract";
import {defaultExportPreset,exportAspects,exportPresetForm,parseExportPresetForm,matchesExportPreset,type ExportPresetForm,type ExportNumericField,type ExportCompatibility} from "./exportCompatibilityContract";

const reasonLabels:Record<string,string>={aspect_mismatch:"Aspect ratio differs",duration_outside_preset:"Duration outside selected interval",title_too_long:"Title exceeds selected limit",description_too_long:"Description exceeds selected limit",caption_too_long:"Longest caption exceeds selected limit",cover_required:"Cover required but not inspected"};
export function ExportCompatibilityPanel({draft}:{draft:DraftReviewIdentity}){
  const defaults=defaultExportPreset(draft.platform);
  const [form,setForm]=useState<ExportPresetForm>(()=>exportPresetForm(defaults));
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [stored,setStored]=useState<ExportCompatibility|null>(null);
  const lock=useRef(false),hint=useId();
  const preset=parseExportPresetForm(draft.platform,form);
  const valid=validDraftReviewIdentity(draft)&&preset!==null;
  const result=preset&&stored&&matchesExportPreset(stored.preset,preset)?stored:null;
  function change<K extends keyof ExportPresetForm>(key:K,value:ExportPresetForm[K]){
    if(lock.current)return;
    setForm(previous=>({...previous,[key]:value}));setStored(null);setError("");
  }
  function reset(){
    if(lock.current)return;
    setForm(exportPresetForm(defaults));setStored(null);setError("");
  }
  async function check(){
    if(lock.current||!valid||!preset)return;
    lock.current=true;setBusy(true);setStored(null);setError("");
    try{setStored(await readExportCompatibility(draft,preset));}
    catch{setError("Export compatibility unavailable. Reload the draft preview or check the local source, export and selected fixture limits.");}
    finally{lock.current=false;setBusy(false);}
  }
  const fields:{key:ExportNumericField;label:string;min:number;max:number}[]=[
    {key:"min_duration_ms",label:"Minimum duration (ms)",min:1000,max:120000},
    {key:"max_duration_ms",label:"Maximum duration (ms)",min:1000,max:120000},
    {key:"max_title_chars",label:"Maximum title characters",min:1,max:defaults.max_title_chars},
    {key:"max_description_chars",label:"Maximum description characters",min:0,max:defaults.max_description_chars},
    {key:"max_caption_chars",label:"Maximum caption characters",min:1,max:500}
  ];
  const verdict=(reason:string)=>result?.reasons.includes(reason)?"Outside fixture limit":"Within fixture limit";
  return <section className="campaign"><h4>Offline export compatibility</h4>
    <p>Compare the saved export and immutable draft against configurable internal fixture limits for {draft.platform}. These are not live platform requirements. No files are generated or uploaded.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void check();}}>
      <label>Aspect ratio<select value={form.aspect} disabled={busy} onChange={e=>change("aspect",e.target.value)}>
        {exportAspects.map(a=><option key={a} value={a}>{a}</option>)}
      </select></label>
      {fields.map(f=><label key={f.key}>{f.label} ({f.min}–{f.max})<input value={form[f.key]} disabled={busy} required inputMode="numeric" maxLength={6} pattern="[0-9]+" aria-describedby={hint} onChange={e=>change(f.key,e.target.value)}/></label>)}
      <label><input type="checkbox" checked={form.cover_required} disabled={busy} onChange={e=>change("cover_required",e.target.checked)}/>Require cover in fixture</label>
      {form.cover_required&&<p>Cover inspection is not available in this panel. A required cover remains a blocker; the explicit local CLI supports separate cover inspection.</p>}
      <p id={hint}>{valid?"Fixture limits selected. Run an explicit read-only review.":"Enter whole numbers within the displayed limits and ensure minimum duration does not exceed maximum."}</p>
      <div className="toolbar"><button type="button" disabled={busy} onClick={reset}>Reset fixture defaults</button><button type="submit" disabled={busy||!valid} aria-describedby={hint}>{busy?"Checking…":"Run export compatibility review"}</button></div>
    </form>
    <p role="status">{busy?"Checking local export provenance and fixture limits…":error||(result?"Export compatibility review loaded.":"")}</p>
    {result&&<div><h5>{result.compatible_with_fixture?"Matches selected fixture limits":"Fixture compatibility blockers found"}</h5>
      <div className="table-wrap" role="region" aria-label="Export fixture comparison (scrollable)" tabIndex={0}><table>
        <caption>Recorded values compared with selected fixture limits</caption>
        <thead><tr><th scope="col">Check</th><th scope="col">Recorded</th><th scope="col">Selected limit</th><th scope="col">Comparison</th></tr></thead>
        <tbody>
          <tr><th scope="row">Aspect ratio</th><td>{result.recorded_video.width} × {result.recorded_video.height}</td><td>{result.preset.aspect}</td><td>{verdict("aspect_mismatch")}</td></tr>
          <tr><th scope="row">Duration</th><td>{result.recorded_video.duration_ms} ms</td><td>{result.preset.min_duration_ms}–{result.preset.max_duration_ms} ms</td><td>{verdict("duration_outside_preset")}</td></tr>
          <tr><th scope="row">Title</th><td>{result.title_chars}</td><td>{result.preset.max_title_chars}</td><td>{verdict("title_too_long")}</td></tr>
          <tr><th scope="row">Description</th><td>{result.description_chars}</td><td>{result.preset.max_description_chars}</td><td>{verdict("description_too_long")}</td></tr>
          <tr><th scope="row">Longest caption</th><td>{result.max_caption_chars}</td><td>{result.preset.max_caption_chars}</td><td>{verdict("caption_too_long")}</td></tr>
          <tr><th scope="row">Cover</th><td>Not inspected</td><td>{result.preset.cover_required?"Required":"Optional"}</td><td>{result.preset.cover_required?"Blocked":"Not required"}</td></tr>
        </tbody>
      </table></div>
      {result.reasons.length>0&&<ul>{result.reasons.map(reason=><li key={reason}>{reasonLabels[reason]??reason}</li>)}</ul>}
      <p>Caption basis: {result.caption_basis==="approved_export_revision"?"Approved export revision":"Proposed transcript cues"}; {result.caption_count} cues. Burned-in text was not measured.</p>
      <p>Preset SHA-256: <code>{result.preset_sha256}</code></p>
      <p>Local provenance checked at review time; no native media probe, cover inspection or publication permission verification. Live publishing disabled.</p>
    </div>}
  </section>;
}
