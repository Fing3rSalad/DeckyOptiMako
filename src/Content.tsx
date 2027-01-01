import { rememberMenuScroll } from "./menuScroll";
import { t, subscribeLanguage, language, followSteam } from "./i18n.ts";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { Focusable, GamepadButton, PanelSection, showModal } from "@decky/ui";
import { OptiCompatibility } from "./components/OptiCompatibility";
import { scroller, useTouchScroll } from "./touchScroll";
import { observePanelHeight } from "./panelHeight";
import { steamTitle } from "./steamTitle";
import { isShortcut } from "./launchOptions";
import { useSelectedGame } from "./hooks/useSelectedGame";
import { useApplyProfile } from "./hooks/useApplyProfile";
import { usePanel } from "./state/panel";
import {
  components,
  disabling,
  dialog,
  games as library,
  loadComponents,
  onDialog,
  pick,
  useFolds,
  viewed,
} from "./state/session";
import { PageBar } from "./components/PageBar";
import { adjacentPage, type Page, optiKey, connectionError, menuShortcuts, panelGame, sections, visibleParts, unityHint, type Game } from "./model";
import { maintenanceActions } from "./maintenance";
import { PickerModal } from "./components/PickerModal";
import { PanelStyles, PanelDivider, Footer } from "./components/Layout";
import { ProfileHeader } from "./components/ProfileHeader";
import { ExternalSection } from "./components/ExternalSection";
import { MakoSection } from "./components/MakoSection";
import { ShaderSection } from "./components/ShaderSection";
import { ScalerControls } from "./components/ScalerControls";
import { OptiSection } from "./components/OptiSection";
import { ComponentsSection } from "./components/ComponentsSection";

export function Content() {
  useSyncExternalStore(subscribeLanguage, language);
  const ref = useRef<HTMLDivElement>(null);
  const restoreMenu = useRef<() => boolean>();
  const settings = useTouchScroll<HTMLDivElement>();
  const [page, setPage] = useState<Page>("Framegen");
  const currentPage = useRef<HTMLDivElement>(null);
  function navigate(direction: -1 | 1) {
    restoreMenu.current = undefined;
    if (settings.current) settings.current.scrollTop = 0;
    currentPage.current?.focus({ preventScroll: true });
    setPage((previous) => adjacentPage(previous, direction));
  }
  const [record, setRecord] = useState<Game>();
  const [listing, setListing] = useState(false);
  const { shown, visible, qamVisible, selected, app, onMenuOpened, onPanelFocus } = useSelectedGame(ref);
  function saveMenuPosition() {
    restoreMenu.current = settings.current ? rememberMenuScroll(settings.current) : undefined;
  }
  function restoreMenuPosition() {
    const restore = restoreMenu.current;
    if (!restore) return;
    // Wait for Steam's focus scrolling and the updated option label to settle.
    settings.current?.ownerDocument.defaultView?.requestAnimationFrame(() => {
      if (restoreMenu.current === restore && restore()) restoreMenu.current = undefined;
    });
  }
  useLayoutEffect(() => {
    restoreMenu.current = undefined;
  }, [app, page]);
  useLayoutEffect(() => {
    if (qamVisible) restoreMenuPosition();
  }, [qamVisible]);
  useLayoutEffect(() => {
    if (!shown) return;
    const panel = ref.current;
    const viewport = scroller(panel);
    if (!panel || !viewport) return;
    return observePanelHeight(panel, viewport);
  }, [ref, shown]);
  const selectedRecord = record?.id === app ? record : undefined;
  const unavailable = !!selectedRecord?.unavailable;
  const id = unavailable ? undefined : selectedRecord?.id;
  const running = selected?.source === "running";
  const native = selectedRecord?.native ?? !!app;

  const panel = usePanel(id || "", native, running);
  const { profile, pending, edit, say } = panel;
  const info = useSyncExternalStore(components.subscribe, components.read);
  const bulk = useSyncExternalStore(disabling.subscribe, disabling.read);
  const busy = bulk || pending || !info || info.busy;
  const liveBusy = busy || (running && !!profile?.unconfirmed);
  useEffect(() => {
    return visible ? followSteam(SteamClient.Settings) : undefined;
  }, [visible]);
  const error = () => say(t(connectionError));
  useEffect(() => {
    if (!app) {
      setRecord(undefined);
      return;
    }
    let active = true;
    library
      .get(app)
      .then((items) => {
        if (!active) return;
        const game = panelGame(app, items[0], running, isShortcut(Number(app)));
        const title = game.removalOnly ? steamTitle(app) : undefined;
        setRecord(title ? { ...game, name: title } : game);
      })
      .catch(error);
    return () => {
      active = false;
    };
  }, [app, running, info?.installed.patcher, info?.installed.ref]);
  useEffect(() => {
    if (visible) loadComponents().catch(error);
  }, [visible]);
  async function chooseGame() {
    setListing(true);
    try {
      const games = await library.get("");
      if (!viewed.read() || !ref.current?.isConnected) return;
      onDialog(true);
      showModal(
        <PickerModal
          onDialog={onDialog}
          title={t("Choisir un jeu")}
          options={games.map((g) => ({ data: g.id, label: g.name + (g.shortcut ? t(" · Hors Steam") : "") }))}
          onPick={(o) => {
            const chosen = games.find((g) => g.id === String(o.data));
            if (chosen) {
              pick(chosen.id);
            }
          }}
        />
      );
    } catch {
      onDialog(false);
      error();
    } finally {
      setListing(false);
    }
  }
  const patcher = !!selectedRecord?.patcher;
  const refMode = selectedRecord?.refMode || "";

  const removalOnly = !!selectedRecord?.removalOnly && !running;
  const gameName = selected?.name || selectedRecord?.name;
  const { warning, applyProfile, askReset, dirty } = useApplyProfile(
    panel,
    info,
    refMode,
    patcher,
    running,
    busy,
    gameName,
    removalOnly,
    native,
    error
  );
  const missing =
    !removalOnly &&
    !!info &&
    !!profile &&
    ((profile.opti && !info.installed[optiKey(profile.channel)]) || (profile.mako && !info.installed.mako));
  const { advanced, config, setConfig, setAdvanced } = useFolds(app);
  const { showMako, showOptiSection } = sections(profile, running, native);
  const shortcuts = menuShortcuts(refMode).map(([name, key]) => name + " (" + key + ")").join(" · ");
  const available = visibleParts(
    native,
    refMode,
    id,
    info?.installed.ref || info?.repairRef,
    patcher,
    info?.installed.patcher,
    profile?.channel,
    info?.installed.nightly
  );
  const actions = maintenanceActions(panel, ref, error);
  return (
    <Focusable
      ref={ref}
      data-optimako-panel=""
      flow-children="column"
      onFocusCapture={onPanelFocus}
      onButtonDown={(event) => {
        if (!qamVisible || dialog.read()) return;
        const { button, is_repeat } = event.detail;
        if (button !== GamepadButton.BUMPER_LEFT && button !== GamepadButton.BUMPER_RIGHT) return;
        event.preventDefault();
        event.stopPropagation();
        if (!is_repeat) navigate(button === GamepadButton.BUMPER_LEFT ? -1 : 1);
      }}
    >
      <PanelStyles />
      <PageBar
        page={page}
        profileName={selected ? gameName || t("Jeu Steam ") + selected.appid : undefined}
        currentPage={currentPage}
        navigate={navigate}
        update={available.some((key) => info?.actions[key] === "update")}
      />
      <PanelDivider />
      <div
        ref={settings}
        data-optimako-settings=""
        onFocusCapture={restoreMenuPosition}
      >
        <ProfileHeader
          bridgeHint={page === "Upscaling" && profile?.opti ? unityHint(selectedRecord) : ""}
          page={page}
          panel={panel}
          selected={selected}
          listing={listing || bulk}
          chooseGame={chooseGame}
          removalOnly={removalOnly}
          dirty={dirty}
          busy={busy}
          missing={missing}
          applyProfile={applyProfile}
          warning={unavailable ? t("Jeu non installé ou bibliothèque inaccessible.") : warning}
          running={running}
          native={native}
          showMako={showMako}
        />
        {page === "Shaders" && profile && !removalOnly && (
          profile.external?.mako && !running ? (
            <ExternalSection kind="mako" panel={panel} busy={busy || (dirty && !panel.baseline?.repair)} />
          ) : (
            <ShaderSection key={profile.id} profile={profile} busy={busy || !!profile.unconfirmed} edit={edit}
              running={running} onMenuWillOpen={saveMenuPosition} onMenuOpened={onMenuOpened} />
          )
        )}
        {page === "Framegen" &&
          profile &&
          !removalOnly &&
          showMako &&
          (profile.external?.mako && !running ? (
            <ExternalSection kind="mako" panel={panel} busy={busy || (dirty && !panel.baseline?.repair)} />
          ) : (
            <MakoSection
              profile={profile}
              running={running}
              busy={liveBusy}
              edit={edit}
              onMenuWillOpen={saveMenuPosition}
              onMenuOpened={onMenuOpened}
              advanced={advanced}
              setAdvanced={setAdvanced}
            />
          ))}
        {page === "Upscaling" &&
          profile &&
          !removalOnly &&
          showOptiSection &&
          (profile.external?.opti && !running ? (
            <ExternalSection kind="opti" panel={panel} busy={busy || (dirty && !panel.baseline?.repair)} />
          ) : (
            <OptiSection
              native={native}
              gameName={gameName}
              key={app}
              profile={profile}
              busy={busy}
              edit={edit}
              onMenuWillOpen={saveMenuPosition}
              onMenuOpened={onMenuOpened}
              config={config}
              setConfig={setConfig}
              refMode={refMode}
              shortcuts={shortcuts}
              installed={info?.installed[optiKey(profile.channel)]}
            />
          ))}
        {page === "Upscaling" && running && profile?.settings.scaler && (profile.spatial?.active || profile.spatial?.resolution) && (
          <PanelSection>
            <ScalerControls profile={profile} busy={liveBusy} edit={edit} running />
          </PanelSection>
        )}
        {page === "Upscaling" && !native && profile && !profile.settings.scaler && gameName && (removalOnly || !showOptiSection || profile.external?.opti) && (
          <PanelSection>
            <OptiCompatibility key={app + ":" + gameName} title={gameName} />
          </PanelSection>
        )}
        {page === "Composants" && visible && (
          <ComponentsSection
            panel={panel}
            info={info}
            available={available}
            running={running}
            busy={busy}
            selected={!!selected}
            actions={actions}
            askReset={askReset}
          />
        )}
        <Footer />
      </div>
    </Focusable>
  );
}
