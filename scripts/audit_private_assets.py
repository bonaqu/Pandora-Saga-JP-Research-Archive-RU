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
from localized_official_headers import KIND as HEADER_KIND, load_localized_headers, validate_localized_header_asset
import official_2020_header as header_2020
import retained_official_styles as retained_styles
from localized_official_images import (LOCALIZED_KIND, ADVERTISING_KIND, CSS_KIND,
                                       validate_localized_derivative, validate_advertising_derivative,
                                       validate_css_derivative, load_image_bundle, prepare_image_derivatives,
                                       advertising_asset)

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

def audit(assembly,review,official_images=None,official_header_localization=None,official_header_2020=None,official_style_baseline=None):
    counts=Counter();assets=[];total=0;inline=[];derived=[];derived_total=0;originals={};derived_kinds=Counter()
    with ZipFile(assembly) as src,ZipFile(review) as z:
        infos=z.infolist();names={i.filename for i in infos}
        if len(infos)!=len(names) or sum(i.file_size for i in infos)>MAX_TOTAL+MAX_RECORD:raise ValueError('Unsafe review inventory')
        report=json.loads(member(z,'review-manifest.json',MAX_RECORD))
        if report['status']!='private-review-only' or report['assemblySha256']!=file_hash(assembly):raise ValueError('Review belongs to another assembly')
        localized_kinds={LOCALIZED_KIND,ADVERTISING_KIND,CSS_KIND}
        needs_image_bundle=any(row.get('kind') in localized_kinds or row.get('kind')==retained_styles.KIND and row.get('imageLocalizationBundleSha256') for row in report.get('derivedAssets',[]))
        if needs_image_bundle and not official_images:raise ValueError('Official image derivatives require their verified source bundle for audit')
        image_bundle=load_image_bundle(official_images) if official_images else None
        needs_header_bundle=any(row.get('kind')==HEADER_KIND and row.get('variant')!='2020' for row in report.get('derivedAssets',[]))
        if needs_header_bundle and not official_header_localization:
            raise ValueError('Localized headers require their verified source and lettering bundle for audit')
        localized_headers=load_localized_headers(official_header_localization) if official_header_localization else None
        needs_latest_header=any(row.get('kind')==HEADER_KIND and row.get('variant')=='2020' for row in report.get('derivedAssets',[]))
        if needs_latest_header and not official_header_2020:
            raise ValueError('2020 headers require their verified source and lettering bundle for audit')
        latest_header=header_2020.load_bundle(official_header_2020) if official_header_2020 else None
        image_plan=prepare_image_derivatives(src,image_bundle) if image_bundle else None
        needs_style_baseline=bool(report.get('retainedOfficialStyles') or
            any(row.get('retainedOfficialStyles') for row in report['pages']) or
            any(row.get('kind')==retained_styles.KIND for row in report.get('derivedAssets',[])))
        if needs_style_baseline and not official_style_baseline:
            raise ValueError('Retained template CSS requires its exact baseline assembly for audit')
        style_plan=retained_styles.prepare(src,official_style_baseline,image_plan)
        if style_plan:
            expected_styles={'baselineAssemblySha256':style_plan['baselineAssemblySha256'],
                'baselineVariant':style_plan['baselineVariant'],'pages':len(style_plan['pages']),
                'derivedCssAssets':len(style_plan['assets']),
                'localizedDependencyAssets':len({p for r in style_plan['pages'].values() for p in r['localizedAssetPaths']}),
                'sourceCapturesChanged':False,'htmlTextChanged':False}
            if report.get('retainedOfficialStyles')!=expected_styles:
                raise ValueError('Retained stylesheet aggregate provenance differs from its plan')
            if {r['path'] for r in report.get('derivedAssets',[]) if r.get('kind')==retained_styles.KIND}!=set(style_plan['assets']):
                raise ValueError('Retained stylesheet derivative inventory differs from its plan')
        expected={'OPEN-PRIVATE-REVIEW.html','review-manifest.json'}
        for row in report['pages']:
            path=row['path']
            if not re.fullmatch(r'raw_import/[a-zA-Z0-9._-]+/clean/pages/[0-9a-f]{24}\.html',path) or path in expected:raise ValueError('Invalid review page inventory')
            data=member(z,path,MAX_RECORD)
            if sha(data)!=row['outputSha256']:raise ValueError('Review HTML hash mismatch')
            refs,_=visual_refs(data,path)
            if any(ref not in names for ref in refs):raise ValueError('Missing review HTML asset target')
            expected_style=(style_plan or {}).get('pages',{}).get(path)
            if row.get('retainedOfficialStyles')!=expected_style:
                raise ValueError('Missing or unbound retained stylesheet page provenance')
            retained_references=Counter(ref for ref in refs if ref in (style_plan or {}).get('assets',{}))
            expected_references=Counter(r['selectedPath'] for r in (expected_style or {}).get('stylesheetBindings',[]))
            if retained_references!=expected_references:
                raise ValueError('Retained stylesheet references used outside their approved page context')
            if expected_style:retained_styles.validate_page(data,path,expected_style,style_plan)
            inline.extend({'path':path,**r} for r in decode_inline_rasters(data))
            expected.add(path)
        source_pages=set()
        for n in sorted(src.namelist()):
            if not SCOPE.fullmatch(n):continue
            prefix=n.rsplit('/',1)[0]+'/clean/'
            manifest=json.loads(member(src,n,MAX_RECORD))
            records={r['clean']:r for r in manifest.get('records',{}).values() if r.get('clean')}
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
                record=records.get(row['path'],{})
                originals[path]={'data':data,'scope':manifest.get('scope'),'url':row.get('url'),
                    'capture':record.get('timestamp'),'actual':record.get('actual'),'requested':record.get('requested'),
                    'rawSha256':record.get('sha256')}
            path=prefix+'assets/missing.svg'
            if path in expected or member(z,path,MAX_RECORD)!=member(src,path,MAX_RECORD):raise ValueError('Placeholder changed')
            expected.add(path);counts['placeholderFiles']+=1
        if source_pages!={row['path'] for row in report['pages']}:raise ValueError('Source and review page inventories differ')
        derivatives={row.get('path'):row for row in report.get('derivedAssets',[])}
        if len(derivatives)!=len(report.get('derivedAssets',[])):raise ValueError('Duplicate derived asset')
        for row in report.get('derivedAssets',[]):
            path=row.get('path','');data=member(z,path,MAX_RECORD)
            if path in expected or path in src.namelist():raise ValueError('Derived asset collides with original inventory')
            kind=row.get('kind')
            if kind in localized_kinds:
                if kind==ADVERTISING_KIND:
                    prefix=path.split('/assets/',1)[0]+'/'
                    approved=advertising_asset(prefix,image_bundle)
                    approved_data=image_bundle['files'][image_bundle['advertising']['image']['file']] if approved else None
                else:
                    approved=image_plan['assets'].get(path);approved_data=image_plan['data'].get(path)
                if row!=approved or data!=approved_data:raise ValueError('Official derivative differs from its verified image bundle')
            if kind=='static-rendered-frame':validate_derived_asset(row,data)
            elif kind==HEADER_KIND:
                if row.get('variant')=='2020':header_2020.validate_asset(row,data,latest_header)
                else:validate_localized_header_asset(row,data,localized_headers)
            elif kind==LOCALIZED_KIND:validate_localized_derivative(row,data,originals)
            elif kind==ADVERTISING_KIND:validate_advertising_derivative(row,data)
            elif kind==CSS_KIND:validate_css_derivative(row,data,originals,derivatives)
            elif kind==retained_styles.KIND:retained_styles.validate_asset(row,data,style_plan)
            else:raise ValueError('Unknown derived asset kind')
            if kind in (CSS_KIND,retained_styles.KIND):
                refs,stats=visual_refs(data,path,True)
                if any(r not in names for r in refs):raise ValueError('Missing derived CSS asset target')
                inline.extend({'path':path,**r} for r in decode_inline_rasters(data,True))
                entry={**row,'cssReferences':len(refs),'emptyCssReferences':stats['emptyCssReferences']}
            else:entry={**row,**decode_image(data,'.png')}
            derived.append(entry);derived_kinds[kind]+=1
            expected.add(path);derived_total+=len(data)
        if names!=expected:raise ValueError('Unexpected review ZIP entries')
        if total+derived_total>MAX_TOTAL:raise ValueError('Asset byte limit')
    import PIL,fontTools
    result={'version':1,'status':'offline-asset-decode-only','assemblySha256':file_hash(assembly),'reviewSha256':file_hash(review),'pillow':PIL.__version__,'fontTools':fontTools.__version__,'pages':len(report['pages']),'assets':len(assets),'images':counts['images'],'onePixelImages':counts['onePixelImages'],'fonts':counts['fonts'],'css':counts['css'],'placeholderFiles':counts['placeholderFiles'],'inlineRasterReferences':len(inline),'inlineRasterImages':len({r['sha256'] for r in inline}),'inlineRasters':inline,'bytesChecked':total,'files':assets}
    css_count=derived_kinds[CSS_KIND]+derived_kinds[retained_styles.KIND]
    if 'derivedAssets' in report:result.update(derivedAssets=len(derived),derivedImages=len(derived)-css_count,
        derivedCss=css_count,derivedKinds=dict(sorted(derived_kinds.items())),derivedBytesChecked=derived_total,derivedFiles=derived)
    if image_bundle:result['officialImagesBundleSha256']=image_bundle['sha256']
    if localized_headers:result['officialHeaderLocalizationBundleSha256']=localized_headers['sha256']
    if latest_header:result['officialHeader2020BundleSha256']=latest_header['sha256']
    if style_plan:result['officialStyleBaselineAssemblySha256']=style_plan['baselineAssemblySha256']
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('assembly','review','output'):p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--official-images',type=Path,help='Exact verified source bundle required for localized images, their CSS and editorial ad derivatives')
    p.add_argument('--official-header-localization',type=Path)
    p.add_argument('--official-header-2020',type=Path)
    p.add_argument('--official-style-baseline',type=Path)
    a=p.parse_args();result=audit(a.assembly,a.review,a.official_images,a.official_header_localization,a.official_header_2020,a.official_style_baseline)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='files'},ensure_ascii=False))
if __name__=='__main__':main()
