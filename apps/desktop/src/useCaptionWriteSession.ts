import {useState,useRef} from "react";
import {reviewCaptionEdit,readCaptionRecovery} from "./backend";
import {beginCaptionWrite,settleCaptionWrite,beginCaptionRecovery,settleCaptionRecovery,dismissCaptionSession,type CaptionWriteSession,type CaptionWriteRequest,type CaptionResult,type CaptionRecoverySession} from "./captionEditorContract";
export function useCaptionWriteSession(){
  const [state,setState]=useState<CaptionWriteSession>({state:"idle"}),current=useRef(state);
  const [recovery,setRecovery]=useState<CaptionRecoverySession>({state:"idle"}),currentRecovery=useRef(recovery);
  function updateRecovery(next:CaptionRecoverySession){currentRecovery.current=next;setRecovery(next);}
  function update(next:CaptionWriteSession){current.current=next;setState(next);}
  async function submit(request:CaptionWriteRequest,snapshot:CaptionResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginCaptionWrite(current.current,r,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleCaptionWrite(current.current,pending,await reviewCaptionEdit(r),s));}
    catch{update(settleCaptionWrite(current.current,pending,null,s));}
    return true;
  }
  async function inspect(){
    const owner=current.current,checking=beginCaptionRecovery(owner,currentRecovery.current);
    if(!checking||owner.state!=="uncertain")return;
    updateRecovery(checking);
    try{updateRecovery(settleCaptionRecovery(current.current,currentRecovery.current,checking,await readCaptionRecovery(owner.reference)));}
    catch{updateRecovery(settleCaptionRecovery(current.current,currentRecovery.current,checking,null));}
  }
  function dismiss(ack:boolean){
    const next=dismissCaptionSession(current.current,currentRecovery.current,ack);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type CaptionWriteController=ReturnType<typeof useCaptionWriteSession>;
