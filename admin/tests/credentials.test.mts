import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { test } from "node:test";

import { hashPassword, passwordMatches } from "../src/lib/passwords.ts";
import { isActive, STALE_MS } from "../src/lib/sessions.ts";
import { accountsFromCsv, credentialsFromEnv, parseDotenv, shc1Encrypt } from "../src/lib/shc1.ts";

/** Opens a credentials file as server/app/core/credentials_file.py does, written independently of shc1Encrypt. */
function open(file: Uint8Array, key: Uint8Array): Record<string, string> {
  const [magic, nonce, tag, body] = [file.subarray(0, 4), file.subarray(4, 20), file.subarray(20, 52), file.subarray(52)];
  const expected = createHmac("sha256", key).update(magic).update(nonce).update(body).digest();
  assert.deepEqual(Buffer.from(tag), expected, "the file was changed or the key is wrong");
  const plain = body.map((byte, i) => {
    const counter = Buffer.alloc(8);
    counter.writeBigUInt64BE(BigInt(Math.floor(i / 32)));
    return byte ^ createHmac("sha256", key).update(nonce).update(counter).digest()[i % 32];
  });
  return JSON.parse(Buffer.from(plain).toString("utf8"));
}
const KEY = new Uint8Array(32).fill(7);

test("a password matches only itself, with a fresh salt each time", () => {
  const a = hashPassword("synthetic-password");
  const b = hashPassword("synthetic-password");
  assert.notEqual(a.salt, b.salt);
  assert.ok(passwordMatches("synthetic-password", a.salt, a.hash));
  assert.ok(!passwordMatches("synthetic-passwore", a.salt, a.hash));
  assert.ok(!passwordMatches("synthetic-password", a.salt, ""));
});

test("a credentials file opens with its key and hides its contents", async () => {
  const values = { PORTAL_USER: "someone", NOTE: "اردو " + "x".repeat(100) };
  const file = await shc1Encrypt(values, KEY);
  assert.deepEqual(open(file, KEY), values);
  assert.ok(!Buffer.from(file).includes("someone"));
});

test("a changed credentials file or a wrong key is refused", async () => {
  const file = await shc1Encrypt({ A: "1" }, KEY);
  const changed = file.with(file.length - 1, file[file.length - 1] ^ 1);
  assert.throws(() => open(changed, KEY));
  assert.throws(() => open(file, new Uint8Array(32).fill(8)));
  await assert.rejects(shc1Encrypt({ A: "1" }, new Uint8Array(16)), /32 bytes/);
});

test(".env lines are read with comments, quotes and export", () => {
  assert.deepEqual(parseDotenv("# note\nA=1 # why\nexport B='x # y'\nC=\"a\\nb\"\nD=p=q\nbad\n"), { A: "1", B: "x # y", C: "a\nb", D: "p=q" });
});

test("per-machine and empty settings are never packed", () => {
  const { values, skipped } = credentialsFromEnv({ DATABASE_URL: "x", A: "1", EMPTY: "" });
  assert.deepEqual(values, { A: "1" });
  assert.deepEqual(skipped, ["DATABASE_URL"]);
});

test("accounts.csv passwords are hashed, and bad rows are refused with their line", async () => {
  const made = await accountsFromCsv('email,name,password\nA@x.org,"Ali, A","pass,word1"\n');
  assert.equal(made["a@x.org"].name, "Ali, A");
  assert.ok(passwordMatches("pass,word1", made["a@x.org"].salt, made["a@x.org"].hash));
  await assert.rejects(accountsFromCsv("email,name,password\na@x.org,A,short\n"), /line 2/);
  await assert.rejects(accountsFromCsv("email,name,password\na@x.org,A,long-enough\na@x.org,B,long-enough\n"), /twice/);
});

test("a session is active only while it keeps checking in", () => {
  const now = Date.parse("2027-01-01T12:00:00Z");
  const at = (msAgo: number) => new Date(now - msAgo).toISOString();
  assert.ok(isActive(at(0), null, now));
  assert.ok(!isActive(at(STALE_MS), null, now));
  assert.ok(!isActive(at(0), at(0), now));
  assert.ok(!isActive(null, null, now));
});
