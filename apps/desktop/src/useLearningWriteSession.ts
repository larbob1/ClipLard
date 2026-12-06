import {useRef,useState} from "react";
import {reviewLearningChange} from "./backend";
import {beginLearningWrite,settleLearningWrite,dismissLearningWrite,type LearningWriteSession,type LearningWriteRequest,type LearningReviewedChange,type LearningInventory} from "./learningInventoryContract";
export function useLearningWriteSession(){
  const [state,setState]=useState<LearningWriteSession>({state:"idle"}),current=useRef(state);
  function update(next:LearningWriteSession){current.current=next;setState(next);}
  async function submit(request:LearningWriteRequest,review:LearningReviewedChange,inventory:LearningInventory){
    const r=structuredClone(request),p=structuredClone(review),s=structuredClone(inventory);
    const pending=beginLearningWrite(current.current,r,p,s);
    if(!pending)return false;
    update(pending);
    try{update(settleLearningWrite(current.current,pending,await reviewLearningChange(r),r,s));}
    catch{update(settleLearningWrite(current.current,pending,null,r,s));}
    return true;
  }
  function dismiss(ack:boolean){
    const next=dismissLearningWrite(current.current,ack);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type LearningWriteController=ReturnType<typeof useLearningWriteSession>;
