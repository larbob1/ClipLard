import {useRef,useState} from "react";
import {reviewBrandingEdit} from "./backend";
import {beginBrandingWrite,settleBrandingWrite,dismissBrandingWrite,type BrandingWriteSession,type BrandingSaveRequest,type BrandingEditorResult} from "./brandingInventoryContract";
export function useBrandingWriteSession(){
  const [state,setState]=useState<BrandingWriteSession>({state:"idle"}),current=useRef(state);
  function update(next:BrandingWriteSession){current.current=next;setState(next);}
  async function submit(request:BrandingSaveRequest,prepared:BrandingEditorResult){
    const r=structuredClone(request),p=structuredClone(prepared),pending=beginBrandingWrite(current.current,r,p);
    if(!pending)return false;
    update(pending);
    try{update(settleBrandingWrite(current.current,pending,await reviewBrandingEdit(r),p));}
    catch{update(settleBrandingWrite(current.current,pending,null,p));}
    return true;
  }
  function dismiss(ack:boolean){
    const next=dismissBrandingWrite(current.current,ack);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type BrandingWriteController=ReturnType<typeof useBrandingWriteSession>;
