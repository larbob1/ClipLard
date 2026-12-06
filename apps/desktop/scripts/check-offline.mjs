// Source-only validation using an already installed compiler. No package installs,
// shell execution, native IPC, Vite, real accounts, or user database access.
import {spawnSync} from "node:child_process";
import {fileURLToPath} from "node:url";
const args=process.argv.slice(2);
const contractsOnly=args.length===1&&args[0]==="--contracts-only";
if(args.length&&!contractsOnly)throw Error("Invalid offline validation selection");
const mode=contractsOnly?"node-strip":"compiler";
if(contractsOnly&&Number(process.versions.node.split(".")[0])<24)throw Error("Node contract mode requires Node 24+");
const compilerVersion=contractsOnly?null:(await import("./typescript-loader.mjs")).default.version;

const scripts=[
  "check-source.mjs",
  "check-backend-types.mjs",
  "test-cost-contract.mjs",
  "test-review-contract.mjs",
  "test-setup-contract.mjs",
  "test-onboarding.mjs",
  "test-campaign-review-selection.mjs",
  "test-schedule-consistency.mjs",
  "test-clip-consistency.mjs",
  "test-clip-references.mjs",
  "test-draft-inventory.mjs",
  "test-draft-review.mjs",
  "test-mock-account-contract.mjs",
  "test-export-compatibility.mjs",
  "test-draft-create.mjs",
  "test-reservation-contract.mjs",
  "test-metadata-authoring.mjs",
  "test-metadata-recovery.mjs",
  "test-subtitle-authoring.mjs",
  "test-translation-recovery.mjs",
  "test-transcript-quality.mjs",
  "test-metadata-import.mjs",
  "test-metadata-library.mjs",
  "test-timeline-editor.mjs",
  "test-caption-editor.mjs",
  "test-branding-inventory.mjs",
  "test-learning-inventory.mjs",
  "test-legacy-page-contract.mjs",
  "test-session-summary.mjs",
  "test-startup-recovery.mjs",
  "test-journal-recovery.mjs",
  "test-expanded-journal.mjs",
  "test-six-kind-journal.mjs",
  "test-queue-contract.mjs",
  "test-long-run-contract.mjs",
  "test-attempt-evidence-contract.mjs",
  "test-execution-observation-contract.mjs",
  "test-long-highlight-contract.mjs",
  "test-highlight-timeline.mjs"
];
const selected=contractsOnly?scripts.filter(s=>s.startsWith("test-")):scripts;
const results=[];
console.log(JSON.stringify({node_version:process.versions.node,compiler_version:compilerVersion,execution_mode:mode,
  validation_scope:contractsOnly?"isolated_runtime_contracts":"source_and_isolated_contracts",suite_count:selected.length}));
for(const script of selected){
  console.log("Running "+script);
  const result=spawnSync(process.execPath,[fileURLToPath(new URL(script,import.meta.url))],
    {stdio:"inherit",timeout:120000,shell:false,windowsHide:true,
      env:{...process.env,CLIPLARD_CONTRACT_MODE:mode}});
  const passed=result.status===0&&!result.error&&!result.signal;
  results.push({script,status:passed?"passed":"failed",exit_code:result.status,
    signal:result.signal??null,launch_error:result.error?.code??null});
}
const passed=results.filter(r=>r.status==="passed").length;
console.log(JSON.stringify({node_version:process.versions.node,compiler_version:compilerVersion,execution_mode:mode,
  results,passed,failed:results.length-passed,compiler_suites_requested:!contractsOnly,
  compiler_suites_blocked:contractsOnly?["check-source.mjs","check-backend-types.mjs"]:[],react_typecheck_performed:false,
  real_tauri_types_checked:false,native_build_performed:false,installation_performed:false},null,2));
if(passed!==results.length)process.exitCode=1;
