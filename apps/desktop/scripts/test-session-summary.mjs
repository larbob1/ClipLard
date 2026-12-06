import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {sessionSummary}=await loadContract(new URL("../src/sessionSummary.ts",import.meta.url));
const labels={"draft":"Draft creation","reservation":"Reservation","metadata":"Metadata revision","subtitle":"Subtitle revision","subtitleExport":"Subtitle export","timeline":"Timeline revision","caption":"Caption revision","branding":"Branding revision","learning":"Synthetic learning","metadataImport":"Metadata import"};
const idle=Object.fromEntries(Object.keys(labels).map(k=>[k,"idle"]));
assert.equal(sessionSummary(idle),"No active local write sessions.");
for(const [key,label] of Object.entries(labels)){
  for(const [state,prefix] of [["uncertain","Unverified; review recorded state before another attempt"],["pending","Awaiting result"],["verified","Local receipt recorded"],["saved","Local receipt recorded"]]){
    assert.equal(sessionSummary({...idle,[key]:state}),prefix+": "+label+".");
  }
}
assert.equal(sessionSummary({...idle,draft:"saved",metadata:"uncertain",subtitle:"pending",branding:"uncertain"}),"Unverified; review recorded state before another attempt: Metadata revision, Branding revision. Awaiting result: Subtitle revision. Local receipt recorded: Draft creation.");
assert.equal(sessionSummary({...idle,unknown:"uncertain",privatePath:"private fixture"}),"No active local write sessions.");
assert.equal(sessionSummary({...idle,draft:"pending"}),"Awaiting result: Draft creation.");
assert.equal(sessionSummary({...idle,draft:"uncertain"}),"Unverified; review recorded state before another attempt: Draft creation.");
assert.equal(sessionSummary({...idle,draft:"saved"}),"Local receipt recorded: Draft creation.");
assert.equal(sessionSummary(idle),"No active local write sessions.");
console.log("47 fixed-label session summary assertions passed");
