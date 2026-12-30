import test from "node:test";
import assert from "node:assert/strict";
import { releaseText } from "../src/releaseNotes.ts";

test("Release notes keep English text and simplify GitHub formatting", () => {
  assert.equal(releaseText("## What's new\r\n- **HDR** for `Game`\n* [Guide](https://example.org)"),
    "What's new\n• HDR for Game\n• Guide");
  assert.equal(releaseText(""), "");
  assert.equal(releaseText("<b>plain text</b>"), "<b>plain text</b>");
});
