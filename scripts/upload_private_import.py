"""Optional upload to a separately verified PRIVATE GitHub repository. Never public."""
import argparse,json,subprocess,tempfile,shutil
from pathlib import Path
OWNER_REPO='bonaqu/Pandora-Saga-JP-Raw-Import'
BRANCH='raw-wayback-dump'
def run(*args,cwd=None,capture=False,check=True):
    return subprocess.run(args,cwd=cwd,check=check,text=True,capture_output=capture)
def verify(repo):
    p=run('gh','repo','view',repo,'--json','nameWithOwner,visibility',capture=True,check=False)
    if p.returncode:return False
    data=json.loads(p.stdout)
    if data['nameWithOwner'].casefold()!=repo.casefold() or data['visibility']!='PRIVATE':raise SystemExit('ABORT: repository is not verified private')
    return True
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('zip',type=Path);a=p.parse_args();source=a.zip.resolve()
    if not source.is_file() or source.suffix.lower()!='.zip' or source.stat().st_size>90*1024*1024:raise SystemExit('Choose a ZIP below 90 MiB; larger packages should be shared directly or split.')
    for exe in ('git','gh'):
        if not shutil.which(exe):raise SystemExit('Install Git and GitHub CLI; no upload performed.')
    run('gh','auth','status')
    username=run('gh','api','user','--jq','.login',capture=True).stdout.strip()
    if username.casefold()!=OWNER_REPO.split('/')[0].casefold():raise SystemExit('Wrong GitHub account; upload cancelled')
    print('Destination:',OWNER_REPO,'PRIVATE ONLY. Branch:',BRANCH,'File:',source.name)
    if input('Upload this package? Type YES: ').strip()!='YES':raise SystemExit('Cancelled')
    if not verify(OWNER_REPO):
        if input('Create a separate PRIVATE repository? Type YES: ').strip()!='YES':raise SystemExit('Cancelled')
        run('gh','repo','create',OWNER_REPO,'--private')
    if not verify(OWNER_REPO):raise SystemExit('Cannot verify repository privacy')
    run('gh','auth','setup-git')
    with tempfile.TemporaryDirectory(prefix='pandora-private-') as d:
        folder=Path(d)
        run('git','init','-b',BRANCH,cwd=folder)
        run('git','remote','add','origin','https://github.com/'+OWNER_REPO+'.git',cwd=folder)
        refs=run('git','ls-remote','--heads','origin',BRANCH,cwd=folder,capture=True)
        if refs.stdout.strip():
            run('git','fetch','origin',BRANCH,cwd=folder)
            run('git','checkout','-B',BRANCH,'FETCH_HEAD',cwd=folder)
        dest=folder/'imports'/source.name;dest.parent.mkdir(exist_ok=True)
        if dest.exists():raise SystemExit('Package already exists; no overwrite')
        shutil.copyfile(source,dest)
        run('git','add','--','imports/'+source.name,cwd=folder)
        run('git','-c','user.name='+username,'-c','user.email='+username+'@users.noreply.github.com','commit','-m','Add private local import '+source.name,cwd=folder)
        if not verify(OWNER_REPO):raise SystemExit('Privacy could not be verified immediately before push')
        run('git','push','origin',BRANCH,cwd=folder)
    print('Uploaded to https://github.com/'+OWNER_REPO+'/tree/'+BRANCH+'/imports')
if __name__=='__main__':main()
