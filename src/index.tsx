import { version } from "../package.json";
import { useEffect, useState, useSyncExternalStore } from "react";
import { callable, definePlugin, toaster } from "@decky/api";
import { DropdownItem, DialogButton, ConfirmModal, showModal, useQuickAccessVisible, ButtonItem, SliderField, Field, PanelSection, PanelSectionRow as Row, staticClasses, ToggleField } from "@decky/ui";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { PickerModal } from "./components/BelowDropdown";
import { useSelectedGame } from "./hooks/useSelectedGame";
import { readLaunchOptions, writeLaunchOptions } from "./launchOptions";
import { scroller, useTouchScroll } from "./touchScroll";

type Part = "opti" | "mako" | "ref";
type Game = { refMode?:string; id:string; name:string; native:boolean; shortcut:boolean };
const PICKED="legion-framegen:selected";
type Tuning = { cap:number; adaptive:boolean; target:number; reserve:number };
type Profile = { replaced?:Record<string,string>; expected?:string; note:string; loaded?:string[]; issues?:string[]; repair:boolean; refVersion:string; unconfirmed:boolean; refMode:string; hook:string; settings:Tuning; opti:boolean; mako:boolean; hdr:boolean; factor:number; mode:string; version:string };
const labels = {install:"Installer",checking:"Vérification…",unknown:"Version indisponible",current:"À jour",update:"Mettre à jour"};
type Status = { previous:Partial<Record<Part,string>>; expires:number; actions:Record<Part,keyof typeof labels>; checking:boolean; alerts:Partial<Record<Part,string>>; busy:boolean; message:string; installed:Record<Part,string>; latest:Partial<Record<Part,string>> };
type Orphan={id:string;name:string;token:string;active:boolean;original:string;written:string};
const previousVersion=callable<[Part,string],string>("previous_version");
const orphanProfiles=callable<[],Orphan[]>("orphan_profiles");
const forgetProfile=callable<[string,string],string>("forget_profile");
const library = callable<[string],Game[]>("library");
const readStatus = callable<[boolean],Status>("status");
const checkComponent = callable<[Part],boolean>("check_component");
const claimUpdates = callable<[],Status["alerts"]>("claim_updates");

async function status(wait=false){
  const state=await readStatus(wait);
  if(Object.keys(state.alerts ?? {}).length){
    const alerts=await claimUpdates();
    const names=(Object.keys(alerts) as Part[]).map(k=>parts[k]+" "+alerts[k]);
    if(names.length) toaster.toast({title:"OptiMako",body:
      (names.length===1?"Mise à jour disponible pour ":"Mises à jour disponibles pour ")+names.join(" et ")});
  }
  return state;
}
const update = callable<[string],boolean>("update");
const game = callable<[string,boolean],Profile>("game");
const preflight = callable<[string,string,boolean,boolean,string],string>("preflight");
const liveMako = callable<[string,number,string,Tuning,boolean],{error?:string;message?:string}>("live_mako");
const confirmLaunch = callable<[string,string],boolean>("confirm_launch");
const configure = callable<[string,string,boolean,boolean,number,string,boolean,Tuning,string,boolean,Record<string,string>|null],{launch?:string;error?:string}>("configure");
const parts = {opti:"OptiScaler",mako:"MAKO",ref:"REFramework"};
const modes = {quality:"Qualité",balanced:"Équilibré",performance:"Performance","extra-performance":"Performance maximale"};

const hooks=["dxgi.dll","winmm.dll","version.dll","dbghelp.dll","d3d12.dll","wininet.dll","winhttp.dll"];
const labelsFor=(labels:string[])=>labels.map((label,notchIndex)=>({label,notchIndex}));
const factors=labelsFor(["1X","2X","3X","4X"]);
const reserves=labelsFor(["Off","5%","10%","15%","20%"]);

// Keep the slider responsive and serialize changes while MAKO rebuilds its resources.
type LiveProfile=Profile & {id:string};
function needsApply(saved:Profile, draft:Profile, version?:string){
  return saved.unconfirmed || saved.mako!==draft.mako || saved.opti!==draft.opti
    || (draft.mako && saved.hdr!==draft.hdr)
    || (draft.opti && (saved.hook!==draft.hook || !!(version && saved.version && saved.version!==version)));
}

function liveQueue(saved:LiveProfile, running:boolean, report:(text:string,restore?:LiveProfile)=>void){
  let pending:LiveProfile|undefined;
  let timer:ReturnType<typeof setTimeout>|undefined;
  let sending=false;
  async function send(){
    timer=undefined;
    if(sending || !pending) return;
    const next=pending;
    pending=undefined;
    sending=true;
    try {
      const result=await liveMako(next.id,next.factor,next.mode,next.settings,running);
      if(!result.error) saved=next;
      if(!pending) report(result.error || result.message || "",result.error?saved:undefined);
    } catch {
      if(!pending) report("Connexion à Decky impossible. Rouvre le panneau.",saved);
    } finally {
      sending=false;
      if(pending && !timer) void send();
    }
  }
  return (value:LiveProfile)=>{
    pending=value;
    clearTimeout(timer);
    timer=setTimeout(send,300);
  };
}

// Quick Tab and Decky render separate copies of Content in the same Steam context.
function store<T>(initial:T){
  let value=initial;
  const listeners=new Set<()=>void>();
  return {
    read:()=>value,
    write(next:T){
      if(Object.is(value,next)) return;
      value=next;
      listeners.forEach(fn=>fn());
    },
    subscribe(fn:()=>void){
      listeners.add(fn);
      return ()=>{listeners.delete(fn)};
    },
    used:()=>listeners.size>0
  };
}
// One request per opening, shared by Decky and Quick Tab. No idle timers.
const viewed=store(false);
const components=store<Status|undefined>(undefined);
let messageTimer:ReturnType<typeof setTimeout>|undefined;
function publishStatus(value:Status){
  clearTimeout(messageTimer);
  components.write(value);
  if(value.expires>0) messageTimer=setTimeout(()=>{
    if(components.read()===value) components.write({...value,message:"",expires:0});
  },value.expires);
}
let reading:Promise<void>|undefined;
function loadComponents(){
  if(!reading) reading=(async()=>{
    const initial=await status();
    publishStatus(initial);
    if(initial.busy || initial.checking) publishStatus(await status(true));
  })().finally(()=>{reading=undefined});
  return reading;
}
const entries=new Map<string,Promise<Game[]>>();
function lookup(id:string){
  let pending=entries.get(id);
  if(!pending){
    pending=library(id);
    entries.set(id,pending);
    pending.catch(()=>{if(entries.get(id)===pending) entries.delete(id)});
  }
  return pending;
}
const picker=store<string|null>(null);
const pick=picker.write;
const dialog=store(false);
// Remember only the most recently viewed game, shared between both QAM entries.
const emptyFolds={id:"",advanced:false,config:false,open:false};
const folds=store(emptyFolds);
let closeTimer:ReturnType<typeof setTimeout>|undefined;
function onDialog(open:boolean){
  clearTimeout(closeTimer);
  if(open) dialog.write(true);
  else closeTimer=setTimeout(()=>dialog.write(false),600);
}

type PanelState={profile?:LiveProfile;baseline?:LiveProfile;saving:boolean;pending:boolean;msg:string};
function createPanel(key:string,id:string,native:boolean,running:boolean){
  const state=store<PanelState>({saving:false,pending:false,msg:""});
  const patch=(changes:Partial<PanelState>)=>state.write({...state.read(),...changes});
  let enqueue:ReturnType<typeof liveQueue>|undefined;
  let successTimer:ReturnType<typeof setTimeout>|undefined;
  let loaded=false;
  function release(){
    // Allow a handoff between tabs and finish any queued writes before discarding the draft.
    setTimeout(()=>{
      const {pending,saving}=state.read();
      if(!pending && !saving && !state.used() && panels.get(key)?.read===state.read){
        clearTimeout(successTimer);
        panels.delete(key);
      }
    },0);
  }
  function reset(saved:LiveProfile){
    enqueue=liveQueue(saved,running,(msg,restore)=>{
      const profile=state.read().profile;
      if(profile && restore) patch({profile:{...profile,factor:restore.factor,mode:restore.mode,settings:restore.settings}});
      patch({saving:false,msg});
      release();
    });
    patch({profile:saved,baseline:saved});
  }
  return {
    read:state.read,
    subscribe(fn:()=>void){
      const detach=state.subscribe(fn);
      if(id && !loaded){
        loaded=true;
        game(id,running).then(async p=>{
          if(p.unconfirmed){
            const current=await readLaunchOptions(Number(id));
            if(current!==null && await confirmLaunch(id,current)) p.unconfirmed=false;
            else patch({msg:"Options Steam non confirmées. Vérifie les propriétés puis réapplique le profil, jeu fermé."});
          }
          else if(p.expected && !p.note){
            const current=await readLaunchOptions(Number(id));
            if(current!==null && current!==p.expected){
              p.note="Options Steam modifiées. Vérifie-les avant de réappliquer le profil.";
              p.repair=true;
            }
          }
          reset({...p,id,opti:!native && p.opti});
        }).catch(()=>{
          loaded=false;
          patch({msg:"Impossible de charger le profil."});
        });
      }
      return ()=>{detach();release()};
    },
    reset,
    say:(msg:string)=>patch({msg}),
    success(msg:string){
      patch({msg});
      clearTimeout(successTimer);
      successTimer=setTimeout(()=>{if(state.read().msg===msg) patch({msg:""})},4000);
    },
    wait:(pending:boolean)=>{patch({pending});if(!pending)release()},
    edit(changes:Partial<Profile>,settings:Partial<Tuning>={},auto=false){
      const {profile,baseline,pending}=state.read();
      if(!profile || pending) return;
      const next={...profile,...changes,settings:{...profile.settings,...settings}};
      if(auto && baseline?.mako && !baseline.unconfirmed && enqueue){
        patch({profile:next,msg:"",saving:true});
        enqueue(next);
      } else patch({profile:next,msg:""});
    }
  };
}
const panels=new Map<string,ReturnType<typeof createPanel>>();
function usePanel(id:string,native:boolean,running:boolean){
  const key=JSON.stringify([id,native,running]);
  let panel=panels.get(key);
  if(!panel){
    panel=createPanel(key,id,native,running);
    panels.set(key,panel);
  }
  const state=useSyncExternalStore(panel.subscribe,panel.read);
  return {...panel,...state};
}

// Steam leaves 24px below a PanelSection. Keep 6px on either side of the rule.
function SectionDivider({afterFold}:{afterFold:boolean}){
  // Steam fields already draw their bottom rule. Only a collapsed fold needs one.
  if(!afterFold) return <div aria-hidden style={{marginTop:-24,height:6}}/>;
  return <hr aria-hidden style={{border:0,borderTop:"1px solid rgba(255,255,255,0.12)",margin:"-18px 16px 6px"}}/>;
}

function Fold({label,open,toggle,update=false,afterField=false}:{afterField?:boolean;label:string;open:boolean;toggle:()=>void;update?:boolean}){
  return <Row><div style={{display:"flex",paddingTop:afterField?14:8,paddingBottom:8,width:"100%"}}>
    <DialogButton aria-expanded={open} onClick={toggle}
      aria-label={label+(update?" · Mise à jour disponible":"")}
      style={{width:"100%",minWidth:0}}>
      <span style={{display:"flex",width:"100%",alignItems:"center",justifyContent:"space-between",gap:12,textAlign:"left"}}>
        <span>{label}{update && <span style={{color:"#1a9fff",marginLeft:8}}>●</span>}</span>
        <span aria-hidden style={{width:7,height:7,flexShrink:0,marginRight:2,
          borderRight:"2px solid currentColor",borderBottom:"2px solid currentColor",
          transform:open?"rotate(225deg)":"rotate(45deg)"}}/>
      </span>
    </DialogButton>
  </div></Row>;
}

function Content(){
  const ref = useTouchScroll<HTMLDivElement>();
  const [record,setRecord]=useState<Game>();
  const [listing,setListing]=useState(false);
  // Steam hides the QAM while a Steam dialog is open. Keep the current
  // profile until the dialog has handed focus back to the panel.
  const qamVisible = useQuickAccessVisible();
  // Steam hides the QAM for the native dropdown. Keep this panel mounted,
  // including its draft and expanded sections, until selection or cancel.
  const [modeMenu,setModeMenu]=useState<{button:HTMLElement;area:HTMLElement;top:number;app?:string;closed?:boolean}>();
  function openMode(){
    const button=ref.current?.querySelector<HTMLElement>('[role="combobox"]');
    const area=scroller(button ?? null);
    if(!button || !area) return;
    onDialog(true);
    setModeMenu({button,area,top:area.scrollTop,app});
  }
  const modalOpen=useSyncExternalStore(dialog.subscribe,dialog.read);
  const shown=qamVisible || modalOpen;
  const opened=useSyncExternalStore(viewed.subscribe,viewed.read);
  const visible=shown && opened;
  useEffect(()=>{
    if(!shown){
      viewed.write(false);
      entries.clear();
      return;
    }
    if(opened || !ref.current) return;
    const Observer=ref.current.ownerDocument.defaultView?.IntersectionObserver;
    if(!Observer){viewed.write(true);return}
    const observer=new Observer(items=>{
      if(items.some(i=>i.isIntersecting)) viewed.write(true);
    });
    observer.observe(ref.current);
    return ()=>observer.disconnect();
  },[shown,opened,ref]);
  const picked=useSyncExternalStore(picker.subscribe,picker.read);
  const selected = useSelectedGame(picked,visible);
  useEffect(()=>{
    try { localStorage.removeItem(PICKED); } catch { /* Older selection ignored */ }
  },[]);
  useEffect(()=>{
    if(!visible) pick(null);
  },[visible]);
  useEffect(()=>{
    if(selected?.source==="running" || selected?.source==="library") pick(null);
  },[selected?.source]);
  const app=visible ? selected?.appid : undefined;
  useEffect(()=>{
    if(!modeMenu) return;
    if(modeMenu.app!==app){
      setModeMenu(undefined);
      onDialog(false);
      return;
    }
    if(modeMenu.closed) return;
    const {button}=modeMenu;
    const observer=new MutationObserver(finish);
    function finish(){
      if(button.getAttribute("aria-expanded")==="true") return;
      observer.disconnect();
      onDialog(false);
      setModeMenu(current=>current && current===modeMenu?{...current,closed:true}:current);
    }
    observer.observe(button,{attributes:true,attributeFilter:["aria-expanded"]});
    // A rapid cancel can close Steam's menu before this effect subscribes.
    finish();
    return ()=>{
      observer.disconnect();
      if(button.getAttribute("aria-expanded")==="true") onDialog(false);
    };
  },[modeMenu,app]);
  useEffect(()=>{
    if(!modeMenu?.closed || !qamVisible || modeMenu.app!==app) return;
    const {button,area,top}=modeMenu;
    // Steam restores its previous gamepad target as the QAM comes back.
    // Wait for that handoff, but never override a new user action.
    const doc=button.ownerDocument;
    const clear=()=>setModeMenu(current=>current===modeMenu?undefined:current);
    const events=["pointerdown","touchstart","wheel","keydown","vgp_ondirection"];
    for(const event of events) doc.addEventListener(event,clear,true);
    const timer=setTimeout(()=>{
      if(button.isConnected && button.offsetWidth && button.getAttribute("aria-expanded")!=="true"){
        area.scrollTop=top;
        button.focus({preventScroll:true});
      }
      clear();
    },180);
    return ()=>{
      clearTimeout(timer);
      for(const event of events) doc.removeEventListener(event,clear,true);
    };
  },[modeMenu,qamVisible,app]);
  const selectedRecord=record?.id===app ? record : undefined;
  const id=selectedRecord?.id;
  const running=selected?.source==="running";
  const native=selectedRecord?.native ?? !!app;
  const {profile,baseline,saving,pending,msg,say,success,wait,edit,reset}=usePanel(id||"",native,running);
  const info=useSyncExternalStore(components.subscribe,components.read);
  const remembered=useSyncExternalStore(folds.subscribe,folds.read);
  const {open,advanced,config}=app && remembered.id===app?remembered:emptyFolds;
  const [homeOpen,setHomeOpen]=useState(false);
  useEffect(()=>{
    if(app && folds.read().id!==app) folds.write({...emptyFolds,id:app});
    if(app || !visible) setHomeOpen(false);
  },[app,visible]);
  const expand=(value:boolean)=>app?folds.write({...folds.read(),open:value}):setHomeOpen(value);
  const setConfig=(value:boolean)=>folds.write({...folds.read(),config:value});
  const setAdvanced=(value:boolean)=>folds.write({...folds.read(),advanced:value});
  const busy = pending || !info || info.busy;
  const error = () => say("Connexion à Decky impossible. Rouvre le panneau.");
  useEffect(()=>{
    if(!app){setRecord(undefined);return}
    let active=true;
    lookup(app).then(items=>{
      if(active) setRecord(items[0] ?? {id:app,name:"Jeu Steam "+app,native:Number(app)>=0x80000000,shortcut:false});
    }).catch(error);
    return ()=>{active=false};
  },[app]);
  useEffect(()=>{
    if(visible) loadComponents().catch(error);
  },[visible]);
  async function componentAction(kind:Part, checkOnly:boolean){
    wait(true); say("");
    try {
      if(reading) await reading;
      const started=await (checkOnly ? checkComponent(kind) : update(kind));
      await loadComponents();
      if(!started) say("Action indisponible. Vérifie l’état des composants et réessaie.");
    }
    catch { error(); } finally { wait(false); }
  }
  function changeMako(changes:Partial<Pick<Profile,"factor"|"mode">>, settings:Partial<Tuning>={}){
    if(!id || !profile?.mako || busy) return;
    edit(changes,settings,true);
  }
  async function chooseGame(){
    setListing(true);
    try {
      const games=await lookup("");
      if(!viewed.read() || !ref.current?.isConnected) return;
      onDialog(true);
      showModal(<PickerModal onDialog={onDialog} title="Choisir un jeu" selected={null}
        options={games.map(g=>({data:g.id,label:g.name+(g.shortcut?" · Hors Steam":"")}))}
        onPick={o=>{
          const chosen=games.find(g=>g.id===String(o.data));
          if(chosen){
            pick(chosen.id);
          }
        }}/>);
    } catch {onDialog(false);error()} finally {setListing(false)}
  }
  const refMode=selectedRecord?.refMode || "";
  const rise=refMode==="rise";
  const hook=rise?"d3d12.dll":profile?.hook || "dxgi.dll";
  async function apply(defaults=false,confirmedFiles?:Record<string,string>){
    if(!id || !profile || running || busy || saving) return;
    wait(true); say(defaults?"Réinitialisation…":profile.opti && refMode?"Installation d’OptiScaler et REFramework…":"Application en cours…");
    try {
      const current=await readLaunchOptions(Number(id));
      if(current===null) return say("Impossible de lire les options de lancement Steam.");
      const r=await configure(id,current,profile.opti,profile.mako,profile.factor,profile.mode,profile.hdr,profile.settings,hook,defaults,confirmedFiles??null);
      if(r.launch===undefined) return say(r.error || "Échec de la configuration.");
      const saved={...await game(id,false),id,unconfirmed:true};
      reset(saved);
      if(current!==r.launch){
        const latest=await readLaunchOptions(Number(id));
        if(latest!==current && latest!==r.launch)
          return say("Les options Steam ont changé. Vérifie-les avant de réappliquer le profil.");
        if(latest!==r.launch && !writeLaunchOptions(Number(id),r.launch))
          return say("Écriture Steam impossible. Réessaie avant de lancer le jeu.");
      }
      let confirmed=false;
      for(let attempt=0;attempt<5;attempt++){
        await new Promise(resolve=>setTimeout(resolve,300));
        if(await readLaunchOptions(Number(id))===r.launch){confirmed=true;break;}
      }
      if(!confirmed || !await confirmLaunch(id,r.launch)) return say("Steam n’a pas confirmé les options. Vérifie les propriétés du jeu avant de le lancer.");
      reset({...saved,unconfirmed:false});
      success(defaults?"Profil réinitialisé.":"Profil appliqué. Relance le jeu pour l’utiliser.");
      if(saved.refMode && !info?.installed.ref) void loadComponents().catch(error);
    } catch { error(); } finally { wait(false); }
  }
  const missing = !!info && profile && ((profile.opti && !info?.installed.opti)||(profile.mako && !info?.installed.mako));
  const dirty=!running && profile && baseline?.id===profile.id &&
    (baseline.repair || needsApply(baseline,profile,info?.installed.opti) ||
      (profile.opti && (baseline.refMode!==refMode ||
        !!(refMode && info?.installed.ref && baseline.refVersion!==info.installed.ref))));
  const [warning,warn]=useState("");
  useEffect(()=>{
    warn("");
    if(!id || !dirty || pending || !profile || !(profile.opti || profile.mako)) return;
    let active=true;
    const timer=setTimeout(async()=>{
      try{
        const current=await readLaunchOptions(Number(id));
        if(!active || current===null) return;
        const problem=await preflight(id,current,profile.opti,profile.mako,hook);
        if(active) warn(problem);
      }catch{if(active) warn("Vérification préalable indisponible.")}
    },250);
    return ()=>{active=false;clearTimeout(timer)};
  },[id,dirty,pending,profile?.opti,profile?.mako,hook]);
  const gameName=selected?.name || selectedRecord?.name;
  function confirm(title:string,description:string,action:string,run:()=>Promise<void>){
    onDialog(true);
    try{
      showModal(<ConfirmModal strTitle={title} strDescription={description}
        strOKButtonText={action} strCancelButtonText="Annuler"
        onOK={()=>{onDialog(false);void run()}} onCancel={()=>onDialog(false)}
        onEscKeypress={()=>onDialog(false)}/>,undefined,{fnOnClose:()=>onDialog(false)});
    }catch{onDialog(false);error()}
  }
  function applyProfile(){
    if(profile?.opti && profile.replaced){
      confirm("Réparer OptiScaler ?", "Fichiers remplacés · "+Object.keys(profile.replaced).join(", ")+
        ". Une copie sera conservée dans les données OptiMako (preserved). Annule si ces fichiers appartiennent à un mod.",
        "Conserver et réparer",()=>apply(false,profile.replaced));
    }else void apply();
  }
  function restoreVersion(kind:Part,version:string){
    confirm("Revenir à "+parts[kind]+" "+version+" ?",
      kind==="opti"?"Le cache sera restauré. Réapplique ensuite les profils concernés, jeu fermé.":"Le moteur MAKO partagé sera restauré. Les profils resteront inchangés.",
      "Restaurer",async()=>{
        wait(true);
        try{
          const problem=await previousVersion(kind,version);
          await loadComponents();
          if(problem) say(problem); else success("Version restaurée.");
        }catch{error()}finally{wait(false)}
      });
  }
  async function removeOrphan(item:Orphan){
    wait(true);
    try{
      const eligible=await orphanProfiles();
      if(!eligible.some(p=>p.id===item.id && p.token===item.token)) return say("La liste a changé. Réessaie.");
      if(item.active && Number(item.id)<0x80000000){
        const current=await readLaunchOptions(Number(item.id));
        if(current===item.written && current!==item.original){
          if(!writeLaunchOptions(Number(item.id),item.original)) return say("Écriture Steam impossible. Profil conservé.");
          await new Promise(resolve=>setTimeout(resolve,450));
          if(await readLaunchOptions(Number(item.id))!==item.original) return say("Options Steam non confirmées. Profil conservé.");
        }else if(current!==item.original && current!=="") return say("Options Steam à vérifier. Profil conservé.");
      }
      const problem=await forgetProfile(item.id,item.token);
      if(problem) say(problem); else success("Profil supprimé.");
    }catch{error()}finally{wait(false)}
  }
  async function cleanupProfiles(){
    wait(true);
    try{
      const items=await orphanProfiles();
      if(!ref.current?.isConnected || !viewed.read()) return;
      if(!items.length) return success("Aucun profil orphelin.");
      onDialog(true);
      showModal(<PickerModal title="Profils de jeux absents" selected={null} onDialog={onDialog}
        options={items.map(item=>({label:item.name,data:item.id}))}
        onPick={o=>{
          const item=items.find(p=>p.id===o.data);
          if(item) requestAnimationFrame(()=>confirm("Supprimer ce profil ?",
            item.name+" · Vérifie que le jeu est désinstallé et que toutes les bibliothèques sont connectées. Les réglages OptiMako et MAKO de ce jeu seront supprimés. Les options Steam gérées seront rétablies si nécessaire. Les jeux et sauvegardes ne seront pas touchés.",
            "Supprimer",()=>removeOrphan(item)));
        }}/>);
    }catch{onDialog(false);error()}finally{wait(false)}
  }
  function askReset(){
    onDialog(true);
    try{
      showModal(<ConfirmModal strTitle="Réinitialiser le profil ?"
        strDescription={gameName+" · Désactive les composants, rétablit les options Steam et repart des réglages par défaut à la prochaine activation. Les autres jeux restent inchangés."}
        strOKButtonText="Réinitialiser" strCancelButtonText="Annuler"
        onOK={()=>{onDialog(false);void apply(true)}} onCancel={()=>onDialog(false)}
        onEscKeypress={()=>onDialog(false)}/>,undefined,{fnOnClose:()=>onDialog(false)});
    }catch{onDialog(false);error()}
  }
  const notice=msg || warning || profile?.note;
  const loaded=running ? profile?.loaded?.join(" · ") : "";
  const issues=running ? profile?.issues?.join(" · ") : "";
  const available=(Object.keys(parts) as Part[]).filter(k=>k==="mako" || (!native && (k==="opti" || refMode || (!id && info?.installed.ref))));
  const hasUpdate=available.some(k=>info?.actions[k]==="update");
  useEffect(()=>{
    if(missing) expand(true);
  },[app,missing]);
  const showParts=app?open:homeOpen;
  const showMako=!running || (profile?.mako && profile.loaded?.includes("MAKO"));
  const shortcuts="Inser pour OptiScaler"+(refMode?" · F10 pour REFramework":"");
  const showOptiSection=!!profile && !running && !native;
  const endsWithFold=showOptiSection ? !!profile?.opti && !config : !!(showMako && profile?.mako && !advanced);
  const outdated=profile?.opti && profile.version && info?.installed.opti && profile.version!==info.installed.opti;
  return <div ref={ref} data-optimako-panel="">
    {/* Quick Tab fournit un bandeau sticky transparent autour du titre. */}
    <style>{`
      div:has(> [data-optimako-title]) {
        z-index: 10;
        background-color: #0e141b;
        box-shadow: 0 0 7px 12px #0e141b;
      }
      [data-optimako-title] { box-shadow: none; }
      /* Fill spare space in both Decky and Quick Tab without fixing the footer. */
      [data-optimako-panel],
      div:has(> [data-optimako-panel]),
      div:has(> div > [data-optimako-panel]) {
        display: flex;
        flex-direction: column;
        flex: 1 0 auto;
      }
      div:has(> div > [data-optimako-panel]) {
        height: auto !important;
        padding-bottom: 0 !important;
      }
      [data-optimako-panel] > div > :last-child { margin-bottom: 6px; }
      [data-optimako-panel] > footer { margin-top: auto; }
      [data-optimako-panel] > footer > :last-child { margin-bottom: 0; }
    `}</style>
    <div style={{display:"flow-root"}}>
    <PanelSection>
      {selected ?
        <Row><Field label={<span style={{display:"block",whiteSpace:"normal",overflowWrap:"anywhere"}}>
          Profil actif
          <strong style={{display:"block",marginTop:3,fontSize:"0.85em",fontWeight:700,lineHeight:1.3}}>
            {gameName || "Jeu Steam "+selected.appid}
          </strong>
          {loaded && <span style={{display:"block",fontSize:12,lineHeight:1.4,color:"#b8c6d1",marginTop:3}}>✓ {loaded}</span>}
        </span>}/></Row> :
        <Row><ButtonItem layout="below" disabled={pending||listing} onClick={chooseGame}>{listing?"Chargement…":"Choisir un jeu"}</ButtonItem></Row>}
      {selected?.source==="picked" && <Row>
        <ButtonItem layout="below" disabled={pending} onClick={()=>pick(null)}>Fermer le profil</ButtonItem>
      </Row>}
      {dirty && <Row><ButtonItem layout="below" disabled={busy||saving||!!missing}
        description={missing?"Installe les composants manquants ci-dessous.":profile.opti?"Jeux solo compatibles uniquement. Évite les jeux avec anti-triche.":undefined}
        onClick={applyProfile}>{pending?"Patiente…":baseline?.repair && (profile.opti||profile.mako)?"Réparer le profil":"Appliquer au jeu"}</ButtonItem></Row>}
      {notice && <Row><Field label={notice}/></Row>}
      {issues && <Row><Field label={issues}/></Row>}
      {running && profile && !profile.mako && !profile.opti && <Row><Field
        label={native?"Ferme le jeu pour activer MAKO.":"Ferme le jeu pour activer MAKO et OptiScaler."}/></Row>}
      {running && profile?.opti && !showMako && <Row><Field label={shortcuts}/></Row>}
    </PanelSection>
    {profile && <>
      {showMako && <PanelSection title="Mako FrameGen">
        {!running && <Row><ToggleField label="Activer MAKO" checked={profile.mako}
          disabled={busy} onChange={mako=>edit({mako})}/></Row>}
        {profile.mako && <>
          <Row><ToggleField label="Mode adaptatif" checked={profile.settings.adaptive} disabled={busy}
            onChange={adaptive=>changeMako({},{adaptive})}/></Row>
          <Row><SliderField label={profile.settings.adaptive?"Multiplicateur max.":"Multiplicateur"}
            description={profile.factor===0?"Génération en pause":undefined}
            min={1} max={4} step={1} notchCount={4} notchLabels={factors} notchTicksVisible
            disabled={busy} value={profile.factor||1} showValue={false}
            onChange={n=>changeMako({factor:n===1?0:n})}/></Row>
          {profile.settings.adaptive && <Row><SliderField label={"Cible FPS · "+profile.settings.target}
            min={30} max={240} step={1} minimumDpadGranularity={1} showValue={false}
            disabled={busy} value={profile.settings.target} onChange={target=>changeMako({},{target})}/></Row>}
          <Row><DropdownItem label="Mode MAKO" menuLabel="Mode MAKO" onMenuOpened={openMode}
            renderButtonValue={value=>value==="Performance maximale"?"Perf. maximale":value} selectedOption={profile.mode} disabled={busy}
            rgOptions={Object.entries(modes).map(([data,label])=>({data,label}))} onChange={o=>changeMako({mode:String(o.data)})}/></Row>
          <Fold afterField label="Réglages avancés" open={advanced} toggle={()=>setAdvanced(!advanced)}/>
          {advanced && <>
            <Row><SliderField label={"FPS réels max. · "+(profile.settings.cap?profile.settings.cap+" FPS":"Off")}
              min={29} max={144} step={1} minimumDpadGranularity={1} showValue={false}
              disabled={busy} value={Math.max(29,profile.settings.cap)}
              onChange={n=>changeMako({},{cap:n===29?0:n})}/></Row>
            <Row><SliderField label="Réserve GPU" min={0} max={4} step={1} notchCount={5}
              notchLabels={reserves} notchTicksVisible showValue={false} disabled={busy}
              value={profile.settings.reserve/5} onChange={n=>changeMako({},{reserve:n*5})}/></Row>
            {!running && <Row><ToggleField label="Compatibilité HDR" checked={profile.hdr}
              disabled={busy} onChange={hdr=>edit({hdr})}/></Row>}
          </>}
        </>}
      </PanelSection>}
      {showOptiSection && <PanelSection title="OptiScaler">
        <Row><ToggleField label="Activer OptiScaler" description={outdated?"Nouvelle version prête. Réapplique le profil.":"FSR 4.1.2 Lite"}
          checked={profile.opti} disabled={busy} onChange={opti=>edit({opti})}/></Row>
        {profile.opti && <>
          <Fold afterField label="Configuration" open={config} toggle={()=>setConfig(!config)}/>
          {config && <>
            {!rise && <Row><SliderField label={"Hook · "+profile.hook} disabled={busy}
              min={0} max={hooks.length-1} step={1} notchCount={hooks.length} notchTicksVisible showValue={false}
              value={hooks.indexOf(profile.hook)} onChange={n=>edit({hook:hooks[n]})}/></Row>}
            <Row><Field label="DirectX 12 · DirectX 11 expérimental" description={"Par défaut, "+shortcuts+"."}/></Row>
            {refMode && <Row><Field label="REFramework" description={rise?
              "Hook d3d12.dll automatique · Correctif 16/10. Sélectionne DLSS en jeu.":"Installation automatique avec OptiScaler."}/></Row>}
          </>}
        </>}
      </PanelSection>}
    </>}
    <SectionDivider afterFold={endsWithFold}/>
    <PanelSection>
      <Fold label="Composants" open={showParts} update={hasUpdate} toggle={()=>expand(!showParts)}/>
      {showParts && <>
        {available.map((k,i)=>{
          const last=i===available.length-1 && running && !info?.message;
          const bottomSeparator=last?"none":"standard";
          const v=info?.installed[k], next=info?.latest[k];
          const action=info?.actions[k] ?? "checking";
          const checkOnly=action==="current" || action==="unknown";
          if(running && !checkOnly) return <Row key={k}><Field bottomSeparator={bottomSeparator} label={parts[k]}
            description={action==="checking"?labels.checking:action==="update"?"Mise à jour disponible. Ferme le jeu pour l’installer.":"Ferme le jeu pour installer ce composant."}/></Row>;
          return <Row key={k}><ButtonItem layout="below" bottomSeparator={bottomSeparator} disabled={busy||info?.checking}
            label={parts[k]+" · "+(v||"Non installé")}
            description={action==="unknown"?"Clique pour réessayer.":(action==="update"?"Version disponible : "+next+". ":"")+(k==="opti"?"Version stable uniquement · FSR 4.1.2 INT8 Lite forcé. Réapplique ensuite tes profils.":k==="ref"?"Version universelle non-VR · Réapplique ensuite les profils concernés.":"Moteur partagé avec MAKO. Les profils existants sont conservés.")}
            onClick={()=>componentAction(k,checkOnly)}>{labels[action]}</ButtonItem></Row>
        })}
      </>}
      {showParts && !running && available.map(kind=>{
        const prior=info?.previous?.[kind];
        if(!prior || prior===info?.installed[kind]) return null;
        return <Row key={"previous-"+kind}><ButtonItem layout="below" disabled={busy||saving||info?.checking}
          onClick={()=>restoreVersion(kind,prior)}>Revenir à {parts[kind]} {prior}</ButtonItem></Row>
      })}
      {showParts && !selected && <Row><ButtonItem layout="below" disabled={busy} bottomSeparator={info?.message?"standard":"none"}
        onClick={()=>void cleanupProfiles()}>Profils orphelins…</ButtonItem></Row>}
      {showParts && profile && !running && <Row><ButtonItem layout="below" disabled={busy||saving}
        bottomSeparator={info?.message?"standard":"none"} onClick={askReset}>Réinitialiser ce profil…</ButtonItem></Row>}
      {info?.message && <Row><Field bottomSeparator="none" label={info.message}/></Row>}
    </PanelSection>
    </div>
    <footer>
      <hr aria-hidden style={{border:0,borderTop:"1px solid rgba(255,255,255,0.12)",margin:"0 16px 6px"}}/>
      <PanelSection>
        <Row><Field bottomSeparator="none" description={<span style={{display:"block",width:"100%",textAlign:"center"}}>v{version}</span>}/></Row>
      </PanelSection>
    </footer>
  </div>
}
export default definePlugin(()=>({
  name:"OptiMako",titleView:<div data-optimako-title="" className={staticClasses.Title} style={{whiteSpace:"normal"}}>Framegen et Upscaling</div>,
  onDismount:()=>{clearTimeout(closeTimer);clearTimeout(messageTimer);panels.clear();entries.clear()},
  alwaysRender:true,content:<Content/>,icon:<LuGalleryHorizontalEnd/>
}));
