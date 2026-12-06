import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {platforms,parseAccountSnapshot:S,parseAccountChange:C,validAccountChange:V,canChangeAccount:A}=await loadContract(new URL("../src/mockAccountContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32);
const row={id:a,platform:"youtube",state:"disconnected",health:"disconnected",revision:1,updated_at:10,expires_at:null,simulated:true,eligibility_verified:false,publishing_enabled:false};
const auth={...row,state:"authorized",health:"mock_ready",revision:2,updated_at:20,expires_at:3620};
const caps=platforms.map(platform=>({platform,mock_authorization:true,mock_preview:true,live_connection:false,live_publication:false,eligibility_verified:false}));
const value={schema_version:1,accounts:[row],capabilities:caps,capacity:100,as_of:20,simulated:true,publishing_enabled:false};
assert.deepEqual(S(value).accounts,[row]);
assert.notEqual(S(value).accounts[0],row);
assert.deepEqual(S({...value,accounts:[]}).accounts,[]);
assert.deepEqual(S({...value,accounts:[auth]}).accounts,[auth]);
assert.equal(S({...value,as_of:3620,accounts:[{...auth,health:"expired"}]}).accounts[0].health,"expired");
assert.equal(S({...value,as_of:9,accounts:[{...row,health:"clock_regressed"}]}).accounts[0].health,"clock_regressed");
assert.equal(S({...value,accounts:[{...row,platform:"facebook",id:b},row]}).accounts.length,2);
for(const bad of [{...value,extra:"private"},{...value,as_of:4102441201},{...value,publishing_enabled:true},{...value,accounts:[row,row]},
 {...value,accounts:[row,{...row,platform:"facebook",id:b}]},{...value,accounts:[{...row,platform:"facebook"},row]},
 {...value,accounts:[{...row,token:"secret"}]},{...value,accounts:[{...row,eligibility_verified:true}]},
 {...value,accounts:[{...row,revision:0}]},{...value,accounts:[{...row,expires_at:20}]},
 {...value,accounts:[{...auth,health:"expired"}]},{...value,accounts:[{...row,health:"clock_regressed"}]},
 {...value,capabilities:[...caps].reverse()},{...value,capabilities:caps.map(c=>({...c,extra:true}))},
 {...value,capabilities:caps.map(c=>({...c,live_connection:true}))}])assert.throws(()=>S(bad));
const create={action:"create",platform:"youtube",confirmed:true};
const authorize={action:"authorize",id:a,revision:1,confirmed:true};
assert.deepEqual(C(row,create),row);
assert.deepEqual(C(auth,authorize),auth);
for(const bad of [{...create,confirmed:false},{...create,token:"secret"},{...authorize,revision:1000000},
 {...authorize,id:"bad"},{...authorize,action:"connect"}])assert.equal(V(bad),false);
for(const bad of [{...auth,id:b},{...auth,revision:3},{...auth,health:"expired"},{...auth,expires_at:3621},
 {...auth,updated_at:4102441201,expires_at:4102444800},{...auth,publishing_enabled:true}])assert.throws(()=>C(bad,authorize));
assert.equal(A(row,"authorize"),true);
assert.equal(A(row,"refresh"),false);
assert.equal(A(auth,"refresh"),true);
assert.equal(A(auth,"disconnect"),true);
assert.equal(A(auth,"revoke"),true);
assert.equal(A({...auth,health:"clock_regressed"},"revoke"),false);
assert.equal(A({...row,revision:1000000},"authorize"),false);
assert.equal(A({...row,state:"revoked",health:"revoked"},"revoke"),false);
console.log("Mock account contract assertions passed");
