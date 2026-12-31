import test from "node:test";
import assert from "node:assert/strict";
import { rememberMenuScroll } from "../src/menuScroll.ts";

test("A dropdown restores its list offset only after Steam returns focus", () => {
  const origin = {};
  const doc = { activeElement: origin };
  const list = { ownerDocument: doc, scrollTop: 342.5, contains: item => item === origin };
  const restore = rememberMenuScroll(list);
  doc.activeElement = null;
  list.scrollTop = 0;
  assert.equal(restore(), false);
  assert.equal(list.scrollTop, 0);
  doc.activeElement = origin;
  assert.equal(restore(), true);
  assert.equal(list.scrollTop, 342.5);
});

test("Moving to another setting discards the old offset without scrolling", () => {
  const doc = { activeElement: null };
  const list = { ownerDocument: doc, scrollTop: 400, contains: item => item != null };
  assert.equal(rememberMenuScroll(list), undefined);
  doc.activeElement = {};
  const restore = rememberMenuScroll(list);
  doc.activeElement = {};
  list.scrollTop = 80;
  assert.equal(restore(), true);
  assert.equal(list.scrollTop, 80);
});
