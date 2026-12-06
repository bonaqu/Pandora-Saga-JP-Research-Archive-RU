"""Offline asset decode audit for an existing private review ZIP.

Read only; no extraction, network, browser or Pages input. Optional dependencies:
Pillow and fontTools[woff]. Counts are decode checks, not visual fidelity.
"""
import argparse
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from bs4 import BeautifulSoup
from assemble_wayback import file_hash, member, MAX_RECORD, MAX_TOTAL
from build_private_review import ASSET, SCOPE, sha, visual_refs
from import_common import css_refs, raster_data_uri
from static_official_header import validate_derived_asset

IMAGE_TYPES={'.jpg':'JPEG','.png':'PNG','.gif':'GIF','.webp':'WEBP','.ico':'ICO'}
MAX_PIXELS=100_000_000
MAX_FRAMES=1000

def decode_image(raw,suffix):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!=IMAGE_TYPES[suffix]:raise ValueError('Unexpected image format')
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:
        width,height=im.size
        sizes=sorted(im.ico.sizes()) if suffix=='.ico' else []
        frames=len(sizes) if sizes else getattr(im,'n_frames',1)
        if not 1<=frames<=MAX_FRAMES:raise ValueError('Image frame limit')
        pixels=0
        for i in range(frames):
            if sizes:
                frame=im.ico.getimage(sizes[i])
                try:
                    pixels+=frame.width*frame.height
                    if pixels>MAX_PIXELS:raise ValueError('Decoded pixel limit')
                    frame.load()
                finally:frame.close()
            else:
                im.seek(i);pixels+=im.width*im.height
                if pixels>MAX_PIXELS:raise ValueError('Decoded pixel limit')
                im.load()
        return {'format':im.format,'width':width,'height':height,'framesOrIconSizes':frames}

def decode_font(raw,suffix):
    from fontTools.ttLib import TTFont
    sig={'.woff':b'wOFF','.woff2':b'wOF2'}[suffix]
    if len(raw)<48 or raw[:4]!=sig or int.from_bytes(raw[8:12],'big')!=len(raw) or not 1<=int.from_bytes(raw[16:20],'big')<=MAX_RECORD:
        raise ValueError('Invalid or oversized WOFF header')
    with TTFont(io.BytesIO(raw),lazy=False) as font:
        if font.flavor!=suffix[1:]:raise ValueError('Unexpected WOFF flavor')
        font.ensureDecompiled()
        glyphs=len(font.getGlyphOrder())
        if glyphs<1:raise ValueError('Font has no glyphs')
        return {'format':font.flavor,'glyphs':glyphs,'tables':len(font.keys())}

def decode_inline_rasters(data,is_css=False):
    """Decode original raster data URIs without treating them as new captures."""
    if is_css:texts=[data.decode('utf-8')]
    else:
        doc=BeautifulSoup(data,'html.parser')
        texts=[t.get('style') or '' for t in doc.find_all(style=True)]
        texts.extend(t.get_text() for t in doc.find_all('style'))
    rows=[]
    for text in texts:
        for ref in css_refs(text):
            if not ref.lower().startswith('data:'):continue
            image=raster_data_uri(ref)
            if image is None:raise ValueError('Unsafe inline raster reference')
            fmt,raw=image
            rows.append({'sha256':sha(raw),'bytes':len(raw),**decode_image(raw,'.jpg' if fmt=='jpeg' else '.'+fmt)})
    return rows

def audit(assembly,review):
    counts=Counter();assets=[];total=0;inline=[];derived=[];derived_total=0
    with ZipFile(assembly) as src,ZipFile(review) as z:
        infos=z.infolist();names={i.filename for i in infos}
        if len(infos)!=len(names) or sum(i.file_size for i in infos)>MAX_TOTAL+MAX_RECORD:raise ValueError('Unsafe review inventory')
        report=json.loads(member(z,'review-manifest.json',MAX_RECORD))
        if report['status']!='private-review-only' or report['assemblySha256']!=file_hash(assembly):raise ValueError('Review belongs to another assembly')
        expected={'OPEN-PRIVATE-REVIEW.html','review-manifest.json'}
        for row in report['pages']:
            path=row['path']
            if not re.fullmatch(r'raw_import/[a-zA-Z0-9._-]+/clean/pages/[0-9a-f]{24}\.html',path) or path in expected:raise ValueError('Invalid review page inventory')
            data=member(z,path,MAX_RECORD)
            if sha(data)!=row['outputSha256']:raise ValueError('Review HTML hash mismatch')
            inline.extend({'path':path,**r} for r in decode_inline_rasters(data))
            expected.add(path)
        source_pages=set()
        for n in sorted(src.namelist()):
            if not SCOPE.fullmatch(n):continue
            prefix=n.rsplit('/',1)[0]+'/clean/'
            cm=json.loads(member(src,prefix+'clean-manifest.json',MAX_RECORD))
            for row in cm['files']:
                if row['path'].startswith('pages/'):
                    path=prefix+row['path']
                    if path in source_pages:raise ValueError('Duplicate source page')
                    source_pages.add(path)
            rows=[r for r in cm['files'] if r['path'].startswith('assets/')]
            for row in rows:
                if not ASSET.fullmatch(row['path']) or row['path']=='assets/missing.svg':raise ValueError('Unexpected clean asset')
                path=prefix+row['path'];data=member(z,path,MAX_RECORD)
                if path in expected or sha(data)!=row['sha256'] or data!=member(src,path,MAX_RECORD):raise ValueError('Asset changed or duplicated in review')
                expected.add(path);total+=len(data)
                suffix=Path(path).suffix.lower();entry={'path':path,'sha256':sha(data),'bytes':len(data)}
                if suffix in IMAGE_TYPES:
                    entry.update(decode_image(data,suffix));counts['images']+=1
                    if entry['width']==entry['height']==1:counts['onePixelImages']+=1
                elif suffix in ('.woff','.woff2'):
                    entry.update(decode_font(data,suffix));counts['fonts']+=1
                elif suffix=='.css':
                    refs,stats=visual_refs(data,path,True)
                    if any(r not in names for r in refs):raise ValueError('Missing CSS asset target')
                    inline.extend({'path':path,**r} for r in decode_inline_rasters(data,True))
                    entry.update(cssReferences=len(refs),emptyCssReferences=stats['emptyCssReferences']);counts['css']+=1
                else:raise ValueError('Unsupported review asset format')
                assets.append(entry)
            path=prefix+'assets/missing.svg'
            if path in expected or member(z,path,MAX_RECORD)!=member(src,path,MAX_RECORD):raise ValueError('Placeholder changed')
            expected.add(path);counts['placeholderFiles']+=1
        if source_pages!={row['path'] for row in report['pages']}:raise ValueError('Source and review page inventories differ')
        for row in report.get('derivedAssets',[]):
            path=row.get('path','');data=member(z,path,MAX_RECORD)
            if path in expected or path in src.namelist():raise ValueError('Derived asset collides with original inventory')
            validate_derived_asset(row,data)
            entry={**row,**decode_image(data,'.png')};derived.append(entry)
            expected.add(path);derived_total+=len(data)
        if names!=expected:raise ValueError('Unexpected review ZIP entries')
        if total+derived_total>MAX_TOTAL:raise ValueError('Asset byte limit')
    import PIL,fontTools
    result={'version':1,'status':'offline-asset-decode-only','assemblySha256':file_hash(assembly),'reviewSha256':file_hash(review),'pillow':PIL.__version__,'fontTools':fontTools.__version__,'pages':len(report['pages']),'assets':len(assets),'images':counts['images'],'onePixelImages':counts['onePixelImages'],'fonts':counts['fonts'],'css':counts['css'],'placeholderFiles':counts['placeholderFiles'],'inlineRasterReferences':len(inline),'inlineRasterImages':len({r['sha256'] for r in inline}),'inlineRasters':inline,'bytesChecked':total,'files':assets}
    if 'derivedAssets' in report:result.update(derivedAssets=len(derived),derivedImages=len(derived),derivedBytesChecked=derived_total,derivedFiles=derived)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('assembly','review','output'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();result=audit(a.assembly,a.review)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='files'},ensure_ascii=False))
if __name__=='__main__':main()
