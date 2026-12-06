import {useState,useRef} from "react";
import {reviewCaptionEdit} from "./backend";
import {beginCaptionWrite,settleCaptionWrite,dismissCaptionWrite,type CaptionWriteSession,type CaptionWriteRequest,type CaptionResult} from "./captionEditorContract";
export function useCaptionWriteSession(){
  const [state,setState]=useState<CaptionWriteSession>({state:"idle"}),current=useRef(state);
  function update(next:CaptionWriteSession){current.current=next;setState(next);}
  async function submit(request:CaptionWriteRequest,snapshot:CaptionResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginCaptionWrite(current.current,r,s);
    if(!pending)return false;
    update(pending);
    try{update(settleCaptionWrite(current.current,pending,await reviewCaptionEdit(r),s));}
    catch{update(settleCaptionWrite(current.current,pending,null,s));}
    return true;
  }
  function dismiss(ack:boolean){
    const next=dismissCaptionWrite(current.current,ack);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type CaptionWriteController=ReturnType<typeof useCaptionWriteSession>;
