import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {matchesClampedPage:matches,densePageRows:dense}=await loadContract(new URL("../src/legacyPageContract.ts",import.meta.url));
for(const [requested,page,total] of [[0,0,0],[40000,0,0],[4,1,26],[1,1,26],[0,0,100],[3,3,100],[4,3,100],[40000,40000,1000001]])assert.equal(matches(requested,page,total,25),true);
for(const [requested,page,total,size] of [[1,0,26,25],[0,1,26,25],[2,0,26,25],[1,1,25,25],[0,0,0,24],[0,0,-1,25],[40001,0,0,25],[true,0,0,25],[1.5,1,50,25],[0,0,Infinity,25],[0,0,Number.MAX_SAFE_INTEGER+1,25],[0,"0",0,25],[0,0,0,"25"]])assert.equal(matches(requested,page,total,size),false);
for(const value of [[],[{}],Array.from({length:25},()=>({}))])assert.equal(dense(value),true);
for(const value of [null,{},new Array(1),[{},,{}],Array.from({length:26},()=>({}))])assert.equal(dense(value),false);
console.log("Legacy clamped pagination and dense row boundary assertions passed");
