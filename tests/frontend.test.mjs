import test from "node:test";
import assert from "node:assert/strict";
import { sharedSource, requestCache, panelVisibility } from "../src/state/store.ts";
import { listStatus } from "../src/state/listStatus.ts";
import { liveQueue } from "../src/state/liveQueue.ts";
import { steamLimit, watchSteamLimit } from "../src/state/steamLimit.ts";
import {
  hasFramegen, selectShaders, selectUpscaler, needsApply, currentLook, shaderPresets, switchLook,
  adjacentPage,
  unityHint,
  panelGame,
  sections,
  runtimeStatus,
  appliedConfig,
  displayVersion,
  menuShortcuts,
  profileChanged,
  visibleParts,
  timing,
  reserves,
  factors,
  partitionRange,
  partitionHint,
  partitionNeedsUpdate,
  canSmoothCadence,
  generationTypes,
  selectChoice,
  choiceLabels,
  modeOptions,
  controlOptions,
  boostOptions,
  connectionError,
} from "../src/model.ts";

test("Slider ticks follow the actual order and preserve full selected labels", () => {
  const movement = Object.entries(controlOptions.find(o => o.key === "movement").inputs)
    .map(([data, label]) => ({ data, label }));
  for (const [options, expected] of [
    [movement, ["Off", "Stick G", "Stick D", "WASD", "←↑↓→"]],
    [generationTypes, ["Fixe", "Adaptatif", "Cible"]],
    [modeOptions, ["Qualité", "Équilibré", "Perf.", "Perf. max"]],
    [boostOptions, ["Off", "Moyen", "Fort", "Max"]],
  ]) {
    assert.deepEqual(choiceLabels(options), expected.map((label, notchIndex) => ({ label, notchIndex })));
  }
  assert.equal(movement[2].label, "Stick droit");
  assert.equal(modeOptions[3].label, "Performance maximale");
});

test("Camera slider maps the right stick and ignores duplicate or invalid input", () => {
  const options = Object.entries(controlOptions.find(o => o.key === "camera").inputs)
    .map(([data, label]) => ({ data, label }));
  assert.deepEqual(selectChoice(options, "off", 2), { data: "right-stick", label: "Stick droit" });
  assert.equal(selectChoice(options, "right-stick", 0).data, "off");
  for (const n of [0, -1, 0.5, 4, NaN]) assert.equal(selectChoice(options, "off", n), undefined);
});

test("Generation selector pairs each mode with its French label", () => {
  assert.deepEqual(generationTypes.map(({ data, label }) => [data, label]), [
    ["fixed", "Fixe"], ["adaptive", "Adaptatif"], ["partitioned", "Partitionné"],
  ]);
});

test("Smooth cadence is available in adaptive and uncapped fixed modes", () => {
  const fixed = { adaptive: false, cap: 48, realFps: 0 };
  assert.equal(canSmoothCadence(fixed), false);
  assert.equal(canSmoothCadence({ ...fixed, cap: 0 }), true);
  assert.equal(canSmoothCadence({ ...fixed, adaptive: true }), true);
  assert.equal(canSmoothCadence({ ...fixed, cap: 0, realFps: 60 }), false);
});

test("Motion smoothing selector keeps the MAKO values for all four levels", () => {
  assert.deepEqual(boostOptions.map(({ data, label }) => [data, label]), [
    ["off", "Désactivé"], ["medium", "Moyen"], ["strong", "Fort"], ["extreme", "Extrême"],
  ]);
});

test("Partitioned uses the display, Steam limit and real FPS cap independently", () => {
  const settings = { refresh: 120, cap: 0, realFps: 0, target: 75 };
  assert.deepEqual(partitionRange(settings), { min: 24, max: 119, value: 60 });
  assert.deepEqual(partitionRange(settings, 90), { min: 18, max: 89, value: 45 });
  const saved = { ...settings, refresh: 90, realFps: 60 };
  assert.deepEqual(partitionRange(saved, 40), { min: 8, max: 39, value: 39 });
  assert.equal(partitionRange(saved, null).value, 60);
  assert.deepEqual(partitionRange({ ...settings, cap: 30, realFps: 52 }), { min: 24, max: 119, value: 52 });
});

test("Partition advice suggests exact ratios without changing the saved target", () => {
  const settings = { refresh: 144, realFps: 72 };
  const hint = (limit, realFps = 72) =>
    partitionHint(partitionRange({ ...settings, realFps }, limit), limit > 0 && limit < 144);
  assert.match(hint(90), /×1,25.*45 FPS réels \(×2\).*limite Steam/);
  assert.match(hint(120), /×1,67.*60 FPS réels/);
  assert.match(hint(90, 45), /×2\.$/);
  assert.match(hint(144), /×2\.$/);
  assert.match(hint(0), /×2\.$/);
  assert.match(hint(0, 50), /48 FPS réels \(×3\)/);
  assert.doesNotMatch(hint(89), /FPS réels/);
  assert.equal(partitionRange(settings, 90).value, 72);
});

test("Recalculation stays available until MAKO recovers after a Steam cap", () => {
  const normal = { settings: { refresh: 144, realFps: 72 }, appliedReal: 72, appliedMultiplier: 2 };
  for (const outputLimit of [0, 144, null]) {
    assert.equal(partitionNeedsUpdate({ ...normal, outputLimit }), false);
    assert.equal(partitionNeedsUpdate({ ...normal, outputLimit, appliedReal: 47 }), true);
  }
  assert.equal(partitionNeedsUpdate({ ...normal, outputLimit: 48, appliedReal: 47 }), false);
  assert.equal(partitionNeedsUpdate({ ...normal, appliedMultiplier: 3 }), true);
});

test("Each game remembers each preset across switches, off and reload, including beta10 intensity", () => {
  const preset = id => shaderPresets.find(p => p.data === id);
  const choose = (s, id) => ({ ...s, ...switchLook(s, preset(id)) });
  const original = { ...preset("hdr").values, shaderIntensity: 75, shaderAA: "smaa" };
  for (const intensity of [50, 150]) {
    let s = { ...original, shaderIntensity: intensity };
    const saved = new Map([["hdr", intensity]]);
    for (const { data } of shaderPresets) {
      if (data === "hdr" || data === "off") continue;
      s = choose(s, data);
      assert.equal(s.shaderIntensity, 100);
      s.shaderIntensity = 80 + saved.size * 5;
      saved.set(data, s.shaderIntensity);
    }
    s = JSON.parse(JSON.stringify(choose(s, "off")));
    for (const [id, value] of saved) {
      s = choose(s, id);
      assert.equal(currentLook(s), id);
      assert.equal(s.shaderIntensity, value);
      assert.equal(s.shaderAA, "smaa");
    }
  }
});

test("Shader presets replace the look independently of AA and recognize beta6 profiles", () => {
  const old = { shaderChain: "makoHDRLook", shaderPower: 130, shaderRadius1: 793, shaderRadius2: 870,
    shaderSharpen: "none", shaderVibrance: 50, shaderAA: "smaa", shaders: true };
  assert.equal(currentLook(old), "hdr");
  assert.equal(currentLook({ ...old, shaderPower: 131 }), "custom");
  assert.equal(currentLook({ ...old, shaderSharpen: "dls" }), "custom");
  for (const previous of shaderPresets) for (const next of shaderPresets) {
    const updated = { ...old, ...previous.values, ...next.values };
    assert.equal(updated.shaderAA, "smaa");
    assert.equal(updated.shaders, true);
    assert.equal(currentLook(updated), next.data);
    assert.equal(currentLook({ ...updated, shaderIntensity: 145 }), next.data);
    assert.equal(currentLook({ ...updated, shaderAA: "none" }), next.data);
    if (next.data === "off") {
      assert.equal(updated.shaderChain, "");
      assert.equal(updated.shaderSharpen, "none");
    }
  }
});

test("Shaders can run alone and survive scaler and framegen changes", () => {
  const initial = { mako: false, opti: false, settings: { scaler: false, scalerOnly: false, shaders: false } };
  const solo = { ...initial, ...selectShaders(initial, true) };
  assert.ok(solo.mako && !hasFramegen(solo));
  assert.ok(needsApply(initial, solo));
  assert.ok(needsApply(solo, { ...solo, settings: { ...solo.settings, shaderChain: "makoCurves" } }));
  assert.equal(selectShaders(solo, false).mako, false);
  const both = { ...solo, ...selectUpscaler(solo, "mako") };
  assert.ok(selectShaders(both, false).mako);
  assert.deepEqual(selectUpscaler(both, "off"), solo);
  assert.ok(selectShaders({ ...initial, mako: true }, false).mako);
});

test("R1 and L1 cycle through all four panels in opposite directions", () => {
  for (const [page, previous, next] of [
    ["Framegen", "Composants", "Upscaling"],
    ["Upscaling", "Framegen", "Shaders"],
    ["Shaders", "Upscaling", "Composants"],
    ["Composants", "Shaders", "Framegen"],
  ]) {
    assert.equal(adjacentPage(page, -1), previous);
    assert.equal(adjacentPage(page, 1), next);
  }
});

test("A game follows only its selected OptiScaler channel", () => {
  const versions = { opti: "0.9.5", nightly: "nightly-20261221-08d1e649" };
  const p = {id:"42", opti:true, channel:"nightly", version:versions.nightly, refMode:""};
  assert.equal(profileChanged(false,p,p,"",versions),false);
  assert.equal(profileChanged(false,p,{...p,channel:"stable"},"",versions),true);
  assert.equal(profileChanged(false,p,p,"",{...versions,opti:"0.9.6"}),false);
  assert.equal(profileChanged(false,p,p,"",{...versions,nightly:"new"}),true);
  assert.deepEqual(visibleParts(false,"","42","",false,"","nightly"),["nightly","mako"]);
  assert.deepEqual(visibleParts(false,"",undefined,"",false,"",undefined,versions.nightly),["opti","nightly","mako"]);
});

test("Enabling OptiScaler and switching channels keeps the new profile applicable", () => {
  const installed = { opti: "stable-build", nightly: "nightly-build" };
  for (const [from, to] of [["stable", "nightly"], ["nightly", "stable"]]) {
    const saved = { id: "42", opti: false, channel: from, refMode: "" };
    const enabled = { ...saved, opti: true };
    const draft = { ...enabled, channel: to };
    assert.equal(profileChanged(false, saved, draft, "", installed), true);
    assert.equal(profileChanged(false, enabled, draft, "", installed), true);
    assert.equal(profileChanged(false, draft, draft, "", installed), false);
  }
});

test("An absent Steam game offers no fresh profile, but a saved one remains removable", () => {
  assert.equal(panelGame("42", undefined, false, false).unavailable, true);
  assert.equal(panelGame("42", undefined, true, false).unavailable, false);
  const old = { id: "42", removalOnly: true };
  assert.equal(panelGame("42", old, false, false), old);
  const installed = { id: "42", native: true };
  assert.equal(panelGame("42", installed, false, false), installed);
});

test("The orphan hint is shared, refreshed and hidden on errors or stale reads", async () => {
  const requests = [];
  const status = listStatus(() => {
    const req = Promise.withResolvers();
    requests.push(req);
    return req.promise;
  });
  const a = status.subscribe(() => {});
  const b = status.subscribe(() => {});
  assert.equal(requests.length, 1);
  assert.equal(status.read(), false);
  const next = status.refresh();
  requests[1].resolve([{ id: "45" }]);
  await next;
  requests[0].resolve([]);
  await requests[0].promise;
  assert.equal(status.read(), false);
  const deleted = status.refresh();
  requests[2].resolve([]);
  await deleted;
  assert.equal(status.read(), true);
  const failed = status.refresh();
  requests[3].reject(new Error("offline"));
  await assert.rejects(failed);
  assert.equal(status.read(), false);
  a();
  b();
  const c = status.subscribe(() => {});
  assert.equal(requests.length, 5);
  requests[4].resolve([]);
  c();
});

test("Integration and orphan hints reflect independent lists after disabling games", async () => {
  let profiles = [{ id: "42" }];
  const active = listStatus(async () => profiles);
  const orphans = listStatus(async () => []);
  const a = active.subscribe(() => {});
  const b = orphans.subscribe(() => {});
  await Promise.resolve();
  assert.equal(active.read(), false);
  assert.equal(orphans.read(), true);
  profiles = [];
  await active.refresh();
  assert.equal(active.read(), true);
  profiles = [{ id: "45" }];
  await active.refresh();
  assert.equal(active.read(), false);
  assert.equal(orphans.read(), true);
  a();
  b();
});

const profile = {
  id: "42",
  mako: true,
  opti: true,
  hdr: false,
  zink: false,
  factor: 2,
  hook: "dxgi.dll",
  mode: "balanced",
  refMode: "",
  settings: { adaptive: false, cap: 0, target: 144, reserve: 0 },
};

test("MAKO Scaler can replace OptiScaler without starting frame generation", () => {
  const saved = { ...profile, mako: false, settings: { ...profile.settings, scaler: false, scalerOnly: false } };
  const solo = { ...saved, ...selectUpscaler(saved, "mako") };
  assert.equal(solo.opti, false);
  assert.equal(solo.mako, true);
  assert.equal(hasFramegen(solo), false);
  assert.equal(selectUpscaler(solo, "off").mako, false);
  assert.deepEqual(selectUpscaler(solo, "opti"), { mako: false, opti: true, settings: saved.settings });
  const combined = { ...solo, settings: { ...solo.settings, scalerOnly: false } };
  assert.ok(needsApply(solo, combined));
  assert.ok(hasFramegen(combined));
  assert.ok(selectUpscaler(combined, "off").mako);
  assert.ok(selectUpscaler(combined, "opti").mako);
  assert.equal(needsApply(combined, combined), false);
  assert.ok(needsApply({ ...combined, needsToml: true }, combined));
  for (const [k,v] of Object.entries({ autoScale: true, sharpness: 50, scaleTenths: 15, smaa: true, supersampling: true }))
    assert.ok(needsApply(combined, { ...combined, settings: { ...combined.settings, [k]: v } }));
  const spatial = { active: true, resolution: "1280×800 → 1920×1200", smaa: true };
  assert.deepEqual(appliedConfig({ ...solo, spatial }, true, "Upscaling"),
    [["MAKO Scaler", "1280×800 → 1920×1200 · SMAA"]]);
  const fallback = { ...solo, spatial: { ...spatial, nativeFallback: true } };
  assert.equal(appliedConfig(fallback, true, "Upscaling")[0][0], "Native");
  const capped = { ...solo, spatial: { ...spatial, effectiveFactor: 1.5 } };
  assert.deepEqual(appliedConfig(capped, true, "Upscaling")[1], ["Facteur effectif", "1,5×"]);
});

test("A late intersection cannot reopen a closed panel or activate its replacement", () => {
  const callbacks = [];
  const view = {
    IntersectionObserver: class {
      constructor(callback) { callbacks.push(callback); }
      observe() {}
      disconnect() {}
    },
  };
  const panel = { ownerDocument: { defaultView: view } };
  let closes = 0;
  const session = panelVisibility(() => closes++);
  const transitions = [];
  session.subscribe(() => transitions.push(session.read()));
  for (let i = 0; i < 100; i++) {
    const close = session.watch(panel);
    const stale = callbacks.at(-1);
    close();
    const closeDecky = session.watch(panel);
    const closeQuickTab = session.watch(panel);
    const current = callbacks.at(-1);
    stale([{ isIntersecting: true }]);
    current([{ isIntersecting: false }]);
    assert.equal(session.read(), false);
    current([{ isIntersecting: true }]);
    closeDecky();
    assert.equal(session.read(), true);
    closeQuickTab();
    current([{ isIntersecting: true }]);
    assert.equal(session.read(), false);
  }
  assert.equal(closes, 100);
  assert.equal(transitions.length, 200);
});

test("A second panel can take over without resetting the selected game", () => {
  const panel = { ownerDocument: { defaultView: {} } };
  let closes = 0;
  const session = panelVisibility(() => closes++);
  const first = session.watch(panel);
  const second = session.watch(panel);
  first();
  assert.equal(closes, 0);
  assert.equal(session.read(), true);
  second();
  assert.equal(closes, 1);
  assert.equal(session.read(), false);
});

test("Decky and Quick Tab share one listener until both close", () => {
  let starts = 0,
    stops = 0,
    emit;
  const source = sharedSource(null, (send) => {
    starts++;
    emit = send;
    return () => stops++;
  });
  const a = [],
    b = [];
  const closeA = source.subscribe(() => a.push(source.read()));
  const closeB = source.subscribe(() => b.push(source.read()));
  emit(42);
  emit(42);
  closeA();
  assert.equal(stops, 0);
  emit(43);
  closeB();
  assert.deepEqual(a, [42]);
  assert.deepEqual(b, [42, 43]);
  assert.equal(starts, 1);
  assert.equal(stops, 1);
  assert.equal(source.read(), null);
});

test("A stale failure cannot evict a newer request for the same game", async () => {
  const requests = [];
  const cache = requestCache(() => {
    const req = Promise.withResolvers();
    requests.push(req);
    return req.promise;
  });
  const stale = cache.get("42");
  assert.equal(cache.get("42"), stale);
  cache.clear();
  const current = cache.get("42");
  requests[0].reject(new Error("offline"));
  await assert.rejects(stale);
  assert.equal(cache.get("42"), current);
  requests[1].reject(new Error("offline"));
  await assert.rejects(current);
  const retry = cache.get("42");
  requests[2].resolve(profile);
  assert.equal(await retry, profile);
});

test("Only changes requiring a stopped game trigger Apply", () => {
  const dirty = (patch, running = false) => profileChanged(running, profile, { ...profile, ...patch }, "");
  for (const patch of [
    { factor: 4 },
    { mode: "quality" },
    { settings: { ...profile.settings, reserve: 10 } },
  ])
    assert.equal(dirty(patch), false);
  for (const patch of [{ zink: true }, { hdr: true }, { hook: "winmm.dll" }, { mako: false }, { opti: false }]) {
    assert.equal(dirty(patch), true);
    assert.equal(dirty(patch, true), false);
  }
  assert.equal(dirty({ id: "43", mako: false }), false);
});

test("Native games, Rise and the home page expose the appropriate components", () => {
  assert.deepEqual(visibleParts(true, "", "42", "v1"), ["mako"]);
  assert.deepEqual(visibleParts(false, "", "42", "v1"), ["opti", "mako"]);
  assert.deepEqual(visibleParts(false, "rise", "1446780"), ["opti", "mako", "ref"]);
  assert.deepEqual(visibleParts(false, "", undefined, "v1"), ["opti", "mako", "ref"]);
  assert.equal(sections(profile, false, true).showOptiSection, false);
  assert.equal(sections({ ...profile, opti: false }, false, true).showOptiSection, true);
});

test("Menu shortcuts use one row per installed component", () => {
  assert.deepEqual(menuShortcuts(""), [["OptiScaler", "Inser"]]);
  for (const mode of ["rise", "standard"]) {
    assert.deepEqual(menuShortcuts(mode), [["OptiScaler", "Inser"], ["REFramework", "F10"]]);
  }
});

test("Applied configuration only shows deployed versions in game on Upscaling", () => {
  const rise = { ...profile, hook: "d3d12.dll", channel: "nightly",
    version: "nightly-20260501-1234abcd", refVersion: "r123" };
  assert.deepEqual(appliedConfig(rise, true, "Upscaling"), [
    ["OptiScaler", "Nightly · 01/05/2026"], ["Hook", "d3d12.dll"], ["REFramework", "r123"],
  ]);
  assert.deepEqual(appliedConfig({ ...profile, channel: "stable", version: "v1", patcherVersion: "v2" }, true, "Upscaling"),
    [["OptiScaler", "Stable · v1"], ["Hook", "dxgi.dll"], ["OptiPatcher", "v2"]]);
  for (const page of ["Framegen", "Composants"]) assert.deepEqual(appliedConfig(rise, true, page), []);
  assert.deepEqual(appliedConfig(rise, false, "Upscaling"), []);
  assert.deepEqual(appliedConfig({ ...rise, opti: false }, true, "Upscaling"), []);
  assert.deepEqual(appliedConfig(undefined, true, "Upscaling"), []);
});

test("Rise keeps status rows on their own tabs, including missing components", () => {
  const empty = { indicators: [], makoIssue: undefined };
  for (const seen of [true, false]) {
    const rise = {
      indicators: { OptiScaler: true, REFramework: seen },
      loaded: seen ? ["MAKO", "OptiScaler", "REFramework"] : ["OptiScaler"],
      issues: seen ? [] : ["REFramework non détecté", "MAKO non détecté"],
    };
    assert.deepEqual(runtimeStatus(rise, true, "Composants"), empty);
    assert.deepEqual(runtimeStatus(rise, true, "Upscaling"), {
      ...empty, indicators: [["OptiScaler", true], ["REFramework", seen]],
    });
    assert.deepEqual(runtimeStatus(rise, true, "Framegen"), {
      ...empty, makoIssue: seen ? undefined : "MAKO non détecté",
    });
    assert.deepEqual(runtimeStatus(rise, false, "Upscaling"), empty);
  }
});

test("In-game controls follow the components actually loaded", () => {
  for (const loaded of [[], ["MAKO"]]) {
    const result = sections({ ...profile, loaded }, true, false);
    assert.equal(result.showMako, loaded.length > 0);
    assert.equal(result.showOptiSection, false);
  }
  assert.deepEqual(
    factors.map((f) => f.label),
    ["1X", "2X", "3X", "4X"]
  );
  assert.deepEqual(
    reserves.map(({ data, label }) => [data, label]),
    [[0, "Off"], [5, "5%"], [10, "10%"], [15, "15%"], [20, "20%"]]
  );
});

test("Steam events coalesce, ignore duplicates and never poll while idle", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let app = "692890", notify, reads = 0;
  const calls = [];
  const settings = { gamescope_enable_app_target_framerate: true, gamescope_app_target_framerate: 144 };
  globalThis.settingsStore = { get clientSettings() { reads++; return settings; } };
  t.after(() => delete globalThis.settingsStore);
  const stop = watchSteamLimit({
    RegisterForSettingsChanges(fn) { notify = fn; return { unregister() { notify = undefined; } }; }
  }, () => app, async (...args) => { calls.push(args); return "ok"; });
  t.mock.timers.tick(60000);
  assert.equal(reads, 1);
  settings.gamescope_app_target_framerate = 48;
  notify(); notify();
  t.mock.timers.tick(400);
  await Promise.resolve();
  notify();
  t.mock.timers.tick(400);
  settings.gamescope_disable_framelimit = true;
  notify();
  t.mock.timers.tick(400);
  await Promise.resolve();
  settings.gamescope_disable_framelimit = false;
  notify();
  app = "42";
  t.mock.timers.tick(400);
  notify();
  stop();
  t.mock.timers.tick(60000);
  assert.equal(notify, undefined);
  assert.deepEqual(calls, [["692890", 48], ["692890", 0]]);
});

test("Busy Steam limit writes retry only within bounds, recheck the game and accept later events", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let notify, app = "45", calls = 0;
  const clientSettings = { gamescope_disable_framelimit: true, gamescope_enable_app_target_framerate: true, gamescope_app_target_framerate: 48 };
  globalThis.settingsStore = { clientSettings };
  t.after(() => delete globalThis.settingsStore);
  const stop = watchSteamLimit({
    RegisterForSettingsChanges(fn) { notify = fn; return { unregister() {} }; }
  }, () => app, async () => { calls++; return "retry"; });
  clientSettings.gamescope_disable_framelimit = false;
  notify();
  for (const ms of [350,400,1200,3000,60000,60000]) {
    t.mock.timers.tick(ms);
    await Promise.resolve();
  }
  assert.equal(calls, 4);
  notify();
  t.mock.timers.tick(350);
  await Promise.resolve();
  app = "46";
  t.mock.timers.tick(60000);
  assert.equal(calls, 5);
  notify();
  t.mock.timers.tick(350);
  await Promise.resolve();
  stop();
  t.mock.timers.tick(60000);
  assert.equal(calls, 6);
});

test("Steam keeps only the last cap during a save, including a return to the original value", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let notify, finish;
  const calls = [];
  const clientSettings = { gamescope_enable_app_target_framerate: true, gamescope_app_target_framerate: 144 };
  globalThis.settingsStore = { clientSettings };
  t.after(() => delete globalThis.settingsStore);
  const stop = watchSteamLimit({
    RegisterForSettingsChanges(fn) { notify = fn; return { unregister() {} }; }
  }, () => "45", (_, limit) => {
    calls.push(limit);
    return new Promise(resolve => { finish = resolve; });
  });
  for (const fps of [48,72,144]) {
    clientSettings.gamescope_app_target_framerate = fps;
    notify();
    t.mock.timers.tick(420);
  }
  assert.deepEqual(calls, [48]);
  finish("written");
  await Promise.resolve();
  assert.deepEqual(calls, [48,144]);
  finish("ok");
  await Promise.resolve();
  stop();
});

test("Recalculation reads Steam at send time, including removal of a 48 FPS cap", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  assert.equal(steamLimit(), null);
  const clientSettings = { gamescope_enable_app_target_framerate: true, gamescope_app_target_framerate: 48 };
  globalThis.settingsStore = { clientSettings };
  t.after(() => delete globalThis.settingsStore);
  const sent = [];
  const enqueue = liveQueue(async (...args) => { sent.push(args[5]); return {}; }, profile, true, () => {});
  for (const disabled of [false, true]) {
    enqueue({ ...profile, settings: { ...profile.settings, realFps: 60 } });
    clientSettings.gamescope_disable_framelimit = disabled;
    t.mock.timers.tick(timing.live);
    await new Promise(setImmediate);
  }
  assert.deepEqual(sent, [48, 0]);
  clientSettings.gamescope_disable_framelimit = false;
  clientSettings.gamescope_enable_app_target_framerate = false;
  assert.equal(steamLimit(), null);
});

test("Live recalculation updates the display without replacing the FPS preference", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const display = [];
  const saved = { ...profile, settings: { ...profile.settings, realFps: 60 } };
  let outputLimit = 40;
  const enqueue = liveQueue(
    async () => ({ outputLimit, refresh: 90 }), saved, true, () => {},
    (limit, refresh) => display.push(partitionRange({ ...saved.settings, refresh }, limit).value)
  );
  for (outputLimit of [40, null]) {
    enqueue(saved);
    t.mock.timers.tick(timing.live);
    await new Promise(setImmediate);
  }
  assert.deepEqual(display, [39, 60]);
});

test("Rapid changes are serialized and a failure restores the last successful setting", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const first = Promise.withResolvers(),
    calls = [],
    reports = [];
  const enqueue = liveQueue(
    (id, factor) => {
      calls.push(factor);
      return calls.length === 1 ? first.promise : Promise.resolve({ error: "busy" });
    },
    profile,
    true,
    (...args) => reports.push(args)
  );
  const saved = { ...profile, factor: 3 };
  enqueue(saved);
  t.mock.timers.tick(timing.live);
  enqueue(profile);
  enqueue({ ...profile, factor: 4 });
  t.mock.timers.tick(timing.live);
  assert.deepEqual(calls, [3]);
  first.resolve({ message: "ok" });
  await new Promise(setImmediate);
  assert.deepEqual(calls, [3, 4]);
  assert.deepEqual(reports, [["busy", saved]]);
});

test("A lost Decky connection restores the saved profile", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const reports = [];
  const enqueue = liveQueue(
    async () => {
      throw new Error("offline");
    },
    profile,
    true,
    (...args) => reports.push(args)
  );
  enqueue({ ...profile, factor: 0 });
  t.mock.timers.tick(timing.live);
  await new Promise(setImmediate);
  assert.deepEqual(reports, [[connectionError, profile]]);
});

test("OptiPatcher hides the time but detects a second update on the same day", () => {
  const saved = { ...profile, patcherVersion: "2026-12-15 18:15:56" };
  assert.equal(displayVersion(saved.patcherVersion), "15/12/2026");
  assert.deepEqual(appliedConfig(saved, true, "Upscaling").at(-1), ["OptiPatcher", "15/12/2026"]);
  assert.equal(profileChanged(false, saved, saved, "", { patcher: "2026-12-15 19:00:00" }, true), true);
});

test("OptiPatcher is scoped to compatible games and prompts reapplication only when needed", () => {
  assert.deepEqual(visibleParts(false, "", "42", "r1", true), ["opti", "mako", "patcher"]);
  assert.deepEqual(visibleParts(false, "", undefined, "", false, "v1"), ["opti", "mako", "patcher"]);
  assert.deepEqual(visibleParts(true, "", "42", "", true), ["mako"]);
  const installed = { patcher: "2026-12-15 18:15:56" };
  const saved = { ...profile, patcherVersion: installed.patcher };
  assert.equal(profileChanged(false, profile, profile, "", installed, true), true);
  assert.equal(profileChanged(false, saved, saved, "", installed, true), false);
  assert.equal(profileChanged(false, saved, saved, "", { patcher: "new" }, true), true);
  assert.equal(profileChanged(true, saved, saved, "", { patcher: "new" }, true), false);
});

test("Newly supported games only need reapplication when OptiScaler is active and the game is closed", () => {
  assert.deepEqual(visibleParts(false, "standard", "1364780", "r1480"), ["opti", "mako", "ref"]);
  assert.deepEqual(visibleParts(true, "", "1364780", "r1480"), ["mako"]);
  const off = { ...profile, opti: false };
  const applied = { ...profile, refMode: "standard", refVersion: "r1480" };
  const installed = { ref: "r1480" };
  assert.equal(profileChanged(false, profile, profile, "standard", installed), true);
  assert.equal(profileChanged(true, profile, profile, "standard", installed), false);
  assert.equal(profileChanged(false, off, off, "standard", installed), false);
  assert.equal(profileChanged(false, applied, applied, "standard", installed), false);
});

test("Unity bridge instructions cover the Steam catalogue and exclude shortcuts", async () => {
  const {default: profiles} = await import("../py_modules/multifg/unity_bridge.json", {with:{type:"json"}});
  const {default: messages} = await import("../src/translations.json", {with:{type:"json"}});
  assert.equal(Object.keys(profiles).length,19);
  for (const [id, profile] of Object.entries(profiles)) {
    assert.ok(messages[profile.hint],profile.name);
    assert.ok(unityHint({id}));
    for (const flag of ["native","shortcut","removalOnly","unavailable"])
      assert.equal(unityHint({id,[flag]:true}),"");
  }
  assert.match(unityHint({id:"1062520"}),/Force TAA/);
  assert.match(unityHint({id:"2564520"}),/75/);
  assert.equal(unityHint({id:"42"}),"");
});

test("Live URP scale coalesces changes while waiting for an acknowledgement", async t => {
  const { scaleQueue } = await import("../src/state/scaleQueue.ts");
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const calls = [], reports = [];
  let release;
  const enqueue = scaleQueue("1062520", (id, value) => {
    calls.push([id,value]);
    return new Promise(resolve => { release = resolve; });
  }, (...args) => reports.push(args));
  enqueue(65);
  enqueue(70);
  t.mock.timers.tick(timing.live);
  enqueue(75);
  enqueue(80);
  t.mock.timers.tick(timing.live);
  assert.deepEqual(calls, [["1062520",70]]);
  release({confirmed:true});
  await new Promise(setImmediate);
  assert.deepEqual(calls, [["1062520",70],["1062520",80]]);
  release({confirmed:false});
  await new Promise(setImmediate);
  assert.deepEqual(reports, [[70,{confirmed:true},false],[80,{confirmed:false},true]]);
  const p = {id:"1062520",opti:true,urpScale:75,refMode:""};
  assert.ok(profileChanged(false,p,{...p,urpScale:60},""));
  assert.equal(profileChanged(true,p,{...p,urpScale:60},""),false);
});
