import { useEffect, useState } from "react";
import { callable, definePlugin } from "@decky/api";
import { ButtonItem, Field, PanelSection, PanelSectionRow as Row, staticClasses, ToggleField } from "@decky/ui";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { BelowDropdown as Picker } from "./components/BelowDropdown";
import { useSelectedGame } from "./hooks/useSelectedGame";
import { readLaunchOptions, writeLaunchOptions } from "./launchOptions";
import { useTouchScroll } from "./touchScroll";

type Part = "opti" | "mako";
type Game = { id:string; name:string };
type Profile = { opti:boolean; mako:boolean; hdr:boolean; factor:number; mode:string; version:string };
type Status = { busy:boolean; message:string; installed:Record<Part,string>; latest:Partial<Record<Part,string>> };
const library = callable<[],Game[]>("library");
const status = callable<[],Status>("status");
const update = callable<[string],boolean>("update");
const game = callable<[string],Profile>("game");
const configure = callable<[string,string,boolean,boolean,number,string,boolean],{launch?:string;error?:string}>("configure");
const parts = {opti:"OptiScaler",mako:"MAKO"};
const modes = {quality:"Qualité",balanced:"Équilibré",performance:"Performance","extra-performance":"Performance maximale"};

function Content(){
  const ref = useTouchScroll<HTMLDivElement>();
  const [games,setGames] = useState<Game[]>([]);
  const [picked,pick] = useState<string|null>(null);
  const selected = useSelectedGame(picked);
  const id = selected?.appid;
  const running = selected?.source === "running";
  const [profile,set] = useState<Profile>();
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
    if(id) game(id).then(p=>{if(active)set(p)}).catch(error);
    return ()=>{active=false};
  },[id]);
  async function install(kind:Part|"check"){
    wait(true); say("");
    try { await update(kind); refresh(await status()); }
    catch { error(); } finally { wait(false); }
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
  const gameName=selected?.name || games.find(g=>g.id===id)?.name;
  return <div ref={ref}>
    <PanelSection title="Profil du jeu">
      <Row>{selected && selected.source!=="picked" ?
        <Field label={gameName || "Jeu Steam "+id} description={running?"Ferme le jeu pour modifier son profil.":"Détecté dans la bibliothèque"}/> :
        <Picker label="Jeu" strDefaultLabel="Choisir un jeu" selectedOption={picked} disabled={pending}
          rgOptions={games.map(g=>({label:g.name,data:g.id}))} onChange={o=>pick(String(o.data))}/>}</Row>
      {profile && <>
        <Row><ToggleField label="OptiScaler" description={profile.opti && profile.version && info?.installed.opti && profile.version!==info.installed.opti?"Nouvelle version prête. Réapplique le profil.":"FSR 4.1.2 Lite · DirectX 12"} checked={profile.opti}
          disabled={busy||running} onChange={opti=>set({...profile,opti})}/></Row>
        <Row><ToggleField label="MAKO" description="Génération d’images" checked={profile.mako}
          disabled={busy||running} onChange={mako=>set({...profile,mako})}/></Row>
        {profile.mako && <>
          <Row><ToggleField label="Compatibilité HDR" checked={profile.hdr}
            description="Autorise le HDR avec MAKO. Active aussi le HDR dans Steam et dans le jeu."
            disabled={busy||running} onChange={hdr=>set({...profile,hdr})}/></Row>
          <Row><Picker label="Multiplicateur" selectedOption={profile.factor} disabled={busy||running}
            rgOptions={[2,3,4].map(data=>({data,label:"× "+data}))} onChange={o=>set({...profile,factor:Number(o.data)})}/></Row>
          <Row><Picker label="Mode MAKO" selectedOption={profile.mode} disabled={busy||running}
            rgOptions={Object.entries(modes).map(([data,label])=>({data,label}))} onChange={o=>set({...profile,mode:String(o.data)})}/></Row>
        </>}
        {!running && <Row><ButtonItem layout="below" disabled={busy||!!missing}
          description={missing?"Installe les composants manquants ci-dessous.":profile.opti?"Jeux solo compatibles uniquement. Évite les jeux avec anti-triche.":undefined}
          onClick={apply}>{pending?"Patiente…":"Appliquer au jeu"}</ButtonItem></Row>}
      </>}
      {msg && <Row><Field label={msg}/></Row>}
    </PanelSection>
    <PanelSection title="Composants">
      <Row><ToggleField label="Installation et mises à jour" checked={open||!!missing}
        disabled={!!missing} onChange={expand}/></Row>
      {(open||missing) && <>
        <Row><ButtonItem layout="below" disabled={busy} onClick={()=>install("check")}>Vérifier les versions</ButtonItem></Row>
        {(Object.keys(parts) as Part[]).map(k=>{
          const v=info?.installed[k], next=info?.latest[k];
          return <Row key={k}><ButtonItem layout="below" disabled={busy||running}
            label={parts[k]+" · "+(v||"Non installé")}
            description={(next?"Dernière version : "+next+". ":"")+(k==="opti"?"Version stable uniquement · FSR 4.1.2 INT8 Lite forcé. Réapplique ensuite tes profils.":"Moteur partagé avec MAKO. Les profils existants sont conservés.")}
            onClick={()=>install(k)}>{!v?"Installer":next===v?"Réinstaller":"Mettre à jour"}</ButtonItem></Row>
        })}
      </>}
      {info?.message && <Row><Field label={info.message}/></Row>}
    </PanelSection>
  </div>
}
export default definePlugin(()=>({
  name:"Legion FrameGen",titleView:<div className={staticClasses.Title}>Legion FrameGen</div>,
  content:<Content/>,icon:<LuGalleryHorizontalEnd/>
}));
