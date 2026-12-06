// Advisory navigation only. Counts are global records, not eligibility or readiness.
export type OnboardingStep="checking"|"setup"|"campaign"|"discovery"|"review";
export function onboardingStep(loading:boolean,status:{campaign_count:number;source_videos:number}|null):OnboardingStep{
  if(loading)return "checking";
  if(status===null)return "setup";
  if(status.campaign_count===0)return "campaign";
  if(status.source_videos===0)return "discovery";
  return "review";
}
