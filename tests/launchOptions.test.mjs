import test from "node:test";
import assert from "node:assert/strict";
import { cleanExternalLaunch, recoverExternalLaunch, finishProfile, readLaunchOptions, writeLaunchOptions } from "../src/launchOptions.ts";

test("Steam and shortcut options are kept separate, even with synchronous callbacks", async () => {
  let closed = 0;
  const calls = [];
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb({ strLaunchOptions: "--launcher-skip", strShortcutLaunchOptions: 'env X=1 %command% "a b"' });
        return {
          unregister() {
            closed++;
          },
        };
      },
      SetAppLaunchOptions(id, line) {
        calls.push(["steam", id, line]);
      },
      SetShortcutLaunchOptions(id, line) {
        calls.push(["shortcut", id, line]);
      },
    },
  };
  for (const id of [292030, 3999999999]) {
    const line = await readLaunchOptions(id);
    assert.ok(writeLaunchOptions(id, line));
  }
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(closed, 2);
  assert.deepEqual(calls, [
    ["steam", 292030, "--launcher-skip"],
    ["shortcut", 3999999999, 'env X=1 %command% "a b"'],
  ]);
});

test("A game starting before the Steam write leaves a shortcut pending", async () => {
  const calls = [];
  let running = false;
  globalThis.SteamClient = { Apps: {
    RegisterForAppDetails(id, cb) {
      running = true;
      cb({ strShortcutLaunchOptions: "before" });
    },
    SetShortcutLaunchOptions() { calls.push("write"); },
  }};
  const result = await finishProfile("3885287337", "before", "after",
    async () => { calls.push("confirm"); return true; },
    async () => { calls.push("refresh"); return {}; }, () => running);
  assert.match(result.problem, /Jeu lancé/);
  assert.deepEqual(calls, []);
});

test("An unavailable Steam callback cannot clear a launch line", async () => {
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb(null);
      },
    },
  };
  assert.equal(await readLaunchOptions(42), null);
  assert.equal(writeLaunchOptions(42, ""), false);
});

test("An incomplete Steam response cannot masquerade as an empty launch line", async () => {
  for (const details of [{}, { strLaunchOptions: 42 }, { strLaunchOptions: null }]) {
    globalThis.SteamClient = {
      Apps: {
        RegisterForAppDetails(id, cb) {
          cb(details);
        },
      },
    };
    assert.equal(await readLaunchOptions(42), null);
  }
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb({ strLaunchOptions: "" });
      },
    },
  };
  assert.equal(await readLaunchOptions(42), "");
});

test("A late Steam response cannot overwrite a timeout result", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let callback,
    closed = 0;
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        callback = cb;
        return {
          unregister() {
            closed++;
            throw new Error("Steam closed");
          },
        };
      },
    },
  };
  const result = readLaunchOptions(42);
  t.mock.timers.tick(3001);
  assert.equal(await result, null);
  callback({ strLaunchOptions: "late" });
  t.mock.timers.tick(1);
  assert.equal(closed, 1);
});

test("A diagnostic failure cannot prevent or repeat a confirmed Steam write", async () => {
  let line = "old";
  const calls = [];
  globalThis.SteamClient = { Apps: {
    RegisterForAppDetails(id, cb) { cb({ strLaunchOptions: line }); },
    SetAppLaunchOptions(id, value) { calls.push("write"); line = value; },
  } };
  const result = await finishProfile("45", "old", "new", async () => {
    calls.push("confirm"); return true;
  }, async () => { calls.push("refresh"); throw Error("offline"); });
  assert.deepEqual(calls, ["write","confirm","refresh"]);
  assert.match(result.problem, /options Steam confirmées/);
  const lost = await finishProfile("45", "new", "new", async () => { throw Error("offline"); }, async () => ({}));
  assert.equal(lost.saved.unconfirmed, true);
  assert.match(lost.problem, /Confirmation Steam interrompue/);
});

test("External cleanup rechecks Steam, rolls back a refusal and respects concurrent edits", async () => {
  let line = "managed";
  const writes = [];
  globalThis.SteamClient = {
    Apps: {
      RegisterForAppDetails(id, cb) {
        cb({ strLaunchOptions: line });
      },
      SetAppLaunchOptions(id, value) {
        writes.push(value);
        line = value;
      },
    },
  };
  const clean = (commit) => cleanExternalLaunch("45", "managed", "", "op", async (_, __, step) => {
    if (step === "commit") return { error: await commit() };
    if (step === "resolve") return { phase: "cancelled", current: "managed", launch: "" };
    return {};
  }, () => false);
  assert.match(await clean(async () => "stale"), /stale/);
  assert.deepEqual(writes, ["", "managed"]);
  assert.match(
    await clean(async () => {
      line = "user edit";
      return "busy";
    }),
    /Modification manuelle/
  );
  assert.equal(line, "user edit");
  assert.ok(
    await clean(async () => {
      throw new Error("must not commit");
    })
  );
  assert.deepEqual(writes, ["", "managed", ""]);
  line = "";
  assert.match(await clean(async () => { throw Error("must not commit"); }), /annulé/);
  assert.equal(line, "");
});

test("A partial restore reports the backup after a lost reply and leaves Steam untouched", async () => {
  let writes = 0;
  globalThis.SteamClient = { Apps: {
    RegisterForAppDetails(id, cb) { cb({ strLaunchOptions: "" }); },
    SetAppLaunchOptions() { writes++; },
  } };
  const detail = "external-backups/45-test/files/OptiScaler.ini";
  const message = await recoverExternalLaunch("45", "op", async () => ({ phase: "conflict", detail }), () => false);
  assert.ok(message.includes(detail));
  assert.equal(writes, 0);
});

test("A dropped cleanup request restores Steam, a lost success reply leaves it cleaned", async () => {
  for (const phase of ["cancelled", "done", "conflict", "offline"]) {
    let line = "external", ack = false;
    globalThis.SteamClient = { Apps: {
      RegisterForAppDetails(id, cb) { cb({ strLaunchOptions: line }); },
      SetAppLaunchOptions(id, value) { line = value; },
    } };
    const request = async (id, operation, step) => {
      if (step === "commit" || phase === "offline") throw Error("offline");
      if (step === "ack") ack = true;
      return { phase, current: "external", launch: "" };
    };
    const msg = await cleanExternalLaunch("45", "external", "", "op", request, () => false);
    assert.equal(line, phase === "cancelled" ? "external" : "");
    assert.equal(ack, phase !== "offline");
    assert.equal(!msg, phase === "done");
    if (phase === "offline") {
      await recoverExternalLaunch("45", "op", async () => ({phase:"cancelled",current:"external",launch:""}), () => false);
      assert.equal(line, "external");
    }
  }
});
