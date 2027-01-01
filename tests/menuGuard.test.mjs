import test from "node:test";
import assert from "node:assert/strict";
import { menuGuard } from "../src/menuGuard.ts";

test("Selecting a shader suppresses repeat activation only on the returning dropdown", () => {
  let time = 0;
  const preset = menuGuard(() => time);
  const aa = menuGuard(() => time);
  let saves = 0;
  const save = () => saves++;
  assert.equal(preset.beforeOpen(save), true);
  preset.selected();
  assert.equal(preset.beforeOpen(save), false);
  time = 200;
  assert.equal(preset.beforeOpen(save), false);
  assert.equal(saves, 1);
  assert.equal(aa.beforeOpen(save), true);
  time = 350;
  assert.equal(preset.beforeOpen(save), true);
  assert.equal(saves, 3);
});
