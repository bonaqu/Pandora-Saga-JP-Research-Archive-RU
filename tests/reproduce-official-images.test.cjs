'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {compositeReviewedPixels, placeGeneratedPixels} = require('../scripts/reproduce_official_image_edits.cjs');

const solid = (width, height, rgba) => Buffer.from(Array.from({length: width * height}, () => rgba).flat());
const pixel = (bytes, width, x, y) => [...bytes.subarray((y * width + x) * 4, (y * width + x + 1) * 4)];

test('a generated lettering crop occupies only its exact native text rectangle', () => {
  const original = solid(6, 4, [11, 22, 33, 127]), patch = solid(2, 2, [80, 90, 100, 255]);
  original.set([41, 52, 63, 0], 0);
  const before = Buffer.from(original), target = [2, 1, 4, 3];
  const placed = placeGeneratedPixels(original, patch, 6, 4, target);
  const {pixels} = compositeReviewedPixels(original, placed, 6, 4, [target]);
  for (let y = 0; y < 4; y++) for (let x = 0; x < 6; x++) {
    assert.deepEqual(pixel(pixels, 6, x, y), x >= 2 && x < 4 && y >= 1 && y < 3 ?
      [80, 90, 100, 127] : pixel(original, 6, x, y));
  }
  assert.deepEqual(original, before);
  for (const bad of [null, [], [2, 1, 7, 3], [2, 1, 4, 5], [2, 1, 2, 3], [true, 1, 4, 3], [-1, 1, 1, 3]]) {
    assert.throws(() => placeGeneratedPixels(original, patch, 6, 4, bad), /target rectangle/);
  }
  assert.throws(() => placeGeneratedPixels(original, patch.subarray(4), 6, 4, target), /buffer size/);
});

test('feathering stays inside the approved rectangle and retains every original alpha byte', () => {
  const width = 9, height = 9;
  const original = solid(width, height, [0, 10, 20, 127]);
  original.set([41, 52, 63, 0], 0); // Invisible original RGB must remain exact too.
  const generated = solid(width, height, [100, 110, 120, 0]);
  const originalCopy = Buffer.from(original), generatedCopy = Buffer.from(generated);
  const {pixels, editedPixels} = compositeReviewedPixels(original, generated, width, height, [[1, 1, 8, 8]], 3);
  assert.equal(editedPixels, 49);
  assert.deepEqual(pixel(pixels, width, 1, 1), [25, 35, 45, 127]);
  assert.deepEqual(pixel(pixels, width, 2, 2), [50, 60, 70, 127]);
  assert.deepEqual(pixel(pixels, width, 3, 3), [75, 85, 95, 127]);
  assert.deepEqual(pixel(pixels, width, 4, 4), [100, 110, 120, 127]);
  assert.deepEqual(pixel(pixels, width, 7, 7), [25, 35, 45, 127]);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const offset = (y * width + x) * 4;
    assert.equal(pixels[offset + 3], original[offset + 3]);
    if (x === 0 || y === 0 || x === 8 || y === 8) {
      assert.deepEqual(pixel(pixels, width, x, y), pixel(original, width, x, y));
    }
  }
  assert.deepEqual(original, originalCopy);
  assert.deepEqual(generated, generatedCopy);
});

test('omitted and zero feather preserve the original exact-copy behavior', () => {
  const original = solid(4, 3, [20, 40, 60, 33]);
  const generated = solid(4, 3, [80, 90, 100, 255]);
  const args = [original, generated, 4, 3, [[1, 1, 3, 2]]];
  const before = compositeReviewedPixels(...args);
  const zero = compositeReviewedPixels(...args, 0);
  assert.deepEqual(before, zero);
  assert.equal(zero.editedPixels, 2);
  assert.deepEqual(pixel(zero.pixels, 4, 1, 1), [80, 90, 100, 33]);
  assert.deepEqual(pixel(zero.pixels, 4, 0, 1), [20, 40, 60, 33]);
});

test('RGB halves round upward and all supported feather widths use the original alpha', () => {
  const original = solid(3, 3, [5, 10, 200, 21]);
  const generated = solid(3, 3, [6, 11, 199, 222]);
  const rounded = compositeReviewedPixels(original, generated, 3, 3, [[1, 1, 2, 2]], 1);
  assert.deepEqual(pixel(rounded.pixels, 3, 1, 1), [6, 11, 200, 21]);
  const start = solid(3, 3, [0, 0, 0, 21]), end = solid(3, 3, [100, 100, 100, 222]);
  for (const [feather, expected] of [[0, 100], [1, 50], [2, 33], [3, 25], [4, 20]]) {
    const result = compositeReviewedPixels(start, end, 3, 3, [[1, 1, 2, 2]], feather);
    assert.deepEqual(pixel(result.pixels, 3, 1, 1), [expected, expected, expected, 21]);
  }
});

test('overlapping rectangles use the last approved rectangle and count the union once', () => {
  const original = solid(9, 9, [0, 0, 0, 127]), generated = solid(9, 9, [100, 100, 100, 255]);
  const large = [1, 1, 8, 8], small = [4, 4, 8, 8];
  const laterSmall = compositeReviewedPixels(original, generated, 9, 9, [large, small], 3);
  const laterLarge = compositeReviewedPixels(original, generated, 9, 9, [small, large], 3);
  assert.equal(laterSmall.editedPixels, 49);
  assert.equal(laterLarge.editedPixels, 49);
  assert.deepEqual(pixel(laterSmall.pixels, 9, 4, 4), [25, 25, 25, 127]);
  assert.deepEqual(pixel(laterLarge.pixels, 9, 4, 4), [100, 100, 100, 127]);
});

test('invalid feather recipes are rejected before composition', () => {
  const bytes = solid(3, 3, [0, 0, 0, 255]);
  for (const value of [null, true, false, -1, 5, 1.5, '3', [], {}, NaN, Infinity]) {
    assert.throws(() => compositeReviewedPixels(bytes, bytes, 3, 3, [[1, 1, 2, 2]], value), /edge feather/);
  }
});

test('explicit RGBA mode replaces glyph alpha only inside the reviewed text mask', () => {
  const original = solid(4, 3, [11, 22, 33, 0]);
  const generated = solid(4, 3, [44, 55, 66, 201]);
  const before = Buffer.from(original), replacement = Buffer.from(generated);
  const {pixels, editedPixels} = compositeReviewedPixels(original, generated, 4, 3, [[1, 1, 3, 2]], 0, 'rgba');
  assert.equal(editedPixels, 2);
  assert.deepEqual(pixel(pixels, 4, 1, 1), [44, 55, 66, 201]);
  assert.deepEqual(pixel(pixels, 4, 2, 1), [44, 55, 66, 201]);
  for (let y = 0; y < 3; y++) for (let x = 0; x < 4; x++) {
    if (y !== 1 || x < 1 || x >= 3) assert.deepEqual(pixel(pixels, 4, x, y), [11, 22, 33, 0]);
  }
  assert.deepEqual(original, before); assert.deepEqual(generated, replacement);
  const legacy = compositeReviewedPixels(original, generated, 4, 3, [[1, 1, 3, 2]], 0);
  assert.deepEqual(pixel(legacy.pixels, 4, 1, 1), [44, 55, 66, 0], 'the default still retains original alpha');
});

test('RGBA copy cannot request feathering or an unknown channel mode', () => {
  const bytes = solid(3, 3, [10, 20, 30, 255]);
  for (const feather of [1, 2, 3, 4]) {
    assert.throws(() => compositeReviewedPixels(bytes, bytes, 3, 3, [[1, 1, 2, 2]], feather, 'rgba'), /RGBA.*feather/);
  }
  for (const mode of [null, true, false, 'RGBA', 'rgb-alpha', '', [], {}]) {
    assert.throws(() => compositeReviewedPixels(bytes, bytes, 3, 3, [[1, 1, 2, 2]], 0, mode), /channel mode/);
  }
});
