'use strict';
// Reproduce reviewed text-only edits from an unpacked, verified private image bundle.
// Usage: node scripts/reproduce_official_image_edits.cjs BUNDLE_DIR OUTPUT_DIR PYTHON
// Pillow is used solely to decode the original image to RGBA. Sharp copies the
// generated RGB within approved text rectangles; optional inward feathering
// blends only those RGB values. Explicit RGBA mode also copies generated alpha
// inside those rectangles, with no feathering. Outside RGBA stays exact.
// An optional native target rectangle fits a generated crop into one exact text
// mask; absent that field, all existing full-image recipes remain unchanged.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {isDeepStrictEqual} = require('node:util');
const NATIVE_METHOD = 'native-raster-text-replacement-and-pixel-preservation';

const sha = data => createHash('sha256').update(data).digest('hex');
const integer = (n, low, high) => Number.isInteger(n) && n >= low && n <= high;

function placeGeneratedPixels(original, patch, width, height, rectangle) {
  if (!Array.isArray(rectangle) || rectangle.length !== 4 ||
      !integer(rectangle[0], 0, width - 1) || !integer(rectangle[1], 0, height - 1) ||
      !integer(rectangle[2], rectangle[0] + 1, width) || !integer(rectangle[3], rectangle[1] + 1, height)) {
    throw Error('Invalid generated crop target rectangle');
  }
  const [left, top, right, bottom] = rectangle, rowBytes = (right - left) * 4;
  if (original.length !== width * height * 4 || patch.length !== rowBytes * (bottom - top)) {
    throw Error('Generated crop target buffer size mismatch');
  }
  const pixels = Buffer.from(original);
  for (let y = top; y < bottom; y++) {
    patch.copy(pixels, (y * width + left) * 4, (y - top) * rowBytes, (y - top + 1) * rowBytes);
  }
  return pixels;
}

// Buffers, native dimensions and half-open rectangles have already been checked
// by reproduce. At an overlap the last listed rectangle supplies the distance,
// matching the ordered reviewed recipe; a pixel is counted only once.
function compositeReviewedPixels(original, replacement, width, height, rectangles, edgeFeatherPixels = 0, copyChannels = 'rgb') {
  if (!integer(edgeFeatherPixels, 0, 4)) throw Error('Invalid pixel preservation edge feather');
  if (!['rgb', 'rgba'].includes(copyChannels)) throw Error('Invalid pixel preservation channel mode');
  if (copyChannels === 'rgba' && edgeFeatherPixels !== 0) throw Error('RGBA text-mask mode does not support edge feather');
  const pixels = Buffer.from(original);
  let editedPixels = 0;
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    let rectangle = null;
    for (const candidate of rectangles) {
      const [left, top, right, bottom] = candidate;
      if (x >= left && x < right && y >= top && y < bottom) rectangle = candidate;
    }
    if (rectangle) {
      const offset = (y * width + x) * 4;
      if (edgeFeatherPixels === 0) {
        replacement.copy(pixels, offset, offset, offset + (copyChannels === 'rgba' ? 4 : 3));
      } else {
        const [left, top, right, bottom] = rectangle;
        const distance = Math.min(x - left, y - top, right - 1 - x, bottom - 1 - y);
        const denominator = edgeFeatherPixels + 1;
        const numerator = Math.min(denominator, distance + 1);
        for (let channel = 0; channel < 3; channel++) {
          pixels[offset + channel] = Math.round((replacement[offset + channel] * numerator +
            original[offset + channel] * (denominator - numerator)) / denominator);
        }
      }
      editedPixels++;
    }
  }
  return {pixels, editedPixels};
}

async function reproduce(bundleDirectory, outputDirectory, python) {
  const sharp = require('sharp');
  const root = fs.realpathSync(bundleDirectory);
  const out = path.resolve(outputDirectory);
  if (out === root || out.startsWith(root + path.sep)) {
    throw Error('Output must be outside the retained input bundle');
  }
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'manifest.json'), 'utf8'));
  const headers = manifest.status === 'reviewed-official-header-localization';
  const items = headers && Array.isArray(manifest.headers) ? manifest.headers.map(item =>
    ({...item, id: 'header-' + item.variant})) : manifest.images;
  if (manifest.version !== 1 || (!headers && manifest.status !== 'reviewed-official-image-localization') ||
      !Array.isArray(items) || items.length > (headers ? 2 : 256)) {
    throw Error('Unsupported reviewed image manifest');
  }
  const source = descriptor => {
    const name = descriptor.file;
    if (typeof name !== 'string' || name.includes('\\') || path.isAbsolute(name) ||
        name.split('/').some(part => !part || part === '.' || part === '..')) {
      throw Error('Invalid retained input path');
    }
    const resolved = fs.realpathSync(path.join(root, name));
    if (!resolved.startsWith(root + path.sep)) throw Error('Input escapes bundle');
    const bytes = fs.readFileSync(resolved);
    if (bytes.length !== descriptor.bytes || sha(bytes) !== descriptor.sha256) {
      throw Error('Retained input hash mismatch: ' + name);
    }
    return resolved;
  };
  fs.mkdirSync(out, {recursive: true});
  const results = [];
  const identifiers = new Set();
  for (const item of items) {
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(item.id) || identifiers.has(item.id) ||
        item.kind !== (headers ? 'localized-header-image' : 'localized-image') || item.reviewed !== true) {
      throw Error('Invalid reviewed image identity');
    }
    identifiers.add(item.id);
    if (!headers && item.generation.method === NATIVE_METHOD) {
      const {width, height} = item.original, rectangles = item.allowedTextRectangles;
      if (!integer(width, 1, 4096) || !integer(height, 1, 4096) || item.localized.width !== width ||
          item.localized.height !== height || item.localized.format !== 'PNG' ||
          !Array.isArray(rectangles) || !rectangles.length || rectangles.some(r => !Array.isArray(r) || r.length !== 4 ||
            !integer(r[0], 0, width - 1) || !integer(r[1], 0, height - 1) ||
            !integer(r[2], r[0] + 1, width) || !integer(r[3], r[1] + 1, height))) throw Error('Invalid native raster geometry');
      if (item.generation.promptStatus !== 'native-recipe' || Object.hasOwn(item.generation, 'pixelPreservation')) throw Error('Invalid native raster provenance');
      const originalFile = source(item.original), localizedFile = source(item.localized);
      const preparedFile = source(item.generation.image), recipeFile = source(item.generation.prompt);
      const nativeRecipe = JSON.parse(fs.readFileSync(recipeFile, 'utf8'));
      if (nativeRecipe.version !== 1 || nativeRecipe.method !== NATIVE_METHOD ||
          nativeRecipe.originalSha256 !== item.original.sha256 || nativeRecipe.localizedSha256 !== item.localized.sha256 ||
          !isDeepStrictEqual(nativeRecipe.rectangles, rectangles) || !isDeepStrictEqual(nativeRecipe.translations, item.translations) ||
          !nativeRecipe.renderer || typeof nativeRecipe.renderer !== 'object' || Array.isArray(nativeRecipe.renderer) || !Object.keys(nativeRecipe.renderer).length) throw Error('Invalid bound native recipe');
      const png = fs.readFileSync(localizedFile);
      if (!png.equals(fs.readFileSync(preparedFile))) throw Error('Native prepared image differs from localized PNG');
      const decode = file => execFileSync(python, ['-c',
        'import sys; from PIL import Image; im=Image.open(sys.argv[1]); assert im.size==(int(sys.argv[2]),int(sys.argv[3])) and getattr(im,"n_frames",1)==1; sys.stdout.buffer.write(im.convert("RGBA").tobytes())',
        file, String(width), String(height)], {maxBuffer: 64 * 1024 * 1024});
      const original = decode(originalFile), replacement = decode(preparedFile);
      const {pixels, editedPixels} = compositeReviewedPixels(original, replacement, width, height, rectangles, 0, 'rgb');
      if (!pixels.equals(replacement) || original.equals(replacement) || editedPixels >= width * height) throw Error('Native raster edit violated protected pixels or alpha');
      const destination = path.join(out, item.id + '.png');
      if (fs.existsSync(destination) && !fs.readFileSync(destination).equals(png)) throw Error('Output already contains different bytes: ' + item.id);
      fs.writeFileSync(destination, png);
      results.push({id:item.id, sha256:sha(png), bytes:png.length, editedPixels, protectedPixels:width*height-editedPixels});
      continue;
    }
    const recipe = item.generation.pixelPreservation;
    const rgb = recipe?.copyChannels === 'rgb' && recipe?.alpha === 'original';
    const rgba = recipe?.copyChannels === 'rgba' && recipe?.alpha === 'generated-inside-text-mask';
    if (!recipe || recipe.tool !== 'sharp' || recipe.version !== sharp.versions.sharp ||
        recipe.resizeKernel !== 'lanczos3' || (!rgb && !rgba) || recipe.sourceDecoder !== 'pillow-rgba') {
      throw Error('Unsupported compositor or decoder version: ' + item.id);
    }
    const feather = Object.hasOwn(recipe, 'edgeFeatherPixels') ? recipe.edgeFeatherPixels : 0;
    if (!integer(feather, 0, 4)) throw Error('Invalid pixel preservation edge feather: ' + item.id);
    if (rgba && feather !== 0) throw Error('RGBA text-mask mode does not support edge feather: ' + item.id);
    const {width, height} = item.original;
    if (!integer(width, 1, 4096) || !integer(height, 1, 4096) ||
        item.localized.width !== width || item.localized.height !== height) {
      throw Error('Invalid native dimensions: ' + item.id);
    }
    const rectangles = item.allowedTextRectangles;
    if (!Array.isArray(rectangles) || !rectangles.length || rectangles.some(r =>
      !Array.isArray(r) || r.length !== 4 || !integer(r[0], 0, width - 1) ||
      !integer(r[1], 0, height - 1) || !integer(r[2], r[0] + 1, width) ||
      !integer(r[3], r[1] + 1, height))) throw Error('Invalid text rectangles');
    const originalFile = source(item.original);
    const generatedFile = source(item.generation.image);
    source(item.localized);
    const original = execFileSync(python, ['-c',
      'import sys; from PIL import Image; im=Image.open(sys.argv[1]); sys.stdout.buffer.write(im.convert("RGBA").tobytes())',
      originalFile], {maxBuffer: 64 * 1024 * 1024});
    if (original.length !== width * height * 4) throw Error('Original pixel dimensions differ');
    let replacement;
    if (recipe.textRegions) {
      if (recipe.crop !== null || Object.hasOwn(recipe, 'targetRectangle') ||
          !Array.isArray(recipe.textRegions) || recipe.textRegions.length !== rectangles.length ||
          JSON.stringify(recipe.textRegions.map(r => r.targetRectangle)) !== JSON.stringify(rectangles)) {
        throw Error('Generated text regions must match every reviewed native text rectangle');
      }
      replacement = Buffer.from(original);
      for (const region of recipe.textRegions) {
        const source = region.sourceRectangle, target = region.targetRectangle;
        if (!Array.isArray(source) || source.length !== 4 || source.some(n => !Number.isInteger(n)) ||
            source[0] < 0 || source[1] < 0 || source[2] <= source[0] || source[3] <= source[1]) {
          throw Error('Invalid generated source rectangle');
        }
        const {data: patch, info} = await sharp(generatedFile).extract({left: source[0], top: source[1],
          width: source[2] - source[0], height: source[3] - source[1]})
          .resize(target[2] - target[0], target[3] - target[1], {fit: 'fill', kernel: 'lanczos3'})
          .ensureAlpha().raw().toBuffer({resolveWithObject: true});
        if (info.channels !== 4) throw Error('Unexpected generated image channels');
        replacement = placeGeneratedPixels(replacement, patch, width, height, target);
      }
    } else {
    let edited = sharp(generatedFile);
    if (recipe.crop) {
      const [left, top, cropWidth, cropHeight] = recipe.crop;
      edited = edited.extract({left, top, width: cropWidth, height: cropHeight});
    }
    const target = recipe.targetRectangle;
    if (Object.hasOwn(recipe, 'targetRectangle') && (!Array.isArray(target) ||
        rectangles.length !== 1 || JSON.stringify(target) !== JSON.stringify(rectangles[0]))) {
      throw Error('Generated crop target must match the one reviewed text rectangle');
    }
    const targetWidth = target ? target[2] - target[0] : width;
    const targetHeight = target ? target[3] - target[1] : height;
    const {data: patch, info} = await edited.resize(targetWidth, targetHeight,
      {fit: 'fill', kernel: 'lanczos3'}).ensureAlpha().raw().toBuffer({resolveWithObject: true});
    if (info.channels !== 4) throw Error('Unexpected generated image channels');
    replacement = target ? placeGeneratedPixels(original, patch, width, height, target) : patch;
    }
    const {pixels, editedPixels} = compositeReviewedPixels(original, replacement,
      width, height, rectangles, feather, recipe.copyChannels);
    const png = await sharp(pixels, {raw: {width, height, channels: 4}})
      .png({compressionLevel: 9, palette: false}).toBuffer();
    if (sha(png) !== item.localized.sha256 || png.length !== item.localized.bytes) {
      throw Error('Reproduced PNG differs from the reviewed image: ' + item.id);
    }
    const destination = path.join(out, item.id + '.png');
    if (fs.existsSync(destination) && !fs.readFileSync(destination).equals(png)) {
      throw Error('Output already contains different bytes: ' + item.id);
    }
    fs.writeFileSync(destination, png);
    results.push({id: item.id, sha256: sha(png), bytes: png.length,
      editedPixels, protectedPixels: width * height - editedPixels});
  }
  return {version: 1, status: 'byte-identical-reviewed-text-edits',
    compositorSha256: sha(fs.readFileSync(__filename)), sharp: sharp.versions.sharp,
    manifestSha256: sha(fs.readFileSync(path.join(root, 'manifest.json'))), results};
}

if (require.main === module) {
  if (process.argv.length !== 5) {
    console.error('Usage: node reproduce_official_image_edits.cjs BUNDLE_DIR OUTPUT_DIR PYTHON');
    process.exitCode = 2;
  } else {
    reproduce(...process.argv.slice(2)).then(proof => {
      fs.writeFileSync(path.join(path.resolve(process.argv[3]), 'reproduction-proof.json'),
        JSON.stringify(proof, null, 2) + '\n');
      console.log(JSON.stringify({status: proof.status, images: proof.results.length,
        protectedPixels: proof.results.reduce((n, r) => n + r.protectedPixels, 0),
        compositorSha256: proof.compositorSha256}));
    }).catch(error => { console.error(error.message); process.exitCode = 1; });
  }
}

module.exports = {reproduce, compositeReviewedPixels, placeGeneratedPixels};
