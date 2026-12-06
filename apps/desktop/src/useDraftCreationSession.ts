import {useRef,useState} from "react";
import {createMockDraft} from "./backend";
import {beginDraftSession,settleDraftSession,resetDraftSession,type DraftCreationSession,type DraftSelection,type DraftPlan} from "./draftCreateContract";

// App-lifetime only. Never persist metadata or imply a restart-safe journal.
export function useDraftCreationSession(){
  const [state,setState]=useState<DraftCreationSession>({state:"idle"});
  const current=useRef<DraftCreationSession>(state);
  function update(next:DraftCreationSession){current.current=next;setState(next);}
  async function create(selection:DraftSelection,plan:DraftPlan,confirmed:boolean){
    const pending=beginDraftSession(current.current,selection,plan,confirmed);
    if(!pending)return false;
    update(pending);
    try{
      const receipt=await createMockDraft(selection,plan,confirmed);
      update(settleDraftSession(current.current,pending,receipt));
    }catch{
      update(settleDraftSession(current.current,pending,null));
    }
    return true;
  }
  function reset(reviewed:boolean){
    const next=resetDraftSession(current.current,reviewed);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,create,reset};
}
export type DraftCreationController=ReturnType<typeof useDraftCreationSession>;
