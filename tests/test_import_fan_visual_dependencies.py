import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fan_visual_dependency_report import priorities

class FanVisualPriorities(unittest.TestCase):
    def fixture(self,archive,bodies=('', ''),styles=('', ''),css=None,extra_head='',broken=None,icon='https://cdn.example.jp/site-badge.png',third_body=None,css_unresolved=True):
        scope='fan.example.jp/';prefix='raw_import/fan/';records={};rows=[]
        with ZipFile(archive,'w') as z:
            for i,body in enumerate(bodies):
                url=f'https://{scope}page{i}.html';raw_path=f'raw/page{i}.bin';clean=f'pages/{i}.html'
                text=f'<!doctype html><html><head><link rel="shortcut icon" href="{icon}">{extra_head}</head><body>{body}'
                if styles[i]:text+='<style>'+styles[i]+'</style>'
                text+='</body></html>';raw=text.encode()
                rec={'status':'downloaded','format':'html','actual':url,'raw':raw_path,'clean':clean,'charset':'utf-8','sha256':hashlib.sha256(raw).hexdigest()}
                if broken=='base':rec['actual']='not-a-url'
                if broken=='digest' and i==1:rec['sha256']='0'*64
                if broken=='format' and i==1:rec['format']='image'
                if broken=='record' and i==1:pass
                else:records[url]=rec
                if broken!='missing' or i!=1:z.writestr(prefix+raw_path,raw)
                # The cleaner has already erased missing URL values. The proof
                # must inspect raw HTML, including inline styles, to find them.
                link='<link rel="stylesheet" href="../assets/style.css">' if css is not None else ''
                z.writestr(prefix+'clean/'+clean,'<html><head><link rel="icon">'+link+'</head><body style="background:url(\'\')"></body></html>')
                rows.append({'url':url,'path':clean,'unresolvedLinks':[icon]})
            if third_body is not None:
                url=f'https://{scope}third.html';raw=b'<html><head></head><body>'+third_body.encode()+b'</body></html>'
                records[url]={'status':'downloaded','format':'html','actual':url,'raw':'raw/third.bin','clean':'pages/third.html','charset':'utf-8','sha256':hashlib.sha256(raw).hexdigest()}
                z.writestr(prefix+'raw/third.bin',raw);z.writestr(prefix+'clean/pages/third.html','<p>Locally resolved fixture</p>')
                rows.append({'url':url,'path':'pages/third.html','unresolvedLinks':[]})
            if css is not None:
                url=f'https://{scope}style.css';raw=css.encode()
                records[url]={'status':'downloaded','format':'css','actual':url,'raw':'raw/style.bin','clean':'assets/style.css','charset':'utf-8','sha256':hashlib.sha256(raw).hexdigest()}
                z.writestr(prefix+'raw/style.bin',raw);z.writestr(prefix+'clean/assets/style.css','a{background:url("")}')
                rows.append({'url':url,'path':'assets/style.css','unresolvedLinks':[icon] if css_unresolved and icon in css else []})
            z.writestr(prefix+'manifest.json',json.dumps({'scope':scope,'records':records}))
            z.writestr(prefix+'clean/clean-manifest.json',json.dumps({'files':rows}))
        state={'privateTargets':[],'queue':{'icon':{'scope':scope,'url':icon,'status':'retry','kind':'asset'}}}
        return priorities(archive,state,'123')

    def test_head_icon_exclusivity_changes_only_effective_count(self):
        with TemporaryDirectory() as td:
            report=self.fixture(Path(td)/'source.zip')
            self.assertEqual(report['version'],2)
            self.assertEqual(report['rows'],[{'scope':'fan.example.jp/','url':'https://cdn.example.jp/site-badge.png',
                'referenceCount':2,'directPages':2,'cssDependentPages':0,'priorityReferenceCount':0}])

    def test_any_other_raw_consumer_preserves_the_full_weight(self):
        icon='https://cdn.example.jp/site-badge.png'
        bodies=[f'<img src="{icon}">',f'<a href="{icon}">Open image</a>',f'<table background="{icon}"></table>',
                f'<img srcset="{icon} 2x">',f'<div style="background:url(\'{icon}\')"></div>',
                f'<div data-unknown-resource="{icon}"></div>']
        with TemporaryDirectory() as td:
            for i,body in enumerate(bodies):
                with self.subTest(body=body):
                    result=self.fixture(Path(td)/f'{i}.zip',bodies=(body,''))
                    self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            result=self.fixture(Path(td)/'inline.zip',styles=(f'a{{background:url("{icon}")}}',''))
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            result=self.fixture(Path(td)/'third.zip',third_body=f'<img src="{icon}">')
            self.assertEqual(result['rows'][0]['referenceCount'],2)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            ico='https://cdn.example.jp/body-image.ico'
            result=self.fixture(Path(td)/'body-ico.zip',icon=ico,bodies=(f'<img src="{ico}">',''))
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)

    def test_raw_css_and_reachable_dependencies_keep_the_weight(self):
        icon='https://cdn.example.jp/site-badge.png'
        with TemporaryDirectory() as td:
            result=self.fixture(Path(td)/'css.zip',css=f'a{{background:url("{icon}")}}')
            self.assertEqual(result['rows'][0]['cssDependentPages'],2)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            # A resource may already resolve in the linked stylesheet's binding;
            # no missing CSS URL remains, but its raw consumer still matters.
            result=self.fixture(Path(td)/'resolved-css-consumer.zip',css=f'a{{background:url("{icon}")}}',css_unresolved=False)
            self.assertEqual(result['rows'][0]['cssDependentPages'],0)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            # Comment-like bytes in a URL are not stylesheet comments.
            url='https://cdn.example.jp/a/*badge*/image.png'
            result=self.fixture(Path(td)/'url-path.zip',icon=url,css=f'a{{background:url("{url}")}}')
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)

    def test_ambiguous_or_missing_raw_sources_never_reduce_weight(self):
        with TemporaryDirectory() as td:
            for broken in ('base','digest','format','record','missing'):
                with self.subTest(broken=broken):
                    result=self.fixture(Path(td)/(broken+'.zip'),broken=broken)
                    self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            for i,head in enumerate(('<base href="https://other.example.jp/">',
                                     '<link rel="icon" href="one.png" href="two.png">',
                                     '<link rel="icon stylesheet" href="https://cdn.example.jp/site-badge.png">')):
                with self.subTest(head=head):
                    result=self.fixture(Path(td)/f'head{i}.zip',extra_head=head)
                    self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)

    def test_unknown_css_reference_syntax_falls_back_but_glyphs_and_ie_hacks_do_not(self):
        with TemporaryDirectory() as td:
            for i,css in enumerate((r'a{background:url("site\2d badge.png")}',r'a{background:u\72l("site-badge.png")}',
                                    'a{background:u/**/rl("site-badge.png")}','a{background:image-set("site-badge.png" 1x)}',
                                    r'@im\70ort "style.css";', 'a{background:url(var(--image))}', '/* incomplete',
                                    "a{filter:progid:DXImageTransform.Microsoft.AlphaImageLoader(src='site-badge.png')}",
                                    '''a{-ms-filter:"progid:DXImageTransform.Microsoft.AlphaImageLoader(src='site-badge.png')"}''')):
                with self.subTest(css=css):
                    result=self.fixture(Path(td)/f'unknown{i}.zip',css=css)
                    self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            css=r'''/* Image (layout), a comment's backslash \ */ .glyph:before{content:"\e001"}.old{width:20px\9}'''
            result=self.fixture(Path(td)/'known-non-url-escapes.zip',css=css)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],0)

    def test_unparsed_import_legacy_filter_and_srcset_keep_raw_weight(self):
        icon='https://cdn.example.jp/site-badge.png'
        with TemporaryDirectory() as td:
            # A fully understood plain url() import is not left behind as an
            # unknown @import token after its function has been removed.
            result=self.fixture(Path(td)/'known-import.zip',css='@import url("other.css");',css_unresolved=False)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],0)
            result=self.fixture(Path(td)/'icon-import.zip',css=f'@import url("{icon}");',css_unresolved=False)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            for i,css in enumerate((f'@import/**/"{icon}";',f'@import"{icon}";',
                                    rf'''a{{-ms-filter:"progid:DXImageTransform.Microsoft.\41lphaImageLoader(src='{icon}',sizingMethod='scale')"}}''')):
                with self.subTest(css=css):
                    result=self.fixture(Path(td)/f'css{i}.zip',css=css,css_unresolved=False)
                    row=result['rows'][0]
                    self.assertEqual((row['referenceCount'],row['directPages'],row['cssDependentPages']),(2,2,0))
                    self.assertEqual(row['priorityReferenceCount'],2)
            comma_icon='https://cdn.example.jp/a,b.png'
            result=self.fixture(Path(td)/'srcset.zip',icon=comma_icon,bodies=(f'<img srcset="{comma_icon} 1x">',''))
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)

    def test_only_exact_color_gradient_signature_is_nonresource_evidence(self):
        prefix='progid:DXImageTransform.Microsoft.gradient('
        with TemporaryDirectory() as td:
            for i,args in enumerate(("startColorstr='#123456', endColorstr='#abcdef', GradientType=0",
                                     'GradientType=1,endColorstr="#00ABCDEF",startColorstr="#FF123456"')):
                result=self.fixture(Path(td)/f'color{i}.zip',css='a{filter:'+prefix+args+r')\9}',css_unresolved=False)
                self.assertEqual(result['rows'][0]['priorityReferenceCount'],0)
            unknown=("startColorstr='#123456',endColorstr='#abcdef',GradientType=0,src='site-badge.png'",
                     "startColorstr='#123456',startColorstr='#abcdef',GradientType=0",
                     "startColorstr='#xyz123',endColorstr='#abcdef',GradientType=0",
                     "startColorstr='#123456',endColorstr='#abcdef',GradientType=2",
                     r"startColorstr='\23 123456',endColorstr='#abcdef',GradientType=0")
            for i,args in enumerate(unknown):
                with self.subTest(args=args):
                    result=self.fixture(Path(td)/f'unknown-gradient{i}.zip',css='a{filter:'+prefix+args+')}',css_unresolved=False)
                    self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)
            css=r"a{filter:progid:DXImageTransform.Microsoft.gr\61dient(startColorstr='#123456',endColorstr='#abcdef',GradientType=0)}"
            result=self.fixture(Path(td)/'escaped-gradient.zip',css=css,css_unresolved=False)
            self.assertEqual(result['rows'][0]['priorityReferenceCount'],2)

    def test_exact_scope_and_shared_css_cycle(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip'
            u='https://cdn.example.jp/bg.png';private='https://cdn.example.jp/private.png'
            sc='fan.example.jp/';other='other.example.jp/'
            with ZipFile(a,'w') as z:
                for folder,scope,count in [('fan',sc,2),('other',other,1)]:
                    prefix='raw_import/'+folder+'/clean/'
                    z.writestr('raw_import/'+folder+'/manifest.json',json.dumps({'scope':scope}))
                    rows=[]
                    for i in range(count):
                        p='pages/'+str(i)+'.html'
                        z.writestr(prefix+p,'<link rel="stylesheet" href="../assets/a.css">')
                        rows.append({'path':p,'unresolvedLinks':[u,u,private]})
                    for p,body in [('assets/a.css','@import "b.css";'),('assets/b.css','@import "a.css";')]:
                        z.writestr(prefix+p,body);rows.append({'path':p,'unresolvedLinks':[u,private]})
                    z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
            state={'privateTargets':[private],'queue':{s+url:{'scope':s,'url':url,'status':'retry','kind':'asset'} for s in (sc,other) for url in (u,private)}}
            d=priorities(a,state,'123')
            self.assertEqual(d['nonOfficialHtmlChecked'],3)
            self.assertEqual(d['nonOfficialScopesChecked'],2)
            self.assertEqual(d['rows'],[{'scope':sc,'url':u,'referenceCount':2,'directPages':2,'cssDependentPages':2,'priorityReferenceCount':2}])
            with self.assertRaises(ValueError):priorities(a,state,'invalid')
if __name__=='__main__':unittest.main()
