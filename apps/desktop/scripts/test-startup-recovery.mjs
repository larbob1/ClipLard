import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {recoveryKinds:kinds,parseStartupRecoveryInventory:parse,observeStartupRecovery:observe,startupRecoveryBlocks:blocks}=await loadContract(new URL("../src/startupRecoveryContract.ts",import.meta.url));
assert.equal(kinds.length,10);
assert.equal(new Set(kinds).size,10);
const empty=Object.fromEntries(kinds.map(k=>[k,0]));
const raw={schema_version:1,journal_initialized:true,complete_inventory_checked:true,read_only:true,write_authorized:false,retry_authorized:false,publishing_enabled:false,inventory:empty};
assert.deepEqual(parse(raw),empty);
assert.notEqual(parse(raw),empty);
for(const kind of kinds){
  assert.equal(blocks({state:"loading"},kind),true);
  assert.equal(blocks({state:"unavailable"},kind),true);
  assert.equal(blocks(observe(raw),kind),false);
  const active=observe({...raw,inventory:{...empty,[kind]:1}});
  for(const other of kinds)assert.equal(blocks(active,other),other===kind);
  const missing={...empty};delete missing[kind];
  for(const bad of [missing,{...empty,[kind]:2},{...empty,[kind]:-1},{...empty,[kind]:true},{...empty,[kind]:"0"},{...empty,[kind]:null}]){
    assert.throws(()=>parse({...raw,inventory:bad}));
    assert.equal(blocks(observe({...raw,inventory:bad}),kind),true);
  }
}
for(const bad of [null,[],{}, {...raw,schema_version:true},{...raw,journal_initialized:false},{...raw,complete_inventory_checked:false},{...raw,read_only:false},{...raw,write_authorized:true},{...raw,retry_authorized:true},{...raw,publishing_enabled:true},{...raw,inventory:{...empty,unknown:0}},{...raw,reference:"private"}]){
  assert.throws(()=>parse(bad));
  for(const kind of kinds)assert.equal(blocks(observe(bad),kind),true);
}
assert.equal(blocks(observe(raw),"unknown"),true);
assert.equal(blocks({state:"observed",inventory:{...empty,draft:2}},"metadata"),true);
console.log("Startup journal barrier, all ten kinds and malformed/unavailable inventory assertions passed");
