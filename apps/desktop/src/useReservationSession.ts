import {useRef,useState} from "react";
import {confirmReservation} from "./backend";
import {beginReservationSession,settleReservationSession,resetReservationSession,type ReservationSession,type ReservationSelection,type ReservationPlan} from "./reservationContract";
import type {DraftReviewIdentity} from "./draftReviewContract";

// App-lifetime guard only; no persistent journal or automatic retry.
export function useReservationSession(){
  const [state,setState]=useState<ReservationSession>({state:"idle"});
  const current=useRef<ReservationSession>(state);
  function update(next:ReservationSession){current.current=next;setState(next);}
  async function confirm(draft:DraftReviewIdentity,selection:ReservationSelection,plan:ReservationPlan,confirmed:boolean){
    const pending=beginReservationSession(current.current,selection,draft,plan,confirmed);
    if(!pending)return false;
    update(pending);
    try{update(settleReservationSession(current.current,pending,await confirmReservation(draft,selection,plan,confirmed)));}
    catch{update(settleReservationSession(current.current,pending,null));}
    return true;
  }
  function reset(reviewed:boolean){
    const next=resetReservationSession(current.current,reviewed);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,confirm,reset};
}
export type ReservationController=ReturnType<typeof useReservationSession>;
