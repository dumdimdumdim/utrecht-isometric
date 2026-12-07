// IDX1 round trip: decodeIdx1 must give back the plain stride-9 buffer (positions, triangle order and colours exact,
// normals within 1e-4). Needs an encoded file: set IDX1_TEST_DIR to a folder with terrain.bin in IDX1 and the
// plain one next to it under IDX1_TEST_PLAIN_DIR. Skipped when not set.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { decodeIdx1 } from '../src/loader.js';

const idxDir = process.env.IDX1_TEST_DIR, plainDir = process.env.IDX1_TEST_PLAIN_DIR;
test('IDX1 decodes back to the plain layout', { skip: !idxDir || !plainDir }, () => {
  for (const name of ['green.bin']) {
    const enc = fs.readFileSync(path.join(idxDir, name));
    const buf = enc.buffer.slice(enc.byteOffset, enc.byteOffset + enc.byteLength);
    const got = decodeIdx1(buf);
    const raw = fs.readFileSync(path.join(plainDir, name));
    const want = new Float32Array(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength));
    assert.equal(got.length, want.length);
    for (let i = 0; i < want.length; i++) {
      const j = i % 9;
      if (j >= 3 && j < 6) assert.ok(Math.abs(got[i] - want[i]) < 1e-4, `normal ${i}`);
      else assert.equal(got[i], want[i], `value ${i}`);
    }
  }
});
