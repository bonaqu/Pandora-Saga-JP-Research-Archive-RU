"""Clean a local import without altering its raw originals. Static, offline preview only."""
import posixpath
import argparse, json, os, shutil, tempfile, time
from pathlib import Path
from bs4 import Comment
from import_common import *
from official_navigation import retained_scheme_navigation,mark_navigation_fallback
from official_gallery import retained_gallery_link,mark_gallery_link
from official_popup import retained_popup_link,mark_popup_link

CSP="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'; script-src 'none'; object-src 'none'; frame-src 'none'"
PLACEHOLDER='<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180"><rect width="320" height="180" fill="#29251f"/><rect x="5" y="5" width="310" height="170" fill="none" stroke="#a78b57"/><path d="M142 67l18-14 18 14v25l-18 17-18-17z" fill="#806b47" stroke="#d4ba7d"/><text x="160" y="137" text-anchor="middle" fill="#e2c491" font-family="sans-serif" font-size="12">Изображение не сохранено</text></svg>'
# Reviewed 2009–2011 portal templates. The HTTP main.css captured in 2013
# originally had the same bytes as its 2010 entry point, but resolves imports
# to different top/sub captures. Bind only these exact old templates to the
# already retained 2010 chain. Newer HTTP captures must not invalidate that
# independently pinned target chain. This is not a general scheme fallback.
OFFICIAL_2010_HTML = {
    # Twelve exact early news captures from the final frozen r48 public pass.
    '7cacf0ab2ed456e047aed0df5ffaba1f3352fbd63261184d8f494c7ad2a85cc2':'20101127114100',
    'cf845899d9b2397e6434910a105c65ac648f2312d22c1780c37196dae5ee0c7e':'20101127111438',
    '512e1c662b59c040f8e230284e9440fa02cedf7cdf6b51eb42c3af9e4a36fcbc':'20101127130259',
    '96059859c08048db45454979b2d2a7e5d64f6f6f7ce2d6ae13103709a995811a':'20101127101847',
    '533eb0a74cf3611ec57c596bd9f9c29d81f625c923c535289ecf6ae51ee532da':'20101127105946',
    '9806d9d1579f08c773c59686c690124c464aad0915daf080bad9534bbd4cea9e':'20101127095817',
    'ced97162c7572910c8f7490f4046375dc0c768464222f6026146c3e111e30e60':'20101127103302',
    '292383c04f7900b6fb28320def18e78f6a9e4a434628e69508c28c5a7e778fd5':'20101127120906',
    '9b1587736b4aa3c0f4783768073ccc30243fb52891bc60a84194dc4518a87b59':'20101127113954',
    '55ab97470bf857e63c8ba61bd0ddb92b2831be1d9cfcf0420bfa532da09b8458':'20101127113914',
    '9170dd53a2e4b78f90d0077fe103e8958d17326cf45ef914498da18a787bcca5':'20101127113938',
    '6919229d07165b98d1bd75ab381c0a5251af2a2137c6ad0b54ec2514583fa4ac':'20101127114115',
    # Exact early product/catalog templates in r48 public batches 02 and 03.
    '18a6cdd4b0cfe24f7e5f049d9a417b5b27161bd118b2c2b27ce94b806a4e63eb':'20110602160553',
    '14cf38472dfd6384911eed322684ef674ee84862db8408c976f6333275b2f194':'20110602161029',
    'dbf9399f0473f5b68a26570715143725c7281553d28675548ed62d12b91ada04':'20110602173828',
    '051cd1ba6151c1dbab9a96fa3fb02d1eecefb5b04373a2a5e7fb336d485520e9':'20110602160657',
    'cd5bb0fabd393905354172a56d097204f69acd4eb04da745cfb235bd61f1021d':'20110602160631',
    'c9452b8e2331674fe9cd2b16954ad8e3ddfce7643fb5b4495e51ae0e4d37dd14':'20110602160626',
    '2c71f51c3319c37fdba70e60e338a3dcb1391f748604caf56017731e8834f9ee':'20110602160621',
    'f1134b751a1241a8889e2cc92b0b67760d040159f9fdf453d3449a84604af391':'20110602160617',
    '08e18709b20d5c253f9a95e8b27d1f9b90f7f156bb222e8462d9e06f10a65add':'20110602160612',
    '30e53640be05dba73eb6df58335c2353656b0a3e798f2ea3cde9cfaa9bde213c':'20110602180746',
    'c8d8e6018c3f8b1ca03957095c043a1a66b71b452f2bd22407e8a519bc397aaf':'20110602180734',
    '2731bb80f503c32171d58a60d9d0fdd327b4474fec241da4140f9d0006178b55':'20110602160524',
    '3dde78d8883f0a46961a577182022a486fd20cf8a71bd603b943c0b5066c9165':'20110602160519',
    '3b9c147f3b88298cc4b6c25a647d7f97253fccdd780ca8c4ad8825fff1542735':'20110602160459',
    '17b5a5f0dd9d579c0f7d3ce90d6995049105b4b83d597e0b636f13b32ac29fb2':'20101127192614',
    '7bb002378b9f125681ba034e0d415de978ed17de92d529b3f8860328ae3a3a23':'20110602160528',
    '88f045d51d3b506c6f255a0a9371e0db6dbd6e024bd6c107ed8c6e263e3ab3bf':'20110602160559',
    '4e264543f8a8faa026029d7b10ef2f883dcaf40f1d61ab25272935f401b9c661':'20110602160812',
    '5b5a39f8e9c7bd109e897bbd0ae7ddb1d6483d35c01c3bab7571a7fbfeec575b':'20110602160822',
    '37f30734509350c24877de89c9ade8b17d39d295e61c1871e4b48e0f0408fbe9':'20110602160826',
    '160b97a9890b4d39f6be8d184fc005257786d2fd4e4fe75bb154980f815f35cb':'20110602160831',
    'c3194bbbc15f07d422b0c7009191516c9b88b38c7beaa7e9e4c3fb484fd48b68':'20110602160836',
    '12ee435a966cea33b3a4445c7197f15cbcbef5117a5db0b8c582f5fbda0505c1':'20110602160743',
    'e86d15ea809b7b6cc14573fe795f08277e3f9173057a4f0cb3379154573281a4':'20110602160732',
    '6d3e0fe8cdbdf2d63b0dadeb1364c7f6f2be760f0ccd4fc41ed696b44e790b95':'20110602180752',
    # Nine exact early product-card templates recovered in r48 public batch 01.
    'a13f4bc52db26d7370c2cf55392a5cdab4e4d1a0c86c1043fc29f308bc1d656d':'20110602160848',
    '916d1a35bf03902363c956916abae92e2ad8f78171748c3ee60c0b86b629a9ee':'20110602160843',
    '3461576ac9c77ddd415dabf0f0636b5d1011fcbc75a28e9cd6ddad9347d60c56':'20110602160854',
    '2a29913cfcab4277ea007e5bfadfea4c1ef71d2dc4c980d3b9fcfe7b6a25726a':'20110602160923',
    '838a6a92862f4acb18b01703e830f32f30ee825bb455ebc4ad0b16f1573922ee':'20110602160913',
    'e53b2af2d18565c528c80b7712c3f74f581e071afe7149b2fb509b0a25726d68':'20110602160903',
    'f31c38b50d681d91bde6095e3299723442c2469cbb1e22ebcadd77573cc878ef':'20110602160542',
    'a45f0c6b089291bfba2aaf790930749e1f4252063a50342e1a351f4a82fa2e88':'20110602160713',
    '6c2dd10882c40daa8a6a11acbe6538a27f7cc6cbb60771b30084fd326a366ea6':'20110602161033',
    # Exact early templates in the second, reviewed r48 deep-section batch.
    '0b13f812f07e5188f1facb689158fb909419d23029bec3d0bb288ba5ae74e044':'20110602163125',
    'f0d3cd1c244a09ffadbea0ab6ce1a201e8bf3f9d72de8a8769e0203790afd5b5':'20110602163836',
    '3ec94d34852965585e5c5181e4b0962b928ffffe1fc0db16ac0a80cd9e2e51f5':'20101128042836',
    '02fa57767c8658dafb07cdc516479110db98d5abafc2b19e4a87d7be3d543531':'20101127211343',
    '9d0682dcbb09e318cc346852d8419ec06beea4035994abb96605287de8c88849':'20101127102131',
    # Additional retained early templates recovered with the r48 navigation batch.
    '8fa3e02ced0fba7c5db3b1e91d5c82ddea4a859408306833c88554b616fc2fe3':'20101127175718',
    '94a25bac6e9d3f8ea55a094d84ad21e7b2af067d96aa2e3a0baa463eb2781fe4':'20101127155852',
    '6de28e2ff4e599944a32b863efe2a219c3bd930994daf40a48eb75cf7ec00fdf':'20101127094620',
    '88a944f508ef4d19d6fabfd5f8739d670ff95f2291faaf05c914ffe6cf3b0f6e':'20101127121253',
    '6430f8c4520a36e5ae4dd60a5a6aca22b42ed5e8aae884128dd76fdf6090bee4':'20101127170408',
    'a3ee3c0644b8b7d16a499309ade0754c998b40e8772998abce89139b0e11ff92':'20101127192042',
    'ea1a7b11718ea5602922c1420bde827688e64aa591c92011520aa6c094a03a9d':'20101127173929',
    'd48fbefb960befdaa09c4c9dfb987fb1d5c3e56c2ded72bc0c5d4b371b748d97':'20101127155321',
    'fed980c8e3341ab2e88d2296b0df13962d566aa8c2161b7751b367f3aa70afa0':'20110602163204',
    'f244c7b7c57511cf173326e01bf4da6fe2a3d6e612cf6f7d0cbf94b0c9ee6722':'20101128040859',
    '3bdb477f873cdbedf7eae6843eebc8e04baa61ba2c8a31c0beed82ff74380a33':'20101127175532',
    '137f27b09ec933fb0cd09d7985c49ac91d976962c09afcd7bcd6d6ac68733c00':'20101128043415',
    '5a625ead4389d6f331d1b57bffb5cf2da62386b66801f580ca7c6bf3a4b78035':'20101128042458',
    '03475e8de1dc9354117ccc9ac880b87f8cfb04298cdf38029c6aef254d53ba97':'20110602160724',
    '04d25b3819c30290e68e865def42558b60267bd0d6264a11c81bb96da693a91b':'20101128042929',
    '0d4e1692f66576d39df826d711eec48f4686328ac8b6b566d9a88797b4a90c0e':'20101127204847',
    '1327fe7ca5df2ce866b189e819159a3b95fd320269fe654f03a4fda567364b36':'20110602160839',
    '13b7500d90e82d44854843a3dfbcac97b4a73ace7fa8b91fc2e1bff2d8211a3d':'20101128043051',
    '19daec485ae9827c4cba7fd02e3851030bdca0b77c03a1ebbcdfec21d37d197a':'20101127195029',
    '224805964a25c1ceee0a9fbb074ab1cad16dd9c6416499a0e243946701b6ccb9':'20101128043654',
    '4d508733cf4bca598b9bfe56226f94e9474240c94e443882a0a79f1db09cee57':'20101127192231',
    '5a893ff40238e65d7ac0f40f34726d7844d53d0153b87447ebc5d493cd1cda37':'20101128043253',
    '5fc14de0d9a96bb34ba191651a817c086a8ca6c8ef05b7c08c9cb9f8891875ec':'20101127191712',
    '615ae7a7cacd5af52b39d477720d0260b08e6ea4fc5894e847f04c5357749c74':'20090926222430',
    '6ab0f25b858a0fd7775e6dcc2e5d65c6ad1b1faf5284796acd40ac38966a8413':'20101128043129',
    '74689ab785a1375689bc255fd7160fe640444cb03f2f489f0c4eedeae72c4e14':'20101127201939',
    '75cad58e1cb9e1f58fd622ed261bdf4de6d35f565421d2375a1f667db9947e4a':'20101127211845',
    '7a5fb7632b05362edd57ea6155eaa057a86c056b99ff3e58964f65ae05a00088':'20110602160546',
    '809772019955982b63f7eacea6da7246f15eca8be6200db8c636ed3c84034a4b':'20101127200544',
    '86f1f4c7126c745171742028d0cb42cd9f7601813431f61c47d53bd73ffa930e':'20101127195936',
    '8a401a87f67ac5a6d4cd0d2ee427cc5d4bb693d80fb470075ed6ae1a0a39083d':'20110602160708',
    '9ae2a4916788534d96d150be9e1e446a8fe318c7b1b6226067373e6f2be6dc93':'20101128041103',
    'aa94bb7a0deb098dc4f1546a46bcfdc7d7efbf2274674da9c5c95c481898a560':'20101127205818',
    'acdc995b7de7d5c91f410b2440c50018b3889f23b4897c76584c28dcbf9959d7':'20101128041623',
    'adfc07e5282484af0af2f53b46bd9c871ef144090cb620f7164cd1c9b300b520':'20090505232242',
    'b8ee86f29a0e381cb4ac86be6ca36ce53757bdbba077c87f87c9c555807bfcb7':'20101128040617',
    'c85911601f849347de8c770dbcc7e50ac586c31a7bd5539a17372cf2f9c30de9':'20101127205250',
    'c9f28589e7b0d440a55658238b27ead976dd6906293446b08c790a59db1b72b1':'20101127192121',
    'ca7a93fa38bcaf578c933d2a6e0cdf998e6c68ebf9f78755d300e7fde514860d':'20101127195402',
    'dc6fdefa3b2067d6f36707ea7a1db4d7d05a0201054faf99e8405e1a7383e97b':'20101127211149',
    'f1e1ebb67df71234d976edb4c17ee939bee7f2197e0fb23f2d11c1a050c4c8a2':'20101127201317',
    'f4e2e9b72bad726706328ee96bf3b549cc2007f225035e0d45721f16f2cd25b6':'20110602160858',
    'f6634064b2adff642b42cd68ce3adea5638b1c35a035b745ab96be210cc2855d':'20101128043612',
}
OFFICIAL_LAYOUT_CSS = {
    'https://pandorasaga.com/img/main.css':('https://pandorasaga.com/img/main.css','20101127093447','2eae14e3451ece63777e60918b7fa95b168a3376ce4ef77a8a531b8c434af476'),
    'https://pandorasaga.com/img/top.css':('http://pandorasaga.com/img/top.css','20101127130411','6070c2b579112b87d867311c23262798efb8993938eff815a05d306ca6ce911c'),
    'https://pandorasaga.com/img/sub.css':('http://pandorasaga.com/img/sub.css','20101127130313','30c8b483e20db8b8c627e30d6f316a8be81df9f8d07c7cab35adec2d88a8b3ff'),
    'http://pandorasaga.com/img/main.css':('http://pandorasaga.com/img/main.css','20130501122600','2eae14e3451ece63777e60918b7fa95b168a3376ce4ef77a8a531b8c434af476'),
    'http://pandorasaga.com/img/top.css':('http://pandorasaga.com/img/top.css','20130507085351','4d9c27543db7f70edfaa54237f20b5772d9ef001b699d40388a088bd426f6d82'),
    'http://pandorasaga.com/img/sub.css':('http://pandorasaga.com/img/sub.css','20130507100030','05457b269e408a048302d07bc7f64a9fa153f93a6dd9dd366f0695492d7f3180'),
}
OFFICIAL_MAIN_HTTP = 'http://pandorasaga.com/img/main.css'
OFFICIAL_MAIN_2010 = 'https://pandorasaga.com/img/main.css'

def reviewed_official_stylesheet(raw,rec,records,soup):
    """Return one reviewed static binding; never alter a source capture."""
    expected_capture=OFFICIAL_2010_HTML.get(rec.get('sha256'))
    if (not expected_capture or rec.get('status')!='downloaded' or rec.get('format')!='html' or
        rec.get('timestamp')!=expected_capture or digest(raw)!=rec.get('sha256')):
        return None
    address=urlsplit(rec.get('actual',''))
    if address.scheme not in ('http','https') or address.netloc!='pandorasaga.com':
        return None
    if (len(soup.select('.all_bottom'))!=1 or len(soup.select('.all_shadow'))!=1 or
        len(soup.select('.all_shadow .main_body_base .sub_mainbox'))!=1 or
        soup.select_one('.body_shadow') is not None):
        return None
    links=[t for t in soup.find_all('link') if
           'stylesheet' in [str(v).lower() for v in (t.get('rel') or [])] and
           original(t.get('href',''),rec['actual'])==OFFICIAL_MAIN_HTTP]
    if len(links)!=1:
        return None
    for url,(actual,capture,raw_sha) in OFFICIAL_LAYOUT_CSS.items():
        # The HTTP version is not used by this binding. Requiring its old
        # identity disabled 100 valid bindings when the latest portal's HTTP
        # CSS was added, despite all selected 2010 HTTPS captures being intact.
        if not url.startswith('https:'):
            continue
        resource=records.get(url,{})
        if (resource.get('status')!='downloaded' or resource.get('format')!='css' or
            resource.get('requested')!=url or resource.get('actual')!=actual or
            resource.get('timestamp')!=capture or resource.get('sha256')!=raw_sha or
            resource.get('clean')!='assets/'+key(url)+'.css' or resource.get('parseError')):
            return None
    selected=records[OFFICIAL_MAIN_2010]
    return {
        'binding':'reviewed-official-2010-layout',
        'originalUrl':OFFICIAL_MAIN_HTTP,
        'selectedUrl':OFFICIAL_MAIN_2010,
        'path':selected['clean'],
        'pageSha256':rec['sha256'],
        'pageCapture':rec['timestamp'],
        'stylesheetSha256':selected['sha256'],
        'stylesheetCapture':selected['timestamp'],
        'dependencyCaptures':[
            {'url':url,'actual':actual,'timestamp':capture,'sha256':raw_sha}
            for url,(actual,capture,raw_sha) in OFFICIAL_LAYOUT_CSS.items()
            if url.startswith('https:') and url!=OFFICIAL_MAIN_2010
        ],
    }


OFFICIAL_LATE_WARRIOR = {'pageRequested': 'http://pandorasaga.com/game_data/game_data_3_01.html', 'pageActual': 'https://pandorasaga.com/game_data/game_data_3_01.html', 'pageSha256': 'e23cca89f45c76f336f728c73e0d8758febd02b70c7a562b77d22d981622ac3c', 'pageCapture': '20190724072128'}
OFFICIAL_LATE_DEPENDENCIES = [{'url': 'https://pandorasaga.com/css/style.css', 'actual': 'https://pandorasaga.com/css/style.css', 'timestamp': '20190906033824', 'sha256': 'e89acbe987185990b131a756de997fa5ce99d9879f6860473e9e24e45861adb8', 'format': 'css', 'path': 'assets/3cab65099c19265da1efe25a.css'}, {'url': 'http://pandorasaga.com/img/main.css', 'actual': 'http://pandorasaga.com/img/main.css', 'timestamp': '20191004200127', 'sha256': 'f87f59704df17685bde020eb925007a7725ac39681ce1e5092f658e702e622df', 'format': 'css', 'path': 'assets/e2de4444f48e54097fca87c7.css'}, {'url': 'http://pandorasaga.com/img/other.css', 'actual': 'http://pandorasaga.com/img/other.css', 'timestamp': '20191004200129', 'sha256': '8edc4bcf16c498bb6cb5ce399748ab5cad41a6bdd1d8d78126b4d5ef33d3caed', 'format': 'css', 'path': 'assets/1aab377e1b22402862cb0ff2.css'}, {'url': 'http://pandorasaga.com/img/top.css', 'actual': 'https://pandorasaga.com/img/top.css', 'timestamp': '20190724074531', 'sha256': 'e8ade1ef81016a86b90153ee8355d69ff5fede6d501fd0b30fac51499d949ce1', 'format': 'css', 'path': 'assets/eacec66367728fafbf79e371.css'}, {'url': 'http://pandorasaga.com/img/sub.css', 'actual': 'https://pandorasaga.com/img/sub.css', 'timestamp': '20190724071841', 'sha256': '5c2ce4b3787eca76c4c41dbf93230b10b1b73c6236bf929c261a9dfee4869a07', 'format': 'css', 'path': 'assets/e70ae60f9153042e5f851738.css'}, {'url': 'https://pandorasaga.com/img/game_data/3/job_warrior_top.png', 'actual': 'https://pandorasaga.com/img/game_data/3/job_warrior_top.png', 'timestamp': '20131029073707', 'sha256': 'd11d017231c786f3194aa673bd74ee6d360dc92322b9ab434fa5b21e3034f46e', 'format': 'image', 'path': 'assets/5ff260336236c11037a1ac72.png'}]
OFFICIAL_LATE_DISPLACED = {'https://pandorasaga.com/img/main.css': {'requested': 'https://pandorasaga.com/img/main.css', 'actual': 'https://pandorasaga.com/img/main.css', 'timestamp': '20101127093447', 'sha256': '2eae14e3451ece63777e60918b7fa95b168a3376ce4ef77a8a531b8c434af476', 'clean': 'assets/afaedc16536a2752545f25f4.css'}, 'https://pandorasaga.com/img/other.css': {'requested': 'https://pandorasaga.com/img/other.css', 'actual': 'https://pandorasaga.com/img/other.css', 'timestamp': '20101127094009', 'sha256': '8edc4bcf16c498bb6cb5ce399748ab5cad41a6bdd1d8d78126b4d5ef33d3caed', 'clean': 'assets/57f4dd3e096a33f47e29fdfb.css'}}


def reviewed_late_warrior_stylesheets(raw,rec,records,soup):
    """One exact late Warrior capture; never globally alias an HTTP asset."""
    pin=OFFICIAL_LATE_WARRIOR
    if (rec.get('requested')!=pin['pageRequested'] or rec.get('actual')!=pin['pageActual']
            or rec.get('timestamp')!=pin['pageCapture'] or rec.get('sha256')!=pin['pageSha256']
            or digest(raw)!=pin['pageSha256'] or rec.get('status')!='downloaded' or rec.get('format')!='html'):
        return []
    if len(soup.select('#header'))!=1 or len(soup.select('.job_war'))!=1:
        return []
    links=[t for t in soup.find_all('link') if 'stylesheet' in [str(v).lower() for v in (t.get('rel') or [])]]
    if [original(t.get('href',''),rec['actual']) for t in links]!=[
            'https://pandorasaga.com/css/style.css','https://pandorasaga.com/img/main.css','https://pandorasaga.com/img/other.css']:
        return []
    for dep in OFFICIAL_LATE_DEPENDENCIES:
        row=records.get(dep['url'],{})
        if (row.get('requested')!=dep['url'] or row.get('actual')!=dep['actual'] or row.get('timestamp')!=dep['timestamp']
                or row.get('sha256')!=dep['sha256'] or row.get('format')!=dep['format'] or row.get('clean')!=dep['path']
                or row.get('status')!='downloaded' or row.get('parseError')):
            return []
    output=[]
    for ordinal in (1,2):
        original_url=original(links[ordinal]['href'],rec['actual']);selected='http:'+original_url[6:]
        displaced=records.get(original_url)
        if displaced is None:
            if ordinal!=2:return []
        elif (displaced.get('status')!='downloaded' or displaced.get('format')!='css' or displaced.get('parseError')
                or any(displaced.get(k)!=v for k,v in OFFICIAL_LATE_DISPLACED[original_url].items())):
            return []
        r=records[selected]
        binding={'binding':'reviewed-official-late-stylesheet','stylesheetOrdinal':ordinal,'originalUrl':original_url,
                 'selectedUrl':selected,'path':r['clean'],**pin,'stylesheetActual':r['actual'],
                 'stylesheetSha256':r['sha256'],'stylesheetCapture':r['timestamp'],
                 'dependencyCaptures':[dict(x) for x in OFFICIAL_LATE_DEPENDENCIES]}
        if displaced is not None:binding['displacedStylesheet']={k:displaced[k] for k in ('requested','actual','timestamp','sha256','clean')}
        output.append(binding)
    return output

def relative(src,dest):
    # Anchor both virtual ZIP paths, independent of the process working directory.
    root='/archive/scope/clean/'
    return posixpath.relpath(root+dest,root+posixpath.dirname(src))
def rewriter(records,rec,missing,shared=None,reused=None,shared_pages=None,linked_pages=None,navigation_bindings=None):
    aliases=dict(records)
    redirects={}
    for v in records.values():
        if v.get('actual') and v.get('status')=='downloaded':
            redirects.setdefault(v['actual'],[]).append(v)
    # A recorded request is authoritative. Ambiguous redirect aliases must
    # not silently choose another capture or a different historical version.
    for url, candidates in redirects.items():
        if len(candidates)==1:aliases.setdefault(url,candidates[0])
    def rewrite(value,kind):
        if not isinstance(value,str):return None
        if value.startswith('#') and kind=='link':return value
        base=rec['actual'];u=original(value,base)
        dest=aliases.get(u,{})
        if dest.get('status')=='downloaded' and dest.get('clean') and not dest.get('parseError'):
            if kind=='link' and dest['format'] not in ('html','image'):return None
            if kind!='link' and dest['format']=='html':return None
            tail=urlsplit(value).fragment
            return relative(rec['clean'],dest['clean'])+('#'+tail if tail else '')
        # A labelled navigation substitution, not an alias capture. Preserve
        # exact targets and ambiguous redirects; never substitute an asset.
        if kind=='link' and u not in aliases and u not in redirects:
            binding=retained_scheme_navigation(u,records,rec)
            if binding:
                if navigation_bindings is not None:navigation_bindings.append(binding)
                tail=urlsplit(value).fragment
                return relative(rec['clean'],binding['path'])+('#'+tail if tail else '')
        # A link may visit an exact, uniquely selected page already present in
        # this offline assembly. Do not treat it as an asset, follow redirects,
        # or replace a record owned by the current scope.
        if kind=='link' and u not in aliases and shared_pages and u in shared_pages:
            if linked_pages is not None:linked_pages.add(u)
            tail=urlsplit(value).fragment
            return relative(rec['clean'],shared_pages[u])+('#'+tail if tail else '')
        # Only exact shared static URL, never another scope's HTML or redirect.
        if kind!='link' and u not in aliases and shared and u in shared:
            dest=shared[u]
            if reused is not None:reused.add(u)
            tail=urlsplit(value).fragment
            return relative(rec['clean'],dest)+('#'+tail if tail else '')
        if u:missing.add(u)
        return None
    return rewrite
def clean_css(text,rewrite):
    context=None
    def sub(m):
        nonlocal context
        v=next(x for x in m.groups() if x is not None).strip()
        if raster_data_uri(v):
            # Keep original raster backgrounds, never data: stylesheets.
            # Preserve offsets while ignoring comment delimiters in @import.
            if context is None:context=re.sub(r'/\*.*?\*/',lambda c:' '*len(c[0]),text,flags=re.S)
            start=max(context.rfind(c,0,m.start()) for c in ';{}')+1
            dest=v if context[start:m.start()].strip().lower()!='@import' else ''
        else:dest=rewrite(v,'asset')
        return 'url("'+(dest or '')+'")'
    text=CSS_URL.sub(sub,text)
    text=CSS_IMPORT.sub(lambda m:m[1]+'"'+(rewrite(m[3],'asset') or '')+'"',text)
    text=re.sub(r'@charset\s+["\'][^"\']+["\']\s*;', '',text,flags=re.I)
    return text
def clean_html(raw,rec,records,missing,shared=None,reused=None,shared_pages=None,linked_pages=None,stylesheet_bindings=None,navigation_bindings=None,gallery_bindings=None,popup_bindings=None):
    soup,enc=parse(raw,rec.get('charset'))
    navigation_bindings=[] if navigation_bindings is None else navigation_bindings
    rewrite=rewriter(records,rec,missing,shared,reused,shared_pages,linked_pages,navigation_bindings)
    # BeautifulSoup's html.parser may interpret a legacy XHTML Content-Type
    # declaration as a non-void meta element. Preserve its children rather
    # than deleting the rest of the head along with the declaration.
    for t in list(soup.find_all('meta')):
        if t.attrs is None or t.parent is None:continue
        if t.contents:
            for child in list(t.contents):t.insert_before(child.extract())
    # Mixed legacy HTML/XHTML can likewise nest the rest of the head inside
    # a void link element. Keep those siblings in source order before removing
    # unsupported links; their scripts and URLs still pass normal cleanup.
    for t in list(soup.find_all('link')):
        if t.attrs is None or t.parent is None:continue
        for child in reversed(list(t.contents)):t.insert_after(child.extract())
    for t in list(soup.find_all(id=lambda x:x in ARCHIVE_IDS)):
        if t.parent is not None:t.decompose()
    for c in soup.find_all(string=lambda x:isinstance(x,Comment)):
        if re.search(r'FILE ARCHIVED ON|WAYBACK|playback timings|archive\.org',str(c),re.I):c.extract()
    for t in list(soup.find_all(['script','iframe','object','embed','base','applet','noscript'])):
        if t.attrs is None or t.parent is None:continue
        if t.name in ('iframe','object','embed','applet'):
            span=soup.new_tag('span');span['class']='archive-inactive';span.string='[Исторический активный блок отключён]';t.replace_with(span)
        else:t.decompose()
    for t in list(soup.find_all('meta')):
        if t.attrs is None or t.parent is None:continue
        if t.has_attr('charset') or (t.get('http-equiv') or '').lower() in ('content-type','refresh','content-security-policy'):t.decompose()
    for t in soup.find_all('form'):
        t.name='div';t.attrs={k:v for k,v in t.attrs.items() if k in ('id','class','style')}
    for t in soup.find_all(['input','button','select','textarea']):t['disabled']='disabled'
    reviewed_stylesheet=reviewed_official_stylesheet(raw,rec,records,soup)
    reviewed_late={b['originalUrl']:b for b in reviewed_late_warrior_stylesheets(raw,rec,records,soup)}
    for t in list(soup.find_all(True)):
        if t.attrs is None or t.parent is None:continue
        gallery=retained_gallery_link(t,raw,rec,records)
        popup=retained_popup_link(t,raw,rec,records)
        for k in list(t.attrs):
            if k.startswith('on') or k in ('action','formaction','ping','target','srcdoc','integrity','nonce','autofocus'):del t[k]
        if t.name=='link':
            t['rel']=[value.lower() for value in (t.get('rel') or [])]
            if not set(t['rel']) & {'stylesheet','icon','shortcut','apple-touch-icon'}:
                t.decompose();continue
        for k in ('href','src','poster','background'):
            if not t.has_attr(k):continue
            kind='link' if t.name in ('a','area') and k=='href' else 'asset'
            previous_bindings=len(navigation_bindings)
            if gallery and k=='href':
                dest=relative(rec['clean'],gallery['path'])
                mark_gallery_link(t,gallery)
                if gallery_bindings is not None:gallery_bindings.append(gallery)
            elif popup and k=='href':
                dest=relative(rec['clean'],popup['path'])
                mark_popup_link(t,popup)
                if popup_bindings is not None:popup_bindings.append(popup)
                if popup.get('navigationFallback'):navigation_bindings.append(popup['navigationFallback'])
            elif t.name=='link' and k=='href' and 'stylesheet' in t.get('rel',[]) and original(t[k],rec['actual']) in reviewed_late:
                binding=reviewed_late[original(t[k],rec['actual'])]
                dest=relative(rec['clean'],binding['path'])
                if stylesheet_bindings is not None:stylesheet_bindings.append(binding)
            elif (reviewed_stylesheet and t.name=='link' and k=='href' and
                'stylesheet' in t.get('rel',[]) and
                original(t[k],rec['actual'])==reviewed_stylesheet['originalUrl']):
                dest=relative(rec['clean'],reviewed_stylesheet['path'])
                if stylesheet_bindings is not None:stylesheet_bindings.append(dict(reviewed_stylesheet))
            else:dest=rewrite(t[k],kind)
            if dest:
                t[k]=dest
                if kind=='link' and len(navigation_bindings)>previous_bindings:
                    mark_navigation_fallback(t,navigation_bindings[-1])
            elif t.name=='img' and k=='src':t[k]=relative(rec['clean'],'assets/missing.svg');t['data-archive-missing']='true'
            else:del t[k]
        # Old pages usually use src; retain only locally resolved srcset candidates.
        if t.has_attr('srcset'):
            candidates=[]
            for item in (t['srcset'] or '').split(','):
                fields=item.split()
                if fields:
                    dest=rewrite(fields[0],'asset')
                    if dest:candidates.append(' '.join([dest,*fields[1:]]))
            if candidates:t['srcset']=', '.join(candidates)
            else:del t['srcset']
        if t.has_attr('style'):t['style']=clean_css(t['style'] or '',rewrite)
        if t.name=='style':t.string=clean_css(t.get_text(),rewrite)
    if not soup.html:
        html=soup.new_tag('html');nodes=list(soup.contents)
        for t in nodes:html.append(t.extract())
        soup.append(html)
    if not soup.head:
        head=soup.new_tag('head');soup.html.insert(0,head)
    if not soup.body:
        body=soup.new_tag('body')
        for t in list(soup.html.contents):
            if t is not soup.head:body.append(t.extract())
        soup.html.append(body)
    meta=soup.new_tag('meta',charset='utf-8');soup.head.insert(0,meta)
    meta=soup.new_tag('meta');meta['http-equiv']='Content-Security-Policy';meta['content']=CSP;soup.head.insert(1,meta)
    footer=soup.new_tag('footer');footer['data-archive-credit']='true';footer.string='Первоисточник: '+rec['actual']+' · архивная дата: '+rec['timestamp']+' · локальный исходник, не перевод.'
    soup.body.append(footer)
    return str(soup),enc
def clean_site(folder,shared=None,shared_pages=None):
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));records=m['records']
    out=folder/'clean'
    # Never remove the previous clean directory before a replacement is ready.
    # Windows Explorer, antivirus, or an open browser may lock directories.
    tmp=Path(tempfile.mkdtemp(prefix='clean-stage-',dir=folder))
    (tmp/'assets').mkdir()
    (tmp/'assets/missing.svg').write_text(PLACEHOLDER,encoding='utf-8')
    results=[]
    for url,rec in records.items():
        if rec.get('status')!='downloaded' or not rec.get('clean') or rec.get('parseError'):continue
        raw=safe_file(folder,rec['raw']).read_bytes()
        if digest(raw)!=rec['sha256']:raise ValueError('raw hash mismatch: '+url)
        dest=safe_file(tmp,rec['clean']);dest.parent.mkdir(parents=True,exist_ok=True);missing=set();reused=set();linked_pages=set();stylesheet_bindings=[];navigation_bindings=[];gallery_bindings=[];popup_bindings=[]
        if rec['format']=='html':
            text,enc=clean_html(raw,rec,records,missing,shared,reused,shared_pages,linked_pages,stylesheet_bindings,navigation_bindings,gallery_bindings,popup_bindings);dest.write_text(text,encoding='utf-8')
        elif rec['format']=='css':
            text,enc=decode(raw,rec.get('charset'));dest.write_text(clean_css(text,rewriter(records,rec,missing,shared,reused)),encoding='utf-8')
        else:dest.write_bytes(raw)
        results.append({'url':url,'path':rec['clean'],'sha256':digest(dest.read_bytes()),'unresolvedLinks':sorted(missing),'sharedStaticLinks':sorted(reused),'sharedPageLinks':sorted(linked_pages)})
        if stylesheet_bindings:results[-1]['reviewedStylesheetBindings']=stylesheet_bindings
        if navigation_bindings:results[-1]['navigationFallbacks']=navigation_bindings
        if gallery_bindings:results[-1]['staticGalleryLinks']=gallery_bindings
        if popup_bindings:results[-1]['staticPopupLinks']=popup_bindings
    (tmp/'clean-manifest.json').write_text(json.dumps({'version':1,'status':'cleaned-not-translated','files':results},ensure_ascii=False,indent=2),encoding='utf-8')
    # Keep translation packets independent of directory swaps. If an old
    # clean directory is locked, use the completed staging directory directly.
    # ZIP packaging maps it back to the canonical clean/ path.
    selected=tmp
    if not out.exists():
        for attempt in range(3):
            try:
                tmp.rename(out);selected=out;break
            except PermissionError:
                time.sleep(0.3*(attempt+1))
    else:
        # Update existing clean without renaming/deleting its directory.
        # Manifest is written last; a partially locked update is never selected.
        try:
            files=sorted(p for p in tmp.rglob('*') if p.is_file() and p.name!='clean-manifest.json')
            files.append(tmp/'clean-manifest.json')
            for src in files:
                dest=out/src.relative_to(tmp);dest.parent.mkdir(parents=True,exist_ok=True)
                for attempt in range(3):
                    try:
                        if dest.is_file() and digest(src.read_bytes())==digest(dest.read_bytes()):break
                        shutil.copyfile(src,dest);break
                    except PermissionError:
                        if attempt==2:raise
                        time.sleep(0.3*(attempt+1))
            selected=out
            try:shutil.rmtree(tmp)
            except OSError:pass
        except OSError as e:
            print(folder.name,'clean directory locked; complete alternate output retained:',tmp.name,str(e),flush=True)
    print(folder.name,'cleaned',len(results),'files; not translated')
    return selected
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',nargs='?',default='raw_import');a=p.parse_args()
    root=Path(a.folder).resolve()
    folders=[root] if (root/'manifest.json').is_file() else sorted(x.parent for x in root.glob('*/manifest.json'))
    if not folders:raise SystemExit('No import manifest found')
    failed=0
    for folder in folders:
        try:clean_site(folder)
        except Exception as e:
            failed+=1;print(folder.name,'cleanup failed; raw files preserved:',e,flush=True)
    if failed:print('Partial cleanup:',failed,'site(s) require review')
if __name__=='__main__':main()
