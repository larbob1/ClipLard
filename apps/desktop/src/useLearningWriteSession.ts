import {useRef,useState} from "react";
import {reviewLearningChange,readLearningRecovery} from "./backend";
import {beginLearningWrite,settleLearningWrite,beginLearningRecovery,settleLearningRecovery,acknowledgeLearningRecovery,type LearningRecoverySession,type LearningWriteSession,type LearningWriteRequest,type LearningReviewedChange,type LearningInventory} from "./learningInventoryContract";
export function useLearningWriteSession(){
  const [state,setState]=useState<LearningWriteSession>({state:"idle"}),current=useRef(state);
  const [recovery,setRecovery]=useState<LearningRecoverySession>({state:"idle"}),currentRecovery=useRef(recovery);
  function updateRecovery(next:LearningRecoverySession){currentRecovery.current=next;setRecovery(next);}
  function update(next:LearningWriteSession){current.current=next;setState(next);}
  async function submit(request:LearningWriteRequest,review:LearningReviewedChange,inventory:LearningInventory){
    const r=structuredClone(request),p=structuredClone(review),s=structuredClone(inventory);
    const pending=beginLearningWrite(current.current,r,p,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleLearningWrite(current.current,pending,await reviewLearningChange(r),r,s));}
    catch{update(settleLearningWrite(current.current,pending,null,r,s));}
    return true;
  }
  async function inspect(){
    const owner=current.current,checking=beginLearningRecovery(owner,currentRecovery.current);
    if(!checking||owner.state!=="uncertain")return;
    updateRecovery(checking);
    try{updateRecovery(settleLearningRecovery(current.current,currentRecovery.current,checking,await readLearningRecovery(owner.reference)));}
    catch{updateRecovery(settleLearningRecovery(current.current,currentRecovery.current,checking,null));}
  }
  function dismiss(ack:boolean){
    const next=acknowledgeLearningRecovery(current.current,currentRecovery.current,ack);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type LearningWriteController=ReturnType<typeof useLearningWriteSession>;
