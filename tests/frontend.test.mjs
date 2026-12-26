import test from "node:test";
import assert from "node:assert/strict";
import { sharedSource, requestCache } from "../src/state/store.ts";
import { listStatus } from "../src/state/listStatus.ts";
import { liveQueue } from "../src/state/liveQueue.ts";
import {
  adjacentPage,
  panelGame,
  sections,
  profileChanged,
  visibleParts,
  timing,
  reserves,
  factors,
  connectionError,
} from "../src/model.ts";

test("R1 and L1 cycle through all three panels in opposite directions", () => {
  for (const [page, previous, next] of [
    ["Framegen", "Composants", "Upscaling"],
    ["Upscaling", "Framegen", "Composants"],
    ["Composants", "Upscaling", "Framegen"],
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
    reserves.map((f) => f.label),
    ["Off", "5%", "10%", "15%", "20%"]
  );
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
