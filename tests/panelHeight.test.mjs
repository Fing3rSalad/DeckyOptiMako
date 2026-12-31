import test from "node:test";
import assert from "node:assert/strict";
import { observePanelHeight } from "../src/panelHeight.ts";

function fixture() {
  const observed = new Set();
  const values = new Map();
  const style = { display: "flex", flexDirection: "column", paddingBottom: "8px" };
  let resize;
  const view = {
    getComputedStyle: (node) => node === viewport ? style : node.style,
    ResizeObserver: class {
      constructor(callback) { resize = callback; }
      observe(node) { observed.add(node); }
      disconnect() { observed.clear(); }
    },
  };
  const viewport = {
    clientHeight: 500, clientTop: 2, scrollTop: 0,
    get offsetHeight() { return this.clientHeight + 4; },
    getBoundingClientRect() { return { top: 10, height: this.offsetHeight / 2 }; },
  };
  const title = { height: 48 };
  const panel = {
    ownerDocument: { defaultView: view },
    parentElement: { parentElement: viewport, previousElementSibling: title, style: {} },
    style: {
      getPropertyValue: key => values.get(key),
      setProperty: (key, value) => values.set(key, value),
      removeProperty: key => values.delete(key),
    },
    getBoundingClientRect() {
      return { top: 10 + (2 + title.height + 16 - viewport.scrollTop) / 2 };
    },
  };
  const cleanup = observePanelHeight(panel, viewport);
  return { viewport, title, observed, resize, cleanup, style, wrapper: panel.parentElement.style,
    height: () => values.get("--optimako-panel-height") };
}

test("Theme spacing and fractional pixels do not create an outer scroll range", () => {
  const { wrapper, resize, height, cleanup } = fixture();
  Object.assign(wrapper, { paddingBottom: "8px", marginBottom: "4.5px", borderBottomWidth: "1px" });
  resize();
  assert.equal(height(), "414px");
  cleanup();
});

test("Settings viewport height follows viewport and title size independently of scrolling and zoom", () => {
  const { viewport, title, observed, resize, cleanup, height } = fixture();
  assert.deepEqual(observed, new Set([viewport, title]));
  assert.equal(height(), "428px");
  viewport.scrollTop = 90;
  resize();
  assert.equal(height(), "428px");
  viewport.clientHeight = 600;
  title.height = 72;
  resize();
  assert.equal(height(), "504px");
  cleanup();
  assert.equal(observed.size, 0);
  assert.equal(height(), undefined);
});

test("Hidden panels retain their scrollport height and resize when shown", () => {
  const { viewport, style, resize, cleanup, height } = fixture();
  viewport.clientHeight = 0;
  resize();
  assert.equal(height(), "428px");
  viewport.clientHeight = 520;
  resize();
  assert.equal(height(), "448px");
  style.display = "block";
  resize();
  assert.equal(height(), "448px");
  cleanup();
});
