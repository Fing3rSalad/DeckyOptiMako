import test from "node:test";
import assert from "node:assert/strict";
import { cleanExternalLaunch, readLaunchOptions, writeLaunchOptions } from "../src/launchOptions.ts";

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
  const clean = (commit) => cleanExternalLaunch("45", "managed", "", commit);
  assert.equal(await clean(async () => "stale"), "stale");
  assert.deepEqual(writes, ["", "managed"]);
  assert.equal(
    await clean(async () => {
      line = "user edit";
      return "busy";
    }),
    "busy"
  );
  assert.equal(line, "user edit");
  assert.ok(
    await clean(async () => {
      throw new Error("must not commit");
    })
  );
  assert.deepEqual(writes, ["", "managed", ""]);
});
