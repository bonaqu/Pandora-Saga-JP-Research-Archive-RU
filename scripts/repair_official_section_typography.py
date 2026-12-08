"""Rebuild reviewed native section lettering from the private original image bundle.

Only forty pinned records are replaced. No source artwork or fonts are embedded.
Run offline with the recorded renderer versions and the matching font.
"""
import argparse
import copy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from localized_official_images import (NATIVE_METHOD, create_image_bundle,
                                      json_bytes, load_image_bundle, sha)

BUTTONS = ('bar-news', 'bar-event', 'bar-update', 'bar-screenshot')
BUTTON_RECT = [422, 10, 471, 24]
FONT_SHA = 'e83493c945848ecd4a9ad0f6d19164541a0d3e23a9c952304a00a46e00272ac5'
VERSIONS = {'Pillow': '12.3.0', 'numpy': '2.3.5', 'OpenCV': '4.13.0', 'FreeType': '2.14.3'}
S = 8
INPUT_SHA = 'edb93cf54056d6a1ce7ae7cae633d0b08a8fad5139cec62b4b9232aa89ef1212'
OUTPUT_SHA = '3475c058a654334327651e4eae44078b537309418c1bf62fa5689a3116514eff'


def selected(images):
    rows = sorted((i for i in images if i['id'].startswith('section-') or i['id'] in BUTTONS),
                  key=lambda i: i['id'])
    if len(rows) != 40 or len({i['id'] for i in rows}) != 40 or not set(BUTTONS) <= {i['id'] for i in rows}:
        raise ValueError('Unexpected forty-image inventory')
    if sha(json_bytes(rows)) != INPUT_SHA:
        raise ValueError('Reviewed typography input records differ')
    return rows


def render(rows, files, font_path):
    import cv2
    import numpy as np
    import PIL
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, features
    actual = {'Pillow': PIL.__version__, 'numpy': np.__version__, 'OpenCV': cv2.__version__,
              'FreeType': features.version_module('freetype2')}
    if actual != VERSIONS or sha(Path(font_path).read_bytes()) != FONT_SHA:
        raise ValueError('Renderer or font differs from the reviewed environment')
    font = ImageFont.truetype(str(font_path), 18*S)
    by_id = {i['id']: i for i in rows}
    def load(ident, field='original'):
        with Image.open(io.BytesIO(files[by_id[ident][field]['file']])) as im:
            return np.array(im.convert('RGB'))
    def template(src, left, right, donor):
        width = right-left
        u = (np.arange(width)+.5)/width
        tone = src[:,left-5:left].mean(1)[:,None,:]*(1-u[None,:,None])+src[:,right:right+5].mean(1)[:,None,:]*u[None,:,None]
        tex = src[:,donor:donor+width].astype(float)
        out = src.copy().astype(float)
        out[:,left:right] = np.clip(tone+tex-cv2.GaussianBlur(tex,(0,0),sigmaX=7,sigmaY=.1),0,255)
        return np.rint(out).astype(np.uint8)
    blank = template(load('section-gamedata05'),14,96,184)
    red = template(load('section-error'),13,116,200)
    def glyphs(text, width, height, spacing):
        widths = [font.getlength(c) for c in text]
        bb = font.getbbox(text)
        im = Image.new('L',(max(1,int(sum(widths)+spacing*S*(len(text)-1)+4*S)),max(1,bb[3]-bb[1]+4*S)))
        d = ImageDraw.Draw(im); x=2*S
        for c,v in zip(text,widths):
            d.text((round(x),2*S-bb[1]),c,font=font,fill=255); x+=v+spacing*S
        im=im.crop(im.getbbox()); nh=height*S; nw=min(width*S,round(im.width*nh/im.height))
        return im.resize((nw,nh),Image.Resampling.LANCZOS)
    def composite(region, layers):
        h,w=region.shape[:2]; out=region.astype(float)
        for layer,opacity,col in layers:
            a=np.array(layer.resize((w,h),Image.Resampling.LANCZOS)).astype(float)/255*opacity
            out=out*(1-a[:,:,None])+np.array(col)[None,None,:]*a[:,:,None]
        return np.rint(out).astype(np.uint8)
    x0,y0,x1,y1=BUTTON_RECT; w=x1-x0; h=y1-y0
    source=load(BUTTONS[0])
    if any(not np.array_equal(load(i)[:,405:],source[:,405:]) for i in BUTTONS):
        raise ValueError('Original red buttons differ')
    xs=(np.arange(w)+.5)/w; ys=(np.arange(h)+.5)/h
    left=source[y0:y1,x0-4:x0].mean(1); right=source[y0:y1,x1:x1+4].mean(1)
    rowtone=left[:,None,:]*(1-xs[None,:,None])+right[:,None,:]*xs[None,:,None]
    def deviation(row):
        return row[x0:x1].astype(float)-(row[x0-4:x0].mean(0)[None,:]*(1-xs[:,None])+row[x1:x1+4].mean(0)[None,:]*xs[:,None])
    a=deviation(source[9]); b=deviation(source[24])
    patch=np.clip(rowtone+a[None,:,:]*(1-ys[:,None,None])+b[None,:,:]*ys[:,None,None],0,255)
    f=np.ones((h,w)); f[[0,-1],:]=.25; f[:,[0,-1]]=.4
    clean=np.rint(source[y0:y1,x0:x1]*(1-f[:,:,None])+patch*f[:,:,None]).astype(np.uint8)
    layer=Image.new('L',(w*S,h*S)); g=glyphs('Ещё',w-10,9,3.0)
    layer.paste(g,((w*S-g.width)//2,(h*S-g.height)//2-2))
    shadow=Image.new('L',layer.size); shadow.paste(layer,(0,round(.8*S))); shadow=shadow.filter(ImageFilter.GaussianBlur(.35*S))
    button=composite(clean,[(shadow,.65,(22,0,0)),(layer,1,(246,242,242))])
    outputs={}
    for i in rows:
        ident=i['id']; orig=load(ident)
        if ident in BUTTONS:
            src=load(ident,'localized'); x0,y0,x1,y1=BUTTON_RECT
            src[y0:y1,x0:x1]=button
        else:
            src=orig.copy(); bg=red if ident=='section-error' else blank
            x0,y0,x1,y1=i['allowedTextRectangles'][0]; h=y1-y0; w=x1-x0
            a=np.ones((h,w),float); a[:,0]=a[:,-1]=.5; a[0,:]=a[-1,:]=.25; a=a[:,:,None]
            src[y0:y1,x0:x1]=np.rint(orig[y0:y1,x0:x1]*(1-a)+bg[y0:y1,x0:x1]*a).astype(np.uint8)
            layer=Image.new('L',(w*S,h*S)); g=glyphs(i['translations'][0]['ru'],w-7,16,1.6)
            layer.paste(g,(round(2.4*S),round((8-y0)*S)))
            rim=layer.filter(ImageFilter.MaxFilter(2*round(1.45*S)+1))
            shadow=Image.new('L',layer.size); shadow.paste(rim,(round(1.0*S),round(1.35*S))); shadow=shadow.filter(ImageFilter.GaussianBlur(.65*S))
            src[y0:y1,x0:x1]=composite(src[y0:y1,x0:x1],[(shadow,.85,(8,6,12)),(rim,1,(22,18,24)),(layer,1,(250,248,247))])
        buf=io.BytesIO(); Image.fromarray(src).save(buf,format='PNG'); outputs[ident]=buf.getvalue()
    if sha(json_bytes({k:sha(v) for k,v in outputs.items()})) != OUTPUT_SHA:
        raise ValueError('Rendered PNGs differ from the visually reviewed set')
    return outputs


def referenced(value):
    if isinstance(value,dict):
        if 'file' in value and 'sha256' in value:
            yield value['file']
        for v in value.values(): yield from referenced(v)
    elif isinstance(value,list):
        for v in value: yield from referenced(v)


def repair_bundle(base_path, font, output):
    base=load_image_bundle(base_path)
    rows=selected(base['images']); outputs=render(rows,base['files'],font)
    manifest=copy.deepcopy(base['manifest']); files=dict(base['files'])
    unchanged=[i for i in base['images'] if i['id'] not in outputs]
    protected=set(referenced(unchanged))|set(referenced(base['advertising']))
    for i in manifest['images']:
        ident=i['id']
        if ident not in outputs: continue
        data=outputs[ident]
        loc=dict(i['localized'],file='localized/native-style-'+ident+'.png',bytes=len(data),sha256=sha(data))
        gen=dict(loc,file='generated/native-style-'+ident+'.png')
        if ident in BUTTONS:
            i['allowedTextRectangles'].append(BUTTON_RECT[:])
            i['translations'].append({'source':'more','sourceLanguage':'en','ru':'Ещё','rectangle':1})
        recipe=json_bytes({'version':1,'method':NATIVE_METHOD,'originalSha256':i['original']['sha256'],
            'localizedSha256':loc['sha256'],'rectangles':i['allowedTextRectangles'],'translations':i['translations'],
            'renderer':{'tool':'repair_official_section_typography.py','version':1,'fontSha256':FONT_SHA,'dependencies':VERSIONS}})
        prompt={'file':'prompts/native-style-'+ident+'.json','bytes':len(recipe),'sha256':sha(recipe)}
        i['localized']=loc; i['generation']={'method':NATIVE_METHOD,'image':gen,'prompt':prompt,'promptStatus':'native-recipe'}
        for spec,raw in ((loc,data),(gen,data),(prompt,recipe)):
            if spec['file'] in files and files[spec['file']]!=raw:
                raise ValueError('Resource name collision: '+spec['file'])
            files[spec['file']]=raw
    keep=set(referenced(manifest))
    if any(name not in keep or files[name]!=base['files'][name] for name in protected):
        raise ValueError('Unrelated image resource changed')
    with TemporaryDirectory(prefix='section-style-') as td:
        paths={}
        for name in sorted(keep):
            path=Path(td)/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(files[name]); paths[name]=path
        result=create_image_bundle(manifest,paths,output)
    checks=[result['pixelChecks'][ident] for ident in outputs]
    return {'version':1,'status':'native-style-repairs-verified-not-published','inputSha256':base['sha256'],
        'outputSha256':result['sha256'],'images':len(result['images']),'replacedImages':len(outputs),
        'unchangedImages':len(unchanged),'protectedFiles':len(protected),'protectedPixels':sum(x['outsidePixels'] for x in checks),
        'outsideChangedPixels':sum(x['outsideChangedPixels'] for x in checks),'outputBytes':Path(output).stat().st_size}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path); p.add_argument('font',type=Path); p.add_argument('output',type=Path)
    a=p.parse_args(); print(json.dumps(repair_bundle(a.base,a.font,a.output),ensure_ascii=False,indent=2))

if __name__=='__main__': main()
