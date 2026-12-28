import assert from "node:assert/strict";
import { test } from "node:test";
import { isCronRequest } from "../api/_lib/cronAuth.ts";

test("only the configured secret is accepted", () => {
  assert.equal(isCronRequest("Bearer s3cret", "s3cret"), true);
  assert.equal(isCronRequest("Bearer wrong!", "s3cret"), false);
  assert.equal(isCronRequest("Bearer s3cret-longer", "s3cret"), false);
  assert.equal(isCronRequest(undefined, "s3cret"), false);
});

test("nothing is accepted when no secret is configured", () => {
  assert.equal(isCronRequest("Bearer undefined", undefined), false);
  assert.equal(isCronRequest("Bearer ", ""), false);
});
