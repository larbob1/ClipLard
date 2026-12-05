import {useLayoutEffect,useRef} from "react";

/** Nonmodal inline review: no focus trap, no focus stealing after navigation. */
export function useInlineFocus(open:boolean){
  const region=useRef<HTMLDivElement>(null);
  const fallback=useRef<HTMLHeadingElement>(null);
  const origin=useRef<HTMLButtonElement|null>(null);
  const initialFocus=useRef<Element|null>(null);
  const lastRegion=useRef<HTMLDivElement|null>(null);
  const wasOpen=useRef(false);
  function remember(button:HTMLButtonElement){
    origin.current=button;
    initialFocus.current=document.activeElement;
  }
  useLayoutEffect(()=>{
    const active=document.activeElement;
    if(open&&!wasOpen.current){
      lastRegion.current=region.current;
      if(active===origin.current||active===initialFocus.current||active===document.body){
        region.current?.focus();
      }
    }else if(!open&&wasOpen.current){
      // The old region can be detached already. Do not override focus on
      // another control if the user left the review while work was pending.
      if(active===document.body||lastRegion.current?.contains(active)){
        const button=origin.current;
        if(button?.isConnected&&!button.disabled)button.focus();
        else fallback.current?.focus();
      }
      origin.current=null;
      initialFocus.current=null;
      lastRegion.current=null;
    }
    wasOpen.current=open;
  },[open]);
  return {region,fallback,remember};
}
