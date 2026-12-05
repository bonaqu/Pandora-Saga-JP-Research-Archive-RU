"""Exercise the release checker without executing the rest of the site build."""
import ast
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class ViewerAuditBindingTests(unittest.TestCase):
    def test_legacy_and_catalog_bound_reports(self):
        source=Path(__file__).resolve().parents[1]/'scripts/check.py'
        node=next(n for n in ast.parse(source.read_text(encoding='utf-8')).body
                  if isinstance(n,ast.FunctionDef) and n.name=='check_viewer_audit')
        with TemporaryDirectory() as td:
            root=Path(td);(root/'private-review.js').write_bytes(b'viewer fixture')
            (root/'archive-catalog.json').write_bytes(b'{"pages":[1,2]}\n')
            namespace={'root':root,'hashlib':hashlib}
            exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),namespace)
            check=namespace['check_viewer_audit']
            report={'version':1,'status':'offline-private-reader-render-only','reviewSha256':'a'*64,
                    'viewerScriptSha256':hashlib.sha256((root/'private-review.js').read_bytes()).hexdigest(),
                    'chromium':'test fixture','viewport':{'width':1440,'height':1000},'renderedPages':2,
                    'totals':{k:0 for k in ('externalRequests','missingLocalRequests','pageErrors','failedImages',
                            'failedRetainedStylesheets','pagesWithHorizontalOverflow','officialContentJumpPages','fc2BannerClosePages')},
                    'limitations':['fixture']}
            check(report,'a'*64,2)
            bound={**report,'catalogSha256':hashlib.sha256((root/'archive-catalog.json').read_bytes()).hexdigest(),'catalogPages':2}
            check(bound,'a'*64,2)
            for bad in ({**bound,'catalogSha256':'b'*64},{**bound,'catalogPages':3},{**bound,'catalogPages':True},
                        {**report,'catalogSha256':bound['catalogSha256']},{**report,'catalogPages':2},
                        {**bound,'unexpected':0}):
                with self.subTest(bad=bad),self.assertRaises(AssertionError):check(bad,'a'*64,2)
            (root/'archive-catalog.json').write_bytes(b'{"pages":[3,4]}\n')
            with self.assertRaises(AssertionError):check(bound,'a'*64,2)
            check(report,'a'*64,2)


if __name__=='__main__':unittest.main()
