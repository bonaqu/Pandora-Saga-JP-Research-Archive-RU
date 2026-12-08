"""Reconstruct nine original gold title strips at native size, offline.
New deterministic editorial reconstruction, not recovery of the lost ImageGen sheet.
No font or artwork embedded. All other source pixels and records are retained.
"""
import argparse, copy, io, json
from pathlib import Path
import localized_official_images as L
from compose_official_image_bundles import write_verified
from repair_official_section_typography import referenced
BASE_SHA='65a58e7b6366d916949790eb268c15bcef4e581bcf5a4058c11700d3fe9054b3'
ROWS_SHA='568c0e0058905fd4e399dfc3619705f3589aad141e82989d00d1663e4df9897b'
OUTPUT_MAP_SHA='6ad945a72495323cb5646f92ff7f3953f8ce97ad6ff9d244deb5206db2848219'
OUTPUT_ZIP_SHA='33726d2a2149073bb9209ab88b9f327f6d011653a212e892245f410ce132a2a6'
FONT_SHA='079777b5ab23650c1c018cb2924e63d58c846787d91a387c4cc1127c93a6c240'
VERSIONS={'Pillow':'12.3.0','numpy':'2.3.5','OpenCV':'4.13.0','FreeType':'2.14.3'}
IDS=tuple('effect-'+s+'-title' for s in ('butterfly','dark','fire','horn','ice','light','poison','rainbow','thunder'))
RECT=[2,0,280,21]
S=12

def selected(images):
    rows=sorted((r for r in images if r['id'] in IDS),key=lambda r:r['id'])
    if tuple(r['id'] for r in rows)!=IDS or L.sha(L.json_bytes(rows))!=ROWS_SHA:
        raise ValueError('Original reviewed title inventory differs')
    return rows

def validate_environment(font_path):
    if L.sha(Path(font_path).read_bytes())!=FONT_SHA:raise ValueError('Font differs from pinned environment')
    import cv2, numpy as np, PIL
    from PIL import features
    versions={'Pillow':PIL.__version__,'numpy':np.__version__,'OpenCV':cv2.__version__,'FreeType':features.version_module('freetype2')}
    if versions!=VERSIONS:
        raise ValueError('Renderer or font differs from pinned environment')

def render(raw,text,font):
    import cv2, numpy as np
    from PIL import Image, ImageDraw
    with Image.open(io.BytesIO(raw)) as im:
        original=np.array(im.convert('RGBA'))
    if original.shape!=(21,613,4):raise ValueError('Unexpected original gold title dimensions')
    x0,y0,x1,y1=RECT; w,h=x1-x0,y1-y0
    background=np.median(original[:,x1:,:3],axis=(0,1))
    if np.max(background)>3:raise ValueError('Unexpected gold title background')
    sample=original[y0:y1,x0:x1,:3].astype(float)
    core=sample[(sample[:,:,0]>=230)&(sample[:,:,1]>100)&(sample[:,:,2]<50)]
    if len(core)<30:raise ValueError('Original gold palette not present')
    gold=np.percentile(core,80,axis=0)
    # Tapered Cyrillic glyphs, spacing, directional bevel, source-sampled gold.
    f=font; bbox=f.getbbox(text); advances=[f.getlength(c) for c in text]; tracking=.40*S
    mask=Image.new('L',(round(sum(advances)+tracking*(len(text)-1)+4*S),bbox[3]-bbox[1]+4*S))
    draw=ImageDraw.Draw(mask); x=2*S
    for c,advance in zip(text,advances):
        draw.text((round(x),2*S-bbox[1]),c,font=f,fill=255); x+=advance+tracking
    mask=mask.crop(mask.getbbox()); nh=round(17.2*S)
    nw=min((w-5)*S,round(mask.width*nh/mask.height*1.12)); mask=mask.resize((nw,nh),Image.Resampling.LANCZOS)
    layer=Image.new('L',(w*S,h*S)); layer.paste(mask,(S,S))
    alpha=np.asarray(layer).astype(np.float32)/255; smooth=cv2.GaussianBlur(alpha,(0,0),.32*S)
    v=round(.36*S); u=round(.30*S)
    edge=(np.roll(smooth,-v,0)-np.roll(smooth,v,0))*.48+(np.roll(smooth,-u,1)-np.roll(smooth,u,1))*.34
    yy,xx=np.indices(alpha.shape)
    irregular=.07*np.sin((xx/S+2*yy/S)*.29)+.04*np.sin(xx/S*1.71+yy/S*1.13)
    level=np.clip(.88+edge*1.55+irregular-.05*yy/(h*S),0,1)
    amber=np.array([137,79,0]); color=amber+(gold-amber)*level[:,:,None]
    highlight=np.clip((edge-.035)*2.1,0,.26)*alpha
    color=color*(1-highlight[:,:,None])+np.array([255,236,108])*highlight[:,:,None]
    glow=cv2.GaussianBlur(alpha,(0,0),.38*S)*.34
    raster=background[None,None,:]*(1-glow[:,:,None])+np.array([120,65,0])*glow[:,:,None]
    raster=raster*(1-alpha[:,:,None])+color*alpha[:,:,None]
    region=Image.fromarray(np.uint8(np.clip(np.rint(raster),0,255))).resize((w,h),Image.Resampling.LANCZOS)
    result=original.copy(); result[y0:y1,x0:x1,:3]=np.asarray(region)
    buf=io.BytesIO(); Image.fromarray(result).save(buf,format='PNG'); return buf.getvalue()

def prepare(base,font_path):
    from PIL import ImageFont
    validate_environment(font_path); selected(base['images'])
    manifest=copy.deepcopy(base['manifest']); files=dict(base['files']); font=ImageFont.truetype(str(font_path),24*S)
    unchanged=[r for r in base['images'] if r['id'] not in IDS]
    protected=set(referenced(unchanged))|set(referenced(base['advertising'])); output={}
    for row in manifest['images']:
        ident=row['id']
        if ident not in IDS:continue
        if row['allowedTextRectangles']!=[RECT] or len(row['translations'])!=1:raise ValueError('Unexpected reviewed gold text regions')
        original=row['original']; raw=files[original['file']]
        if L.sha(raw)!=original['sha256']:raise ValueError('Source title digest mismatch')
        data=render(raw,row['translations'][0]['ru'],font)
        loc=dict(row['localized'],file='localized/native-gold-'+ident+'.png',bytes=len(data),sha256=L.sha(data)); gen=dict(loc,file='generated/native-gold-'+ident+'.png')
        recipe=L.json_bytes({'version':1,'method':L.NATIVE_METHOD,'originalSha256':original['sha256'],'localizedSha256':loc['sha256'],'rectangles':row['allowedTextRectangles'],'translations':row['translations'],'renderer':{'tool':'repair_official_gold_typography.py','version':1,'fontSha256':FONT_SHA,'dependencies':VERSIONS}})
        prompt={'file':'prompts/native-gold-'+ident+'.json','bytes':len(recipe),'sha256':L.sha(recipe)}
        for spec,raw in ((loc,data),(gen,data),(prompt,recipe)):
            if spec['file'] in files and files[spec['file']]!=raw:raise ValueError('Gold resource collision')
            files[spec['file']]=raw
        row['localized']=loc; row['generation']={'method':L.NATIVE_METHOD,'image':gen,'prompt':prompt,'promptStatus':'native-recipe'};output[ident]=loc['sha256']
    if len(output)!=9 or L.sha(L.json_bytes(output))!=OUTPUT_MAP_SHA:raise ValueError('Gold PNG map differs from reviewed reconstruction')
    if [r for r in manifest['images'] if r['id'] not in IDS]!=unchanged or manifest['advertising']!=base['advertising']:raise ValueError('Unrelated manifest records changed')
    want=set(referenced(manifest))
    if any(n not in want or files[n]!=base['files'][n] for n in protected):raise ValueError('Unrelated image resources changed')
    final={n:files[n] for n in want}; final['manifest.json']=L.json_bytes(manifest)
    checks=L.validate_manifest(manifest,final)
    if len(checks)!=117:raise ValueError('Unexpected final image inventory')
    return final,{'version':1,'status':'new-native-reconstruction-not-published','baseSha256':BASE_SHA,'originalLostGold9Recovered':False,'images':len(checks),'newGoldImages':len(output),'unchangedImages':len(unchanged),'protectedFiles':len(protected),'protectedPixels':sum(checks[i]['outsidePixels'] for i in IDS),'outsideChangedPixels':sum(checks[i]['outsideChangedPixels'] for i in IDS),'outsideAlphaChangedPixels':sum(checks[i]['outsideAlphaChangedPixels'] for i in IDS),'pngMapSha256':L.sha(L.json_bytes(output)),'pngs':output,'pixelChecks':{i:checks[i] for i in IDS},'manifestSha256':L.sha(final['manifest.json']),'members':len(final),'fontSha256':FONT_SHA,'versions':VERSIONS}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','font','output'):p.add_argument(name,type=Path)
    a=p.parse_args()
    if L.sha(a.base.read_bytes())!=BASE_SHA:raise ValueError('Input checkpoint digest differs')
    base=L.load_image_bundle(a.base); final,report=prepare(base,a.font)
    report.update(outputSha256=write_verified(final,a.output,OUTPUT_ZIP_SHA),outputBytes=a.output.stat().st_size)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
