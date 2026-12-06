import {useRef,useState} from "react";
import {readSetupDiagnostics} from "./backend";
import {type SetupDiagnostics} from "./setupContract";

const labels:Record<string,string>={cli:"Command-line interface",desktop_launch:"Desktop launch",
  desktop_build:"Desktop build",media_processing:"Media processing",local_transcription:"Local transcription",
  current_python_minimum:"Python 3.12 or newer",target_platform:"Linux or Windows",
  configured_interpreter:"Configured backend interpreter",configured_data_directory:"Configured data directory"};
const human=(s:string)=>labels[s]??s.replaceAll("_"," ");
const interpreterHelp:Record<SetupDiagnostics["interpreter"],string>={
  not_configured:"Set CLIPLARD_PYTHON in the launch environment to the absolute path of the trusted installed backend interpreter.",
  not_absolute:"CLIPLARD_PYTHON must name an absolute path.",
  not_windows_executable:"Select the intended Windows Python .exe file.",
  file_not_detected:"Check that the configured interpreter file exists.",
  file_detected:"Interpreter file detected; execution and identity not verified.",
  unknown:"Check the interpreter configuration and local file access."
};
const directoryHelp:Record<SetupDiagnostics["directory"],string>={
  not_configured:"Set CLIPLARD_DESKTOP_DATA_DIR to a dedicated existing trusted development directory.",
  not_absolute:"CLIPLARD_DESKTOP_DATA_DIR must name an absolute path.",
  link_or_junction:"Select a directory that is not itself a symbolic link or junction.",
  not_directory:"Select a directory, not a file.",
  filesystem_root:"Select a dedicated directory below the filesystem root.",
  directory_not_detected:"Check that the configured directory exists.",
  directory_detected:"Directory detected; isolation and writability not verified.",
  unknown:"Check the directory configuration and local file access."
};
function help(name:string,result:SetupDiagnostics){
  if(name==="configured_interpreter")return interpreterHelp[result.interpreter];
  if(name==="configured_data_directory")return directoryHelp[result.directory];
  if(name==="target_platform")return "Desktop development targets Linux and Windows.";
  if(name==="current_python_minimum")return "Check that the current backend Python is version 3.12 or newer.";
  if(["faster-whisper","ctranslate2","av"].includes(name))return "Review package metadata in the intended local Python environment.";
  return "Review the local tool installation and PATH.";
}
export function SetupDiagnosticsPanel(){
  const [result,setResult]=useState<SetupDiagnostics|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  async function load(){
    if(lock.current)return;
    lock.current=true;setBusy(true);setResult(null);setError("");
    try{setResult(await readSetupDiagnostics());}
    catch{setError("Setup diagnostics unavailable. Check the backend launch configuration; no changes were requested.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-busy={busy}><h2>Setup and prerequisites</h2>
    <p>Read-only detection of local tools, package metadata and launch configuration. Detection is not runtime validation. No installation, database changes or publishing are requested.</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>{busy?"Checking…":"Check prerequisites"}</button>
    <p role="status">{busy?"Checking local prerequisites…":error||(result?"Prerequisite inventory loaded. Runtime verification is still required.":"Not checked yet.")}</p>
    <p>The desktop check itself requires a working native backend bridge. If it is unavailable, run <code>python -m cliplard setup-diagnostics</code> in the intended local environment. Check the launch environment variables <code>CLIPLARD_PYTHON</code> and <code>CLIPLARD_DESKTOP_DATA_DIR</code> before retrying. Use disposable fixture data, not your only copy of real data.</p>
    {result?.groups.map(group=><article className="campaign" key={group.group}>
      <h3>{human(group.group)}</h3>
      <p>{group.status==="detected"?"Listed prerequisites detected":group.status==="unknown"?"Detection inconclusive":"Attention required"} — runtime not verified.</p>
      <dl>{group.checks.map(check=><div key={check.check}><dt>{human(check.check)}</dt>
        <dd>{human(check.state)}{(check.state!=="detected"||check.check==="configured_interpreter"||check.check==="configured_data_directory")&&<>. {help(check.check,result)}</>}</dd></div>)}</dl>
      <p>Remaining validation: {group.remaining.map(human).join("; ")}.</p>
    </article>)}
  </section>;
}
