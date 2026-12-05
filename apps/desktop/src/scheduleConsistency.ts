const record=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const integer=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;
const id=(v:unknown)=>typeof v==='string'&&/^[0-9a-f]{32}$/.test(v);

// Called after structural validation; still reject malformed nested records.
export function validSchedulerConsistency(r:unknown):boolean{
  if(!record(r)||!record(r.supervisor)||!record(r.schedule)||!record(r.campaign_queue_records)||!record(r.cpu_admission_advisory)||!record(r.gpu_admission_advisory))return false;
  const s=r.supervisor,p=r.schedule,q=r.campaign_queue_records,cpu=r.cpu_admission_advisory,gpu=r.gpu_admission_advisory;
  const owned=s.state==='running'||s.state==='stopping'||s.state==='interrupted';
  if(owned?(!id(s.active_campaign_id)||s.active_campaign_id!==s.cursor):s.active_campaign_id!==null)return false;
  if(!integer(r.global_media_reservations)||!integer(r.global_admission_running_count)||!integer(q.discovery_running_leased)||r.global_admission_running_count-r.global_media_reservations<q.discovery_running_leased)return false;
  if(!integer(cpu.worker_limit)||cpu.worker_limit<1||cpu.worker_limit>8||cpu.worker_limit!==gpu.worker_limit||!Array.isArray(cpu.reasons)||!Array.isArray(gpu.reasons))return false;
  if(cpu.reasons.includes('worker_limit')!==(r.global_admission_running_count>=cpu.worker_limit)||!cpu.reasons.every(x=>(gpu.reasons as unknown[]).includes(x)))return false;
  if(!Array.isArray(p.reasons))return false;
  const inactive=r.campaign_paused===true||r.automation_mode==='manual';
  if(p.configured===null)return p.revision===null&&p.last_dispatch===null&&p.active_tasks===null&&p.local_time===null&&p.reasons.length===1&&p.reasons[0]==='schedule_unavailable';
  if(p.reasons.includes('schedule_unavailable')||p.reasons.includes('campaign_inactive')!==inactive)return false;
  if(p.configured===false)return p.revision===0&&p.last_dispatch===null&&p.active_tasks===null&&p.local_time===null&&p.reasons.length===Number(inactive);
  return p.configured===true&&integer(p.revision)&&p.revision>=1&&p.revision<=1000000&&integer(p.active_tasks)&&typeof p.local_time==='string';
}

export function validCalendarConsistency(r:unknown):boolean{
  if(!record(r)||!record(r.counts)||!Array.isArray(r.items)||!Array.isArray(r.daily_recorded_counts)||!integer(r.as_of)||!integer(r.total)||!integer(r.recorded_days)||!integer(r.days_exceeding_current_limit)||!integer(r.daily_post_limit)||!integer(r.counts.invalid_record))return false;
  const valid=r.total-r.counts.invalid_record,visible=new Map<string,number>(),dates=new Map<string,number>();
  if(valid<0||r.recorded_days>valid||(r.recorded_days===0)!==(valid===0))return false;
  for(const item of r.items){
    if(!record(item)||typeof item.state!=='string')return false;
    const n=(visible.get(item.state)??0)+1;visible.set(item.state,n);
    const total=r.counts[item.state];if(!integer(total)||n>total)return false;
    if(item.state==='invalid_record')continue;
    if(!integer(item.attempt_count)||item.attempt_count>3||!integer(item.scheduled_at)||typeof item.local_time!=='string'||!Array.isArray(item.recorded_blockers))return false;
    const last=item.last_attempt_state,retry=item.retry_at,retryable=last==='not_found'||last==='rate_limited';
    if(retryable?!integer(retry):retry!==null)return false;
    if((item.attempt_count===0)!==(last===null))return false;
    if(last!==null&&!retryable&&last!=='pending'&&last!=='ambiguous'&&last!=='accepted'&&last!=='rejected')return false;
    const blockers=[...(r.campaign_paused===true?['campaign_paused']:[]),...(item.account_health!=='mock_ready'?['mock_account_not_ready']:[])];
    if(blockers.length!==item.recorded_blockers.length||!blockers.every((b,i)=>b===(item.recorded_blockers as unknown[])[i]))return false;
    if(item.state!=='clock_regressed'){
      const expected=last===null?(r.as_of<item.scheduled_at?'future':'due_unstarted'):last==='pending'||last==='ambiguous'?'reconciliation_required':last==='accepted'?'accepted_fixture':last==='rejected'?'rejected_fixture':item.attempt_count===3?'retry_exhausted':integer(retry)&&r.as_of>=retry?'retry_window_open':'cooldown';
      if(item.state!==expected||(last!==null&&r.as_of<item.scheduled_at))return false;
    }
    const day=item.local_time.slice(0,10);dates.set(day,(dates.get(day)??0)+1);
  }
  let sum=0,over=0;const seen=new Set<string>();
  for(const d of r.daily_recorded_counts){
    if(!record(d)||typeof d.local_date!=='string'||seen.has(d.local_date)||!integer(d.reservations))return false;
    const n=dates.get(d.local_date);if(n===undefined||d.reservations<n||d.exceeds_current_limit!==(d.reservations>r.daily_post_limit))return false;
    seen.add(d.local_date);sum+=d.reservations;over+=Number(d.exceeds_current_limit);
  }
  const unseen=r.recorded_days-seen.size;
  return seen.size===dates.size&&unseen>=0&&sum+unseen<=valid&&over<=r.days_exceeding_current_limit&&r.days_exceeding_current_limit<=over+unseen&&(unseen!==0||sum===valid);
}
