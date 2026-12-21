import test from "node:test";
import assert from "node:assert/strict";
import { steamTitle } from "../src/steamTitle.ts";

test("Steam supplies a title independently of installation and profile data", () => {
  globalThis.appStore = {
    GetAppOverviewByAppID(id) {
      return id === 123 ? { display_name: "  Game™ 2  " } : undefined;
    },
  };
  assert.equal(steamTitle("123"), "Game™ 2");
  assert.equal(steamTitle("456"), undefined);
  delete globalThis.appStore;
});

test("An unavailable Steam store leaves the existing name fallback intact", () => {
  assert.equal(steamTitle("123"), undefined);
  globalThis.appStore = { GetAppOverviewByAppID() { throw new Error("offline"); } };
  assert.equal(steamTitle("123"), undefined);
  delete globalThis.appStore;
});
