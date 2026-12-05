// Exact arithmetic for bounded, assumed inspection costs; not measured energy.
const integer=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
const record=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
export function validInspectionCoverage(v:unknown,windowSeconds:number):boolean{
  if(!record(v)||!record(v.run_counts)||!integer(windowSeconds)||windowSeconds<1||windowSeconds>31*86400)return false;
  const r=v.run_counts,c=v.covered_wall_seconds,s=v.summed_wall_seconds,n=v.known_interval_count,z=v.zero_resolution_runs;
  if(!integer(r.completed)||!integer(r.failed)||!integer(r.running)||!integer(c)||!integer(s)||!integer(n)||!integer(z))return false;
  return r.completed+r.failed+r.running<=10000&&n+z===r.completed+r.failed&&
    c<=windowSeconds&&c<=s&&s<=n*windowSeconds&&s>=n&&(n===0?c===0&&s===0:c>0);
}
export function costEstimateMatches(seconds:number,low:number,high:number,rate:number,v:unknown):boolean{
  if(!integer(seconds)||seconds<1||seconds>31*86400||!integer(low)||!integer(high)||low>high||high>5000||
    !integer(rate)||rate>100000000||!record(v))return false;
  const round=(n:bigint,d:bigint)=>Number((n+d/2n)/d);
  const energy=(watts:number)=>round(BigInt(seconds)*BigInt(watts)*10n,36n);
  const cost=(watts:number)=>round(BigInt(seconds)*BigInt(watts)*BigInt(rate),3600000n);
  return v.energy_mwh_low===energy(low)&&v.energy_mwh_high===energy(high)&&
    v.cost_microunits_low===cost(low)&&v.cost_microunits_high===cost(high);
}
