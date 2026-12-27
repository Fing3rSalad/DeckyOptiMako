import test from "node:test";
import assert from "node:assert/strict";
import { disableBatch } from "../src/disableAll.ts";
import { timing } from "../src/model.ts";

timing.steamConfirm = 1;
const items = ["45", "46", "47", "3885287337"].map((id) => ({ id, name: "Game " + id, token: "key" }));
const noop = () => {};

test("A game starting during the final Steam read prevents the batch write", async () => {
  let reads = 0, writes = 0, confirmations = 0;
  globalThis.SteamClient = { Apps: {
    RegisterForAppDetails(id, cb) {
      reads++;
      cb({ strLaunchOptions: writes ? "original" : "managed" });
    },
    SetAppLaunchOptions() { writes++; },
  }};
  const result = await disableBatch(items, async () => ({ launch: "original" }),
    async () => { confirmations++; return true; }, () => reads >= 2, noop);
  assert.equal(writes, 0);
  assert.equal(confirmations, 0);
  assert.equal(result.done, 0);
  assert.match(result.failures[0], /Jeu lancé/);
});

test("Batch skips conflicts and restores empty and complex Steam lines independently", async () => {
  const values = new Map(items.map((item) => [Number(item.id), "managed"]));
  const shortcut = 'env X=1 %command% "long title"';
  const confirmed = [];
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb(id === 47 ? null : { strLaunchOptions: values.get(id), strShortcutLaunchOptions: values.get(id) });
      },
      SetAppLaunchOptions(id, line) {
        assert.equal(id, 45);
        values.set(id, line);
      },
      SetShortcutLaunchOptions(id, line) {
        assert.equal(id, 3885287337);
        values.set(id, line);
      },
    },
  };
  const result = await disableBatch(
    items,
    async (id, line, token) => {
      assert.equal(token, "key");
      assert.equal(line, "managed");
      return id === "46" ? { error: "Conflit" } : { launch: id === "45" ? "" : shortcut };
    },
    async (id, line) => {
      confirmed.push([id, line]);
      return true;
    },
    () => false,
    noop
  );
  assert.equal(result.done, 2);
  assert.deepEqual(confirmed, [
    ["45", ""],
    ["3885287337", shortcut],
  ]);
  assert.equal(result.failures.length, 2);
  assert.equal(values.get(46), "managed");
});

test("Concurrent Steam edits, failed writes and game starts cannot produce false successes", async () => {
  let calls = 0,
    writes = 0,
    approvals = 0;
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb({ strLaunchOptions: ++calls === 2 ? "manual" : "managed" });
      },
      SetAppLaunchOptions() {
        writes++;
      },
    },
  };
  const result = await disableBatch(
    items,
    async () => ({ launch: "original" }),
    async () => {
      approvals++;
      return true;
    },
    () => writes > 0,
    noop
  );
  assert.equal(writes, 1);
  assert.equal(result.done, 0);
  assert.equal(approvals, 0);
  assert.equal(result.failures.length, 3);
});
