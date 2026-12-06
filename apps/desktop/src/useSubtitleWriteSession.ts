import {useRef,useState} from "react";
import {reviewSubtitleEditor} from "./backend";
import {beginSubtitleWrite,settleSubtitleWrite,beginSubtitleRecovery,settleSubtitleRecovery,resetSubtitleWrite,type SubtitleWriteSession,type SubtitleRecovery,type SubtitleWriteRequest,type SubtitleResult} from "./subtitleAuthoringContract";

// App lifetime only; retain exact digests, never persist the submitted text or retry.
export function useSubtitleWriteSession(){
  const [state,setState]=useState<SubtitleWriteSession>({state:"idle"});
  const current=useRef(state);
  const [recovery,setRecovery]=useState<SubtitleRecovery>({state:"idle"});
  const currentRecovery=useRef(recovery);
  function update(v:SubtitleWriteSession){current.current=v;setState(v);}
  function updateRecovery(v:SubtitleRecovery){currentRecovery.current=v;setRecovery(v);}
  async function submit(request:SubtitleWriteRequest,snapshot:SubtitleResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginSubtitleWrite(current.current,r,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleSubtitleWrite(current.current,pending,await reviewSubtitleEditor(r),s));}
    catch{update(settleSubtitleWrite(current.current,pending,null,s));}
    return true;
  }
  async function inspect(){
    const owner=current.current,check=beginSubtitleRecovery(owner,currentRecovery.current);
    if(!check||owner.state!=="uncertain")return;
    updateRecovery(check);
    const {campaign_id,clip_id,target_language}=owner.reference;
    try{updateRecovery(settleSubtitleRecovery(current.current,currentRecovery.current,check,await reviewSubtitleEditor({mode:"open",campaign_id,clip_id,target_language})));}
    catch{updateRecovery(settleSubtitleRecovery(current.current,currentRecovery.current,check,null));}
  }
  function reset(reviewed:boolean){
    const next=resetSubtitleWrite(current.current,currentRecovery.current,reviewed);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,reset};
}
export type SubtitleWriteController=ReturnType<typeof useSubtitleWriteSession>;
