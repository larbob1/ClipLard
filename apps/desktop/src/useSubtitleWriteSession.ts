import {useRef,useState} from "react";
import type {JournalRecoveryController} from "./JournalRecoveryPanel";
import {reviewSubtitleEditor,readTranslationRecovery} from "./backend";
import {beginSubtitleWrite,settleSubtitleWrite,beginSubtitleRecovery,settleSubtitleRecovery,resetSubtitleWrite,type SubtitleWriteSession,type SubtitleRecovery,type SubtitleWriteRequest,type SubtitleResult} from "./subtitleAuthoringContract";

// App lifetime only; retain exact digests, never persist the submitted text or retry.
export function useSubtitleWriteSession(journal:JournalRecoveryController){
  const [state,setState]=useState<SubtitleWriteSession>({state:"idle"});
  const current=useRef(state);
  const [recovery,setRecovery]=useState<SubtitleRecovery>({state:"idle"});
  const currentRecovery=useRef(recovery);
  function update(v:SubtitleWriteSession){current.current=v;setState(v);}
  function updateRecovery(v:SubtitleRecovery){currentRecovery.current=v;setRecovery(v);}
  async function submit(request:SubtitleWriteRequest,snapshot:SubtitleResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginSubtitleWrite(current.current,r,s);
    if(!pending)return false;
    const claim=journal.claim("subtitle");
    if(!claim)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleSubtitleWrite(current.current,pending,await reviewSubtitleEditor(r),s));}
    catch{update(settleSubtitleWrite(current.current,pending,null,s));}
    finally{journal.finish(claim);}
    return true;
  }
  async function inspect(){
    const owner=current.current,check=beginSubtitleRecovery(owner,currentRecovery.current);
    if(!check||owner.state!=="uncertain")return;
    updateRecovery(check);
    try{updateRecovery(settleSubtitleRecovery(current.current,currentRecovery.current,check,await readTranslationRecovery(owner.reference)));}
    catch{updateRecovery(settleSubtitleRecovery(current.current,currentRecovery.current,check,null));}
  }
  function reset(reviewed:boolean){
    const next=resetSubtitleWrite(current.current,currentRecovery.current,reviewed);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,reset,writeAvailable:journal.available("subtitle")};
}
export type SubtitleWriteController=ReturnType<typeof useSubtitleWriteSession>;
