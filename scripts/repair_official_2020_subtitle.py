"""Fit the previously generated Russian subtitle into the source's opaque pixels.
Offline, exact prior package only. The original Flash is never executed.
Reuse the unoccluded glyph crop; do not generate or replace the main logo.
"""
import argparse
import copy
import io
import json
from pathlib import Path
import official_2020_header as H
import localized_official_images as L
from compose_official_image_bundles import write_verified

BASE_SHA = 'e098a8e63a736e1dd2a6a0c935208ba815b9ef2c746b4c969f31502dae1af35b'
RECT = (374, 229, 541, 255)
GLYPH_CROP = (879, 523, 1284, 584)
VERSIONS = {'Pillow': '12.3.0', 'numpy': '2.3.5', 'OpenCV': '4.13.0'}


def repair(original, previous, generated):
    import cv2
    import numpy as np
    from PIL import Image, __version__ as pillow
    if {'Pillow': pillow, 'numpy': np.__version__, 'OpenCV': cv2.__version__} != VERSIONS:
        raise ValueError('Renderer version differs from reviewed reconstruction')
    def decode(raw):
        with Image.open(io.BytesIO(raw)) as im:
            return np.array(im.convert('RGBA'))
    o, prior = decode(original), decode(previous)
    if o.shape != (300, 900, 4) or prior.shape != o.shape or not np.array_equal(o[:,:,3], prior[:,:,3]):
        raise ValueError('Prior header dimensions or alpha differ')
    x0, y0, x1, y1 = RECT
    r, a = o[y0:y1,x0:x1,:3].copy(), o[y0:y1,x0:x1,3].copy()
    lo, hi = r.min(2).astype(np.int16), r.max(2).astype(np.int16)
    mask = ((lo>36) & (hi-lo<60) & (a>80)).astype(np.uint8)
    mask[14:,:] = 0
    mask = cv2.dilate(mask, np.ones((3,3), np.uint8), iterations=1)
    clean = cv2.inpaint(r, mask, 2, cv2.INPAINT_TELEA)
    clean[mask==0] = r[mask==0]
    with Image.open(io.BytesIO(generated)) as im:
        g = np.array(im.convert('RGBA').crop(GLYPH_CROP))
    mi, ma = g[:,:,:3].min(2).astype(float), g[:,:,:3].max(2).astype(float)
    glyph = np.clip((mi-30)/215,0,1)*((ma-mi)<65)
    glyph = Image.fromarray(np.uint8(np.rint(glyph*255)))
    bbox = glyph.getbbox()
    if bbox != (18,7,384,61):
        raise ValueError('Prior glyph crop differs from the reviewed lettering')
    glyph = glyph.crop(bbox).resize((119,14), Image.Resampling.LANCZOS)
    canvas = np.zeros_like(a, dtype=np.float32)
    canvas[:14,14:133] = np.asarray(glyph).astype(np.float32)/255
    if not np.all(a[canvas>0]==255):
        raise ValueError('New lettering would extend outside source opaque pixels')
    core = r[(lo>180)&(hi-lo<45)&(a>160)]
    if not len(core):
        raise ValueError('Original subtitle palette absent')
    color = np.median(core,axis=0)
    out = prior.copy()
    out[y0:y1,x0:x1,:3] = np.uint8(np.clip(np.rint(clean*(1-canvas[:,:,None])+color*canvas[:,:,None]),0,255))
    protected = np.ones((300,900),bool)
    protected[y0:y1,x0:x1] = False
    if not np.array_equal(prior[protected],out[protected]) or not np.array_equal(out[:,:,3],o[:,:,3]):
        raise ValueError('Unrelated pixels or original alpha changed')
    buf = io.BytesIO()
    Image.fromarray(out).save(buf,format='PNG')
    return buf.getvalue(), {'priorProtectedPixels':int(protected.sum()), 'priorOutsideChangedPixels':0,
        'priorChangedPixels':int(np.any(out!=prior,axis=2).sum()), 'newGlyphOpaquePixels':int((canvas>0).sum()),
        'restoredSourceTextMaskPixels':int(mask.sum()), 'glyphBounds':[388,229,507,243], 'palette':color.astype(int).tolist()}


def prepare(path):
    path = Path(path)
    if L.sha(path.read_bytes()) != BASE_SHA:
        raise ValueError('Prior header ZIP differs from pinned input')
    base = H.load_bundle(path)
    manifest = copy.deepcopy(base['manifest'])
    row = manifest['header']
    files = base['files']
    original, previous, generated = row['original'], row['localized'], row['generation']['image']
    data, proof = repair(files[original['file']], files[previous['file']], files[generated['file']])
    loc = dict(previous,file='localized/native-subtitle.png',sha256=L.sha(data),bytes=len(data))
    gen = dict(loc,file='generated/native-subtitle.png')
    recipe = L.json_bytes({'version':1,'method':L.NATIVE_METHOD,'originalSha256':original['sha256'],
        'localizedSha256':loc['sha256'],'rectangles':row['allowedTextRectangles'],'translations':row['translations'],
        'renderer':{'tool':'repair_official_2020_subtitle.py','version':1,'dependencies':VERSIONS,
            'priorBundleSha256':BASE_SHA,'priorLocalizedSha256':previous['sha256'],
            'priorGeneratedSha256':generated['sha256'],'priorGlyphCrop':list(GLYPH_CROP),
            'changedRectangle':list(RECT),'newGlyphBounds':proof['glyphBounds'],'alpha':'original-all-pixels'}})
    prompt = {'file':'prompts/native-subtitle.json','sha256':L.sha(recipe),'bytes':len(recipe)}
    row['localized'] = loc
    row['generation'] = {'method':L.NATIVE_METHOD,'image':gen,'prompt':prompt,'promptStatus':'native-recipe'}
    source = manifest['sourceHeaderBundle']['file']
    result = {source:files[source],original['file']:files[original['file']],loc['file']:data,gen['file']:data,
        prompt['file']:recipe,'manifest.json':L.json_bytes(manifest)}
    check = L._checked_pixels(L.decode_rgba(files[original['file']],original),L.decode_rgba(data,loc),900,300,H.TEXT_RECTANGLES,row['generation'])
    return result, {**proof,**check,'localizedSha256':loc['sha256'],'localizedBytes':loc['bytes'],
        'baseSha256':BASE_SHA,'sourceBundleSha256':manifest['sourceHeaderBundle']['sha256'],'dependencies':VERSIONS}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    a = p.parse_args()
    files, proof = prepare(a.base)
    digest = write_verified(files,a.output)
    checked = H.load_bundle(a.output)
    if any(proof[k]!=v for k,v in checked['pixelCheck'].items()):
        raise ValueError('Independent header validator differs')
    print(json.dumps({**proof,'outputSha256':digest,'outputBytes':a.output.stat().st_size},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
