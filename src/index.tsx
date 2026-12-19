import { useEffect, useState } from "react";
import { callable, definePlugin, toaster } from "@decky/api";
import { useQuickAccessVisible, ButtonItem, Field, PanelSection, PanelSectionRow as Row, staticClasses, ToggleField } from "@decky/ui";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { BelowDropdown as Picker } from "./components/BelowDropdown";
import { useSelectedGame } from "./hooks/useSelectedGame";
import { readLaunchOptions, writeLaunchOptions } from "./launchOptions";
import { useTouchScroll } from "./touchScroll";

type Part = "opti" | "mako";
type Game = { id:string; name:string; native:boolean; shortcut:boolean };
const PICKED="legion-framegen:selected";
type Profile = { opti:boolean; mako:boolean; hdr:boolean; factor:number; mode:string; version:string };
const labels = {install:"Installer",checking:"Vérification…",unknown:"Version indisponible",current:"À jour",update:"Mettre à jour"};
type Status = { actions:Record<Part,keyof typeof labels>; checking:boolean; alerts:Partial<Record<Part,string>>; busy:boolean; message:string; installed:Record<Part,string>; latest:Partial<Record<Part,string>> };
const library = callable<[],Game[]>("library");
const readStatus = callable<[],Status>("status");
const checkComponent = callable<[Part],boolean>("check_component");
const claimUpdates = callable<[],Status["alerts"]>("claim_updates");

async function status(){
  const state=await readStatus();
  if(Object.keys(state.alerts ?? {}).length){
    const alerts=await claimUpdates();
    const names=(Object.keys(alerts) as Part[]).map(k=>parts[k]+" "+alerts[k]);
    if(names.length) toaster.toast({title:"Legion FrameGen",body:
      (names.length===1?"Mise à jour disponible pour ":"Mises à jour disponibles pour ")+names.join(" et ")});
  }
  return state;
}
const update = callable<[string],boolean>("update");
const game = callable<[string],Profile>("game");
const liveMako = callable<[string,number,string],{error?:string;message?:string}>("live_mako");
const configure = callable<[string,string,boolean,boolean,number,string,boolean],{launch?:string;error?:string}>("configure");
const parts = {opti:"OptiScaler",mako:"MAKO"};
const modes = {quality:"Qualité",balanced:"Équilibré",performance:"Performance","extra-performance":"Performance maximale"};

function Content(){
  const ref = useTouchScroll<HTMLDivElement>();
  const [games,setGames] = useState<Game[]>([]);
  const visible = useQuickAccessVisible();
  const [picked,pick] = useState<string|null>(null);
  const [choosing,choose] = useState(false);
  function selectGame(value:string|null){
    pick(value);
    choose(false);
  }
  const selected = useSelectedGame(picked);
  useEffect(()=>{
    try { localStorage.removeItem(PICKED); } catch { /* Older selection ignored */ }
  },[]);
  useEffect(()=>{
    if(!visible || selected?.source==="running" || selected?.source==="library"){
      selectGame(null);
    }
  },[visible,selected?.source]);
  const id = !visible || (selected?.source==="picked" && !games.some(g=>g.id===picked)) ? undefined : selected?.appid;
  const running = selected?.source === "running";
  const selectedRecord=games.find(g=>g.id===id);
  const native=selectedRecord?.native ?? Number(id)>=0x80000000;
  const [loaded,set] = useState<(Profile & {id:string})>();
  const profile=loaded && loaded.id===id ? loaded : undefined;
  const showPicker=choosing && (!selected || selected.source==="picked");
  const [info,refresh] = useState<Status>();
  const [pending,wait] = useState(false);
  const [msg,say] = useState("");
  const [open,expand] = useState(false);
  const busy = pending || !info || info.busy;
  const error = () => say("Connexion à Decky impossible. Rouvre le panneau.");
  useEffect(()=>{
    library().then(setGames).catch(error);
    const poll=()=>status().then(refresh).catch(error);
    poll();
    const timer=setInterval(poll,2500);
    return ()=>clearInterval(timer);
  },[]);
  useEffect(()=>{
    let active=true;
    set(undefined); say("");
    if(id) game(id).then(p=>{if(active)set({...p,id,opti:!native && p.opti})}).catch(error);
    return ()=>{active=false};
  },[id,native,running]);
  async function componentAction(kind:Part, checkOnly:boolean){
    wait(true); say("");
    try { await (checkOnly ? checkComponent(kind) : update(kind)); refresh(await status()); }
    catch { error(); } finally { wait(false); }
  }
  async function changeMako(factor:number,mode:string){
    if(!id || !profile?.mako || busy) return;
    const next={...profile,factor,mode};
    if(!running) return set(next);
    wait(true); say("");
    try {
      const result=await liveMako(id,factor,mode);
      if(result.error) return say(result.error);
      set(current=>current?.id===id ? next : current);
      say(result.message || "");
    } catch { error(); } finally { wait(false); }
  }
  async function apply(){
    if(!id || !profile || running || busy) return;
    wait(true); say("Application en cours…");
    try {
      const current=await readLaunchOptions(Number(id));
      if(current===null) return say("Impossible de lire les options de lancement Steam.");
      const r=await configure(id,current,profile.opti,profile.mako,profile.factor,profile.mode,profile.hdr);
      if(r.launch===undefined) return say(r.error || "Échec de la configuration.");
      if(!writeLaunchOptions(Number(id),r.launch)) return say("Options Steam à saisir manuellement : "+(r.launch || "laisser vide"));
      let saved=false;
      for(let attempt=0;attempt<5;attempt++){
        await new Promise(resolve=>setTimeout(resolve,300));
        if(await readLaunchOptions(Number(id))===r.launch){saved=true;break;}
      }
      if(!saved) return say("Steam n’a pas confirmé les options. Vérifie les propriétés du jeu avant de le lancer.");
      set({...profile,version:profile.opti?info?.installed.opti || "":""});
      say("Profil appliqué. Relance le jeu pour l’utiliser.");
    } catch { error(); } finally { wait(false); }
  }
  const missing = profile && ((profile.opti && !info?.installed.opti)||(profile.mako && !info?.installed.mako));
  const gameName=selected?.name || selectedRecord?.name;
  return <div ref={ref}>
    <PanelSection title="Profil du jeu">
      {selected && selected.source!=="picked" ?
        <Row><Field label={gameName || "Jeu Steam "+id} description={running?(profile?.mako?"Multiplicateur et mode modifiables en jeu.":"Jeu en cours"):native?"Linux · MAKO":"Détecté dans la bibliothèque"}/></Row> :
        <Row><ButtonItem layout="below" disabled={pending} onClick={()=>{
          if(!choosing) library().then(setGames).catch(error);
          choose(!choosing);
        }}>{showPicker?"Fermer la liste":gameName || "Choisir un jeu"}</ButtonItem></Row>}
      {selected?.source==="picked" && !showPicker && <Row>
        <ButtonItem layout="below" disabled={pending} onClick={()=>selectGame(null)}>Fermer le profil</ButtonItem>
      </Row>}
      {showPicker && games.map(g=><Row key={g.id}>
        <ButtonItem layout="below" onClick={()=>selectGame(g.id)}>
          {g.id===picked?"✓ ":""}{g.name}{g.shortcut?" · Hors Steam":""}
        </ButtonItem>
      </Row>)}
      {!showPicker && profile && <>
        {native && <Row><Field label="Linux · MAKO" description="Génération d’images pour les jeux Vulkan compatibles."/></Row>}
        {!native && <Row><ToggleField label="OptiScaler" description={profile.opti && profile.version && info?.installed.opti && profile.version!==info.installed.opti?"Nouvelle version prête. Réapplique le profil.":"FSR 4.1.2 Lite · DirectX 12 et DirectX 11 (expérimental)"} checked={profile.opti}
          disabled={busy||running} onChange={opti=>set({...profile,opti})}/></Row>}
        <Row><ToggleField label="MAKO" description="Génération d’images" checked={profile.mako}
          disabled={busy||running} onChange={mako=>set({...profile,mako})}/></Row>
        {profile.mako && <>
          <Row><ToggleField label="Compatibilité HDR" checked={profile.hdr}
            description={running?"Nécessite de relancer le jeu.":"Active aussi le HDR dans Steam et dans le jeu."}
            disabled={busy||running} onChange={hdr=>set({...profile,hdr})}/></Row>
          <Row><Picker label="Multiplicateur" selectedOption={profile.factor} disabled={busy}
            rgOptions={[0,2,3,4,5].map(data=>({data,label:data?"× "+data:"Pause"}))} onChange={o=>changeMako(Number(o.data),profile.mode)}/></Row>
          <Row><Picker label="Mode MAKO" selectedOption={profile.mode} disabled={busy}
            rgOptions={Object.entries(modes).map(([data,label])=>({data,label}))} onChange={o=>changeMako(profile.factor,String(o.data))}/></Row>
        </>}
        {!running && <Row><ButtonItem layout="below" disabled={busy||!!missing}
          description={missing?"Installe les composants manquants ci-dessous.":profile.opti?"Jeux solo compatibles uniquement. Évite les jeux avec anti-triche.":undefined}
          onClick={apply}>{pending?"Patiente…":"Appliquer au jeu"}</ButtonItem></Row>}
      </>}
      {msg && <Row><Field label={msg}/></Row>}
    </PanelSection>
    {!showPicker && <PanelSection title="Composants">
      <Row><ToggleField label="Installation et mises à jour" checked={open||!!missing}
        disabled={!!missing} onChange={expand}/></Row>
      {(open||missing) && <>
        {(Object.keys(parts) as Part[]).filter(k=>!native||k==="mako").map(k=>{
          const v=info?.installed[k], next=info?.latest[k];
          const action=info?.actions[k] ?? "checking";
          const checkOnly=action==="current" || action==="unknown";
          return <Row key={k}><ButtonItem layout="below" disabled={busy||info?.checking||(running&&!checkOnly)}
            label={parts[k]+" · "+(v||"Non installé")}
            description={action==="unknown"?"Clique pour réessayer.":(action==="update"?"Version disponible : "+next+". ":"")+(k==="opti"?"Version stable uniquement · FSR 4.1.2 INT8 Lite forcé. Réapplique ensuite tes profils.":"Moteur partagé avec MAKO. Les profils existants sont conservés.")}
            onClick={()=>componentAction(k,checkOnly)}>{labels[action]}</ButtonItem></Row>
        })}
      </>}
      {info?.message && <Row><Field label={info.message}/></Row>}
    </PanelSection>}
  </div>
}
export default definePlugin(()=>({
  name:"Legion FrameGen",titleView:<div className={staticClasses.Title}>Legion FrameGen</div>,
  content:<Content/>,icon:<LuGalleryHorizontalEnd/>
}));
