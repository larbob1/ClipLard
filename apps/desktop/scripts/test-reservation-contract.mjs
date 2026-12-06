import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {parseUtcReservationTime:T,validReservationLocalTime:L,validReservationZone:Z,makeReservationSelection:S,parseReservationPlan:P,matchesReservationPlan:M,canonicalReservationPlan:C,parseReservationReceipt:R,reservationConfirmationReady:Q,beginReservationSession:B,settleReservationSession:F,resetReservationSession:X,slotRecoveryReference:Y,validSlotRecoveryReference:V,parseSlotRecovery:PR,beginSlotRecovery:BR,settleSlotRecovery:SR,parseRecordedAttemptDetail:AD,calendarAttemptReference:AR}=await loadContract(new URL("../src/reservationContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32),c="c".repeat(32),h="a".repeat(64);
const d={id:a,campaign_id:b,clip_id:c,account_id:c,platform:"youtube",payload_sha256:h,created_at:20,metadata:{title:"Example",description:""}};
assert.equal(T("1970-01-01T00:10"),600);
assert.equal(T("1970-01-01T00:10:00"),600);
assert.equal(T("2100-01-01T00:00"),4102444800);
for(const value of ["1970-02-30T00:00","1970-01-01T24:00","1970-01-01T00:00Z","1970-01-01T00:00\n","1969-12-31T23:59","2100-01-01T00:01","1970-01-01T00:00:60","1970-01-01 00:00"])assert.equal(T(value),null);
assert.equal(Z("UTC"),true);
for(const zone of ["","UTC\n","../UTC","a//b","invalid/zone","+02:00"])assert.equal(Z(zone),false);
assert.equal(L(600,"UTC","1970-01-01T00:10:00+00:00"),true);
assert.equal(L(600,"UTC","1970-01-01T01:10:00+01:00"),false);
assert.equal(L(600,"UTC","1970-01-01T00:11:00+00:00"),false);
assert.equal(L(600,"UTC","1970-01-01T00:10:00+00:00\n"),false);
const fall1=Date.parse("2026-11-01T05:30:00Z")/1000,fall2=fall1+3600;
assert.equal(L(fall1,"America/New_York","2026-11-01T01:30:00-04:00"),true);
assert.equal(L(fall2,"America/New_York","2026-11-01T01:30:00-05:00"),true);
assert.equal(L(fall1,"America/New_York","2026-11-01T01:30:00-05:00"),false);
const s=S(d,"1970-01-01T00:10","UTC","300");
assert.equal(s.scheduled_at,600);
for(const spacing of ["0","59","86401","0300","3e2","300\n"," 300"])assert.equal(S(d,"1970-01-01T00:10","UTC",spacing),null);
const fields={...s,export_provenance_sha256:h,account_id:c,platform:"youtube",account_revision:2,local_time:"1970-01-01T00:10:00+00:00",daily_post_limit:1,daily_recorded_count:0,calendar_count:0,calendar_sha256:h};
const canonical=JSON.stringify(Object.fromEntries(Object.keys(fields).sort().map(k=>[k,fields[k]])));
const hash=createHash("sha256").update(canonical).digest("hex");
const raw={schema_version:1,...fields,plan_sha256:hash,observed_at:20,read_only:true,simulated:true,reservation_written:false,dispatch_performed:false,publication_permission_verified:false,published:false,publishing_enabled:false};
const p=P(raw,s,d);
assert.equal(C(p),canonical);
assert.equal(M(s,d,p),true);
assert.equal(M({...s,spacing_seconds:60},d,p),false);
for(const bad of [{...raw,extra:"path"},{...raw,account_id:a},{...raw,platform:"tiktok"},{...raw,draft_sha256:"b".repeat(64)},{...raw,scheduled_at:601},{...raw,local_time:"1970-01-01T01:10:00+01:00"},{...raw,daily_recorded_count:1},{...raw,calendar_count:1000},{...raw,observed_at:601},{...raw,observed_at:19},{...raw,account_revision:0},{...raw,reservation_written:true},{...raw,dispatch_performed:true}])assert.throws(()=>P(bad,s,d));
const slot={draft_id:a,campaign_id:b,account_id:c,scheduled_at:600,timezone:"UTC",local_time:p.local_time,spacing_seconds:300,created_at:21,simulated:true,published:false,publishing_enabled:false};
const receipt={schema_version:1,slot,draft_sha256:h,plan_sha256:hash,reservation_written:true,simulated:true,dispatch_performed:false,publication_permission_verified:false,published:false,publishing_enabled:false};
assert.equal(R(receipt,s,d,p).slot.created_at,21);
for(const bad of [{...receipt,published:true},{...receipt,plan_sha256:h},{...receipt,slot:{...slot,scheduled_at:601}},{...receipt,slot:{...slot,account_id:b}},{...receipt,slot:{...slot,created_at:19}},{...receipt,slot:{...slot,created_at:601}},{...receipt,slot:{...slot,extra:"path"}}])assert.throws(()=>R(bad,s,d,p));
console.log("Reservation contract and UTC/DST assertions passed");

const idle={state:"idle"};
assert.equal(Q(s,d,p,true,false),true);
assert.equal(Q(s,d,p,false,false),false);
assert.equal(Q(s,d,p,true,true),false);
assert.equal(Q({...s,scheduled_at:601},d,p,true,false),false);
assert.equal(Q(null,d,p,true,false),false);
assert.equal(B(idle,s,d,p,false),null);
const pending=B(idle,s,d,p,true);
assert.equal(pending.state,"pending");
assert.equal(Object.hasOwn(pending.reference,"metadata"),false);
assert.equal(B(pending,s,d,p,true),null);
assert.equal(X(pending,{state:"idle"},true),pending);
assert.equal(F(pending,{...pending},R(receipt,s,d,p)),pending);
const uncertain=F(pending,pending,null);
assert.equal(uncertain.state,"uncertain");
assert.equal(B(uncertain,s,d,p,true),null);
assert.equal(X(uncertain,{state:"idle"},false),uncertain);
assert.equal(X(uncertain,{state:"idle"},true),uncertain);
const saved=F(pending,pending,R(receipt,s,d,p));
assert.equal(saved.state,"saved");
assert.equal(saved.created_at,21);
assert.equal(B(saved,s,d,p,true),null);
assert.deepEqual(X(saved,{state:"idle"},false),idle);
assert.equal(F(pending,pending,{...R(receipt,s,d,p),plan_sha256:h}).state,"uncertain");
assert.equal(F(idle,pending,null),idle);
console.log("21 reservation confirmation and session assertions passed");

assert.equal(pending.reference.export_provenance_sha256,h);
const rr=Y(pending.reference);
assert.equal(V(rr),true);
assert.equal(Object.hasOwn(rr,"plan_sha256"),false);
assert.equal(Object.hasOwn(rr,"account_revision"),false);
const recorded={draft_sha256:h,export_provenance_sha256:h,platform:"youtube",slot};
const recoveryRaw={schema_version:1,reference:rr,state:"matching",record:recorded,read_only:true,simulated:true,draft_payload_integrity_checked:true,
reservation_attempt_verified:false,absence_proves_failure:false,media_integrity_checked:false,local_eligibility_checked:false,account_readiness_checked:false,attempt_history_checked:false,
reservation_written:false,dispatch_performed:false,publication_permission_verified:false,published:false,publishing_enabled:false};
const matching=PR(recoveryRaw,rr);
assert.equal(matching.state,"matching");
assert.equal(matching.record.slot.created_at,21);
assert.equal(Object.hasOwn(matching.record.slot,"simulated"),false);
assert.deepEqual(PR({...recoveryRaw,state:"absent",record:null},rr),{reference:rr,state:"absent",record:null});
assert.equal(PR({...recoveryRaw,state:"conflicting",record:{...recorded,slot:{...slot,spacing_seconds:60}}},rr).state,"conflicting");
for(const bad of [{...recoveryRaw,state:"conflicting"},{...recoveryRaw,state:"absent"},{...recoveryRaw,reference:{...rr,account_id:b}},
{...recoveryRaw,record:{...recorded,platform:"tiktok"}},{...recoveryRaw,record:{...recorded,slot:{...slot,account_id:b}}},
{...recoveryRaw,record:{...recorded,slot:{...slot,local_time:"1970-01-01T01:10:00+01:00"}}},
{...recoveryRaw,record:{...recorded,slot:{...slot,created_at:601}}},{...recoveryRaw,record:{...recorded,slot:{...slot,path:"private"}}},
{...recoveryRaw,reservation_attempt_verified:true},{...recoveryRaw,absence_proves_failure:true},{...recoveryRaw,attempt_history_checked:true},
{...recoveryRaw,reservation_written:true},{...recoveryRaw,dispatch_performed:true},{...recoveryRaw,publishing_enabled:true}])assert.throws(()=>PR(bad,rr));
const idleCheck={state:"idle"};
assert.equal(BR(idle,idleCheck),null);
assert.equal(BR(pending,idleCheck),null);
const checking=BR(uncertain,idleCheck);
assert.equal(checking.state,"checking");
assert.equal(BR(uncertain,checking),null);
assert.equal(SR(uncertain,checking,{...checking},matching),checking);
assert.equal(SR(idle,checking,checking,matching),checking);
assert.equal(SR(uncertain,checking,checking,null).state,"unavailable");
const observed=SR(uncertain,checking,checking,matching);
assert.equal(observed.state,"observed");
assert.equal(observed.owner,uncertain);
assert.equal(X(uncertain,checking,true),uncertain);
assert.equal(X(uncertain,SR(uncertain,checking,checking,null),true),uncertain);
assert.equal(X(uncertain,observed,false),uncertain);
assert.equal(X(uncertain,{...observed,owner:{...uncertain}},true),uncertain);
assert.deepEqual(X(uncertain,observed,true),idle);
const absentResetObservation=SR(uncertain,checking,checking,{reference:rr,state:"absent",record:null});
assert.equal(X(uncertain,absentResetObservation,false),uncertain);
assert.deepEqual(X(uncertain,absentResetObservation,true),idle);
assert.equal(uncertain.state,"uncertain");
assert.equal(BR(uncertain,observed).state,"checking");
console.log("Reservation recovery projection and ownership assertions passed");

const attemptRaw={schema_version:1,reference:rr,slot,as_of:731,attempts:[
  {attempt:1,state:"rate_limited",started_at:600,updated_at:610,retry_at:730},
  {attempt:2,state:"ambiguous",started_at:730,updated_at:731,retry_at:null}
],attempt_count:2,state:"ambiguous",clock_regressed:false,requires_reconciliation:true,
read_only:true,simulated:true,attempt_history_checked:true,draft_payload_integrity_checked:true,
media_integrity_checked:false,account_readiness_checked:false,local_eligibility_checked:false,retry_authorized:false,
reconciliation_performed:false,dispatch_performed:false,platform_contacted:false,publication_permission_verified:false,published:false,publishing_enabled:false};
const detail=AD(attemptRaw,rr);
assert.equal(detail.attempt_count,2);
assert.equal(detail.attempts[0].retry_at,730);
assert.equal(Object.hasOwn(detail,"retry_authorized"),false);
assert.equal(AD({...attemptRaw,as_of:730,clock_regressed:true},rr).clock_regressed,true);
assert.equal(AD({...attemptRaw,attempts:[],attempt_count:0,state:"not_started",requires_reconciliation:false},rr).state,"not_started");
const [first,second]=attemptRaw.attempts;
for(const bad of [
  {...attemptRaw,reference:{...rr,draft_sha256:"b".repeat(64)}},
  {...attemptRaw,slot:{...slot,spacing_seconds:301}},
  {...attemptRaw,slot:{...slot,local_time:"1970-01-01T01:10:00+01:00"}},
  {...attemptRaw,as_of:730},{...attemptRaw,attempt_count:3},{...attemptRaw,state:"accepted"},{...attemptRaw,requires_reconciliation:false},
  {...attemptRaw,attempts:[first,{...second,attempt:3}]},
  {...attemptRaw,attempts:[{...first,started_at:599},second]},
  {...attemptRaw,attempts:[{...first,retry_at:669},second]},
  {...attemptRaw,attempts:[first,{...second,started_at:729}]},
  {...attemptRaw,attempts:[{...first,state:"accepted",retry_at:null},second]},
  {...attemptRaw,attempts:[first,{...second,retry_at:800}]},
  {...attemptRaw,attempts:[first,{...second,idempotency_key:h}]},
  {...attemptRaw,attempts:[first,second,second,second],attempt_count:4},
  {...attemptRaw,retry_authorized:true},{...attemptRaw,platform_contacted:true},
  {...attemptRaw,attempt_history_checked:false},{...attemptRaw,published:true},
  {...attemptRaw,account_readiness_checked:true},{...attemptRaw,extra:"path"}
])assert.throws(()=>AD(bad,rr));
console.log("Recorded publication attempt detail scope and history assertions passed");

const calendarAttemptRow={state:"cooldown",draft_id:rr.draft_id,platform:rr.platform,scheduled_at:rr.scheduled_at,timezone:rr.timezone,local_time:slot.local_time,attempt_reference:rr};
assert.deepEqual(AR(rr.campaign_id,calendarAttemptRow),rr);
assert.notEqual(AR(rr.campaign_id,calendarAttemptRow),rr);
for(const row of [{...calendarAttemptRow,state:"invalid_record"},{...calendarAttemptRow,draft_id:b},{...calendarAttemptRow,platform:"tiktok"},
{...calendarAttemptRow,scheduled_at:601},{...calendarAttemptRow,timezone:"America/New_York"},{...calendarAttemptRow,local_time:"1970-01-01T01:10:00+01:00"},
{...calendarAttemptRow,attempt_reference:{...rr,extra:"path"}},{...calendarAttemptRow,attempt_reference:null}])assert.equal(AR(rr.campaign_id,row),null);
assert.equal(AR(c,calendarAttemptRow),null);
console.log("Calendar attempt reference selection assertions passed");

const foreignRecoveryReference={...rr,scheduled_at:rr.scheduled_at+60};
const foreignRecoveryResult=PR({...recoveryRaw,reference:foreignRecoveryReference,state:"absent",record:null},foreignRecoveryReference);
assert.equal(SR(uncertain,checking,checking,foreignRecoveryResult).state,"unavailable");
assert.equal(X(uncertain,{...observed,result:foreignRecoveryResult},true),uncertain);
assert.equal(SR(uncertain,checking,checking,{state:"absent",record:null}).state,"unavailable");
assert.equal(X(uncertain,{...observed,result:{state:"absent",record:null}},true),uncertain);
assert.notEqual(matching.reference,rr);
assert.deepEqual(matching.reference,rr);
