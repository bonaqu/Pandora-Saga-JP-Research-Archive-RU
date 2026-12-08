"""Bind the reviewed native header lettering to the exact original render.
Offline only. Reuses the pinned prior download/menu RGB and the new logo trial;
restores EVERY original alpha value. Does not execute Flash or include artwork.
"""
import argparse
import copy
import io
from pathlib import Path
from zipfile import ZipFile
from PIL import Image, __version__ as PILLOW_VERSION
import localized_official_headers as H
import localized_official_images as L
from compose_official_image_bundles import write_verified

BASE_SHA='a8ba20649b5478b5cbd8b9ad2bfa07d9807221c43886c6b43eee1ee6992ce458'
TRIAL_SHA='b5f5c20eb02e5eb69e9c95c3dfd85b52ad9ca53aa3291d0841a17a532c656f4b'
SPRITE_SHA='ee5e19fe094265c7586f681720f4bd30523f1b8beddbca19571d45022b0fe161'
SCRIPT_SHA='4e71efa5e554f7cf0063cf4281ce12ca7f5f2d5bb1277c879fb4e38447ba25af'
TRIAL_PINS={'2010':'838e6808d0540dbbfdfcfd675c5ad2efba9c08f6aadaaa44133c32de35220085',
            '2013':'23975ff037b46f5a5803ba66f5c57838557bee1b4e00875a755e1b4890de2cde'}


def restore_original_alpha(original, previous, trial, width, height, logo_rectangle):
    """The logo is the only RGB region allowed to differ from the prior review."""
    L._rectangles([logo_rectangle],width,height)
    if any(len(x)!=width*height*4 for x in (original,previous,trial)):
        raise ValueError('Header RGBA buffer size mismatch')
    x0,y0,x1,y1=logo_rectangle
    for y in range(height):
        start,end=y*width*4,(y+1)*width*4
        intervals=[(start,end)] if not y0<=y<y1 else [(start,start+4*x0),(start+4*x1,end)]
        if any(previous[a:b]!=trial[a:b] for a,b in intervals):
            raise ValueError('Trial changed a non-logo region')
    if any(trial[i]!=original[i] for y in range(y0,y1) for i in range(4*(y*width+x0)+3,4*(y*width+x1),4)):
        raise ValueError('Trial changed original logo alpha')
    out=bytearray(trial)
    out[3::4]=original[3::4]
    return bytes(out),sum(a!=b for a,b in zip(trial[3::4],original[3::4]))


def prepare(base_path,trial_path):
    if PILLOW_VERSION!='12.3.0':raise ValueError('Pillow version differs from reviewed output')
    if L.sha(base_path.read_bytes())!=BASE_SHA or L.sha(trial_path.read_bytes())!=TRIAL_SHA:
        raise ValueError('Input checkpoint differs from reviewed SHA-256')
    base=H.load_localized_headers(base_path)
    manifest=copy.deepcopy(base['manifest']);files={manifest['sourceHeaderBundle']['file']:base['files'][manifest['sourceHeaderBundle']['file']]}
    reports={}
    with ZipFile(trial_path) as z:
        if z.testzip() is not None:raise ValueError('Trial ZIP CRC failed')
        if (L.sha(z.read('gold-work/swf-assets/2013-2.png'))!=SPRITE_SHA
                or L.sha(z.read('gold-work/header_logo_trial.py'))!=SCRIPT_SHA):
            raise ValueError('Trial renderer or bitmap differs')
        for row in manifest['headers']:
            v=row['variant'];original=row['original'];prev=row['localized'];rect=row['allowedTextRectangles'][1]
            source=base['files'][original['file']];previous=base['files'][prev['file']]
            trial=z.read('gold-work/header-'+v+'-trial.png')
            if L.sha(trial)!=TRIAL_PINS[v]:raise ValueError('Trial header differs from reviewed hash')
            spec=dict(prev,bytes=len(trial),sha256=L.sha(trial))
            size=(original['width'],original['height']);before=L.decode_rgba(source,original)
            pixels,restored=restore_original_alpha(before,L.decode_rgba(previous,prev),L.decode_rgba(trial,spec),*size,rect)
            result=io.BytesIO();Image.frombytes('RGBA',size,pixels).save(result,format='PNG');data=result.getvalue()
            loc=dict(prev,file='localized/native-header-'+v+'.png',bytes=len(data),sha256=L.sha(data));gen=dict(loc,file='generated/native-header-'+v+'.png')
            recipe=L.json_bytes({'version':1,'method':L.NATIVE_METHOD,'originalSha256':original['sha256'],'localizedSha256':loc['sha256'],
                'rectangles':row['allowedTextRectangles'],'translations':row['translations'],
                'renderer':{'tool':'finalize_official_header_typography.py','version':1,'pillow':PILLOW_VERSION,'priorBundleSha256':BASE_SHA,
                    'previousLocalizedSha256':prev['sha256'],'trialCheckpointSha256':TRIAL_SHA,'trialSha256':TRIAL_PINS[v],
                    'sourceSpriteSha256':SPRITE_SHA,'trialRendererSha256':SCRIPT_SHA,'alpha':'original-all-pixels','priorMenuAndDownloadRgbRetained':True}})
            prompt={'file':'prompts/native-header-'+v+'.json','bytes':len(recipe),'sha256':L.sha(recipe)}
            row['localized']=loc;row['generation']={'method':L.NATIVE_METHOD,'image':gen,'prompt':prompt,'promptStatus':'native-recipe'}
            for k,raw in ((original,source),(loc,data),(gen,data),(prompt,recipe)):files[k['file']]=raw
            checks=L._checked_pixels(before,pixels,*size,row['allowedTextRectangles'],row['generation'])
            reports[v]={**checks,'restoredAlphaPixels':restored,'allAlphaMatchesOriginal':True,'localizedSha256':loc['sha256'],'localizedBytes':loc['bytes']}
    if set(reports)!=set(TRIAL_PINS):raise ValueError('Missing reviewed header variant')
    files['manifest.json']=L.json_bytes(manifest)
    return files,reports


def main():
    import json
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('base','trial','output'):p.add_argument(key,type=Path)
    a=p.parse_args();files,reports=prepare(a.base,a.trial)
    digest=write_verified(files,a.output);bundle=H.load_localized_headers(a.output)
    if any(bundle['pixelChecks'][v][k]!=reports[v][k] for v in reports for k in bundle['pixelChecks'][v]):
        raise ValueError('Independent header validator differs')
    print(json.dumps({'status':'validated-private-header-bundle-not-published','outputSha256':digest,
        'outputBytes':a.output.stat().st_size,'baseSha256':BASE_SHA,'trialSha256':TRIAL_SHA,
        'variants':reports,'sourceHeaderBundleSha256':bundle['sourceHeaderBundleSha256']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
