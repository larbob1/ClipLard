import {useRef,useState} from "react";
import {reviewBrandingEdit,readBrandingRecovery} from "./backend";
import {beginBrandingWrite,settleBrandingWrite,beginBrandingRecovery,settleBrandingRecovery,dismissBrandingSession,type BrandingWriteSession,type BrandingSaveRequest,type BrandingEditorResult,type BrandingRecoverySession} from "./brandingInventoryContract";
export function useBrandingWriteSession(){
  const [state,setState]=useState<BrandingWriteSession>({state:"idle"}),current=useRef(state);
  const [recovery,setRecovery]=useState<BrandingRecoverySession>({state:"idle"}),currentRecovery=useRef(recovery);
  function updateRecovery(next:BrandingRecoverySession){currentRecovery.current=next;setRecovery(next);}
  function update(next:BrandingWriteSession){current.current=next;setState(next);}
  async function submit(request:BrandingSaveRequest,prepared:BrandingEditorResult){
    const r=structuredClone(request),p=structuredClone(prepared),pending=beginBrandingWrite(current.current,r,p);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleBrandingWrite(current.current,pending,await reviewBrandingEdit(r),p));}
    catch{update(settleBrandingWrite(current.current,pending,null,p));}
    return true;
  }
  async function inspect(){
    const owner=current.current,checking=beginBrandingRecovery(owner,currentRecovery.current);
    if(!checking||owner.state!=="uncertain")return;
    updateRecovery(checking);
    try{updateRecovery(settleBrandingRecovery(current.current,currentRecovery.current,checking,await readBrandingRecovery(owner.reference)));}
    catch{updateRecovery(settleBrandingRecovery(current.current,currentRecovery.current,checking,null));}
  }
  function dismiss(ack:boolean){
    const next=dismissBrandingSession(current.current,currentRecovery.current,ack);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type BrandingWriteController=ReturnType<typeof useBrandingWriteSession>;
