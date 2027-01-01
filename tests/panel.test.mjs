import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
import * as model from "../src/model.ts";
import { liveQueue } from "../src/state/liveQueue.ts";
import * as store from "../src/state/store.ts";
import * as i18n from "../src/i18n.ts";
import defaults from "../py_modules/multifg/defaults.json" with { type: "json" };

// Load the panel without Steam or React. Observe drafts at the queue boundary.
function panelFixture(running, write, id = "45") {
  const Router = { MainRunningApp: { appid: 45 } };
  const writes = [];
  const modules = {
    "../model": model, "./store": store, "../i18n.ts": i18n,
    "./liveQueue": { liveQueue: write ? liveQueue : () => value => writes.push(value) },
    "./scaleQueue": { scaleQueue: () => () => {} },
    react: { useSyncExternalStore: (_, read) => read() },
    "@decky/ui": { Router }, "../backend": { liveMako: write }, "./steamLimit": {}, "../launchOptions": {},
  };
  const source = readFileSync(new URL("../src/state/panel.ts", import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const api = {};
  new Function("require", "exports", outputText)(id => modules[id], api);
  const panel = api.usePanel(id, false, running);
  const profile = { id, mako: true, opti: false, factor: 2, unconfirmed: true,
    settings: { ...defaults.tuning, scaler: true, shaders: true } };
  panel.reset(profile);
  return { panel, profile, writes, api, Router };
}

test("Framegen and scaling share one FP16 draft until Apply, never a live edit", () => {
  for (const [scaler, scalerOnly] of [[false,false], [true,true], [true,false]]) {
    const { panel, profile, writes } = panelFixture(false);
    const saved = { ...profile, opti: false, unconfirmed: false, settings: { ...profile.settings, scaler, scalerOnly } };
    panel.reset(saved);
    assert.equal(saved.settings.fp16, true);
    panel.edit({}, { fp16: false });
    const draft = panel.read().profile;
    assert.equal(draft.settings.fp16, false);
    assert.ok(model.needsApply(saved, draft));
    assert.equal(model.selectUpscaler(draft, scaler ? "off" : "mako").settings.fp16, false);
    panel.edit({}, { fp16: true });
    assert.equal(model.needsApply(saved, panel.read().profile), false);
    panel.edit({}, { fp16: false });
    panel.edit({ factor: 3 }, {}, true);
    assert.equal(writes.length, 0);
  }
  const { panel, profile, writes } = panelFixture(true);
  panel.reset({ ...profile, unconfirmed: false });
  panel.edit({}, { fp16: false }, true);
  assert.equal(panel.read().profile.settings.fp16, true);
  assert.equal(writes.length, 0);
});

test("Unconfirmed live edits preserve the Steam warning and every displayed value", () => {
  const { panel, profile, writes } = panelFixture(true);
  panel.say("Steam pending");
  const before = panel.read();
  panel.edit({}, { sharpness: 55 }, true);
  panel.edit({ factor: 3 }, {}, true);
  panel.edit({}, { shaderAA: "fxaa" }, true);
  assert.equal(panel.read(), before);
  assert.equal(writes.length, 0);
  panel.reset({ ...profile, unconfirmed: false });
  panel.edit({}, { sharpness: 55 }, true);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].settings.sharpness, 55);
});

test("A closed game still permits edits before reapplying unconfirmed options", () => {
  const { panel, writes } = panelFixture(false);
  panel.edit({}, { sharpness: 55 });
  assert.equal(panel.read().profile.settings.sharpness, 55);
  assert.equal(writes.length, 0);
});

function scalerFields(panel, running) {
  const source = readFileSync(new URL("../src/components/ScalerControls.tsx", import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    fileName: "ScalerControls.tsx",
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
  });
  const fields = [];
  const render = (_, props) => { if (props.label) fields.push(props); };
  const modules = {
    "../model": model, "../i18n.ts": { t: key => key }, "@decky/ui": {}, "./MakoLaunchOptions": {},
    "react/jsx-runtime": { jsx: render, jsxs: render },
  };
  const api = {};
  new Function("require", "exports", outputText)(id => modules[id], api);
  api.ScalerControls({ profile: panel.read().profile, running, edit: panel.edit, busy: false });
  return fields;
}

test("In-game scaler exposes only sharpness and SMAA, even with FG active", () => {
  const { panel, profile, writes } = panelFixture(true);
  panel.reset({ ...profile, unconfirmed: false });
  const fields = scalerFields(panel, true);
  assert.deepEqual(fields.map(f => f.label), ["Netteté · {0} %", "SMAA avant agrandissement"]);
  fields[0].onChange(50);
  fields[1].onChange(true);
  assert.equal(writes.length, 2);
  assert.deepEqual(writes[1].settings, { ...profile.settings, sharpness: 50, smaa: true });
});

test("Closed-game supersampling replaces legacy factors only on explicit edits", () => {
  for (const [autoScale, scaleTenths, supersampling, checked] of [
    [true, 15, true, false], [false, 13, true, true], [false, 20, false, false],
  ]) {
    const { panel, profile, writes } = panelFixture(false);
    const settings = { ...profile.settings, autoScale, scaleTenths, supersampling, fp16: false };
    panel.reset({ ...profile, settings, unconfirmed: false });
    const [toggle] = scalerFields(panel, false);
    assert.equal(toggle.label, "Suréchantillonnage");
    assert.equal(toggle.checked, checked);
    assert.deepEqual(panel.read().profile.settings, settings);
    toggle.onChange(!checked);
    assert.deepEqual(panel.read().profile.settings, { ...settings, autoScale: false, scaleTenths: 20, supersampling: !checked });
    assert.equal(model.needsApply(panel.read().baseline, panel.read().profile), true);
    assert.deepEqual(panel.read().baseline.settings, settings);
    assert.equal(writes.length, 0);
  }
});

test("Stale resolution events cannot change a running profile", () => {
  const { panel, profile, writes } = panelFixture(true);
  panel.reset({ ...profile, unconfirmed: false });
  const before = panel.read();
  for (const delta of [{ autoScale: true }, { scaleTenths: 10 }, { supersampling: true }, { scaler: false }, { scalerOnly: true }]) {
    panel.edit({}, delta, true);
    panel.edit({ settings: { ...profile.settings, ...delta } });
  }
  assert.equal(panel.read(), before);
  assert.equal(writes.length, 0);
});

test("beta15 logging is retired only on explicit Apply with the game closed", () => {
  for (const running of [true, false]) {
    const { panel, profile, writes } = panelFixture(running);
    const saved = { ...profile, unconfirmed: false };
    panel.reset(saved);
    assert.equal(saved.settings.presentDiagnostics, false);
    panel.edit({}, { presentDiagnostics: true }, true);
    const next = panel.read().profile;
    assert.equal(next.settings.presentDiagnostics, false);
    const old = { ...saved, settings: { ...saved.settings, presentDiagnostics: true, fp16: false } };
    panel.reset(old);
    const { baseline, profile: draft } = panel.read();
    assert.equal(baseline.settings.presentDiagnostics, true);
    assert.deepEqual(draft.settings, { ...old.settings, presentDiagnostics: running });
    assert.equal(model.needsApply(old, draft), !running);
    assert.equal(writes.length, 0);
  }
});

test("Steam cap sync retains the original manual factor", () => {
  const { panel, profile, writes } = panelFixture(true);
  panel.reset({ ...profile, appliedReal: 72, unconfirmed: false,
    settings: { ...profile.settings, realFps: 72, supersampling: true, scaleTenths: 13 } });
  panel.syncLimit(48);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].settings.scaleTenths, 13);
  assert.equal(writes[0].settings.supersampling, true);
  assert.equal(writes[0].outputLimit, 48);
});
