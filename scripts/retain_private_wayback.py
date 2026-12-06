"""Persist a complete source ZIP only to an explicitly verified PRIVATE repository."""
import argparse,json,os,re,subprocess,tempfile,shutil
from pathlib import Path
def run(*args,cwd=None,capture=False,env=None):
    return subprocess.run(args,cwd=cwd,check=True,text=True,capture_output=capture,env=env)
def private_repo(repo):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):raise ValueError('invalid private repository name')
    data=json.loads(run('gh','repo','view',repo,'--json','nameWithOwner,visibility',capture=True).stdout)
    if data['nameWithOwner'].casefold()!=repo.casefold() or data['visibility']!='PRIVATE':raise ValueError('destination is not verified private')
def mark_retained(state,report,run_id):
    s=json.loads(state.read_text(encoding='utf-8'));p=json.loads(report.read_text(encoding='utf-8'))
    hashes={(r['url'],r['sha256']) for r in p.get('captures',[])}
    official_only=p.get('activeScopePolicy')=='official-site-first'
    captures={(r['url'],r['sha256'],r.get('capture')) for r in p.get('captures',[])}
    for q in s['queue'].values():
        # A shared asset or identical bytes in an older version must not rewrite
        # deferred fan state or the retention provenance of another capture.
        if official_only and (q.get('scope')!='pandorasaga.com/' or
                (q['url'],q.get('sha256'),q.get('capture',q.get('stamp'))) not in captures):continue
        if (q['url'],q.get('sha256')) in hashes and q['status']=='accepted':q.update(retained=True,retainedRun=run_id)
    tmp=state.with_suffix('.tmp');tmp.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(state)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('package','state','report'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--repo');p.add_argument('--run-id',required=True);a=p.parse_args()
    if not a.package.is_file():print('No private source package this run');return
    if not re.fullmatch(r'\d+',a.run_id):raise ValueError('invalid run id')
    if a.package.stat().st_size>90*1024*1024:raise ValueError('package exceeds Git limit; use smaller batches')
    if a.repo:
        private_repo(a.repo)
        env=dict(os.environ);env['GIT_CONFIG_COUNT']='1';env['GIT_CONFIG_KEY_0']='credential.helper';env['GIT_CONFIG_VALUE_0']='!gh auth git-credential'
        with tempfile.TemporaryDirectory(prefix='private-wayback-') as d:
            folder=Path(d);run('git','init','-b','raw-wayback-dump',cwd=folder,env=env)
            run('git','remote','add','origin','https://github.com/'+a.repo+'.git',cwd=folder,env=env)
            refs=run('git','ls-remote','--heads','origin','raw-wayback-dump',cwd=folder,capture=True,env=env)
            if refs.stdout.strip():
                run('git','fetch','--depth=1','origin','raw-wayback-dump',cwd=folder,env=env)
                run('git','checkout','-B','raw-wayback-dump','FETCH_HEAD',cwd=folder,env=env)
            dest=folder/'imports'/('run-'+a.run_id+'.zip');dest.parent.mkdir(exist_ok=True)
            if dest.exists():raise ValueError('duplicate run package; refusing overwrite')
            shutil.copyfile(a.package,dest)
            run('git','add','--',str(dest.relative_to(folder)),cwd=folder,env=env)
            run('git','-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-m','Private archive run '+a.run_id,cwd=folder,env=env)
            private_repo(a.repo)
            run('git','push','origin','HEAD:refs/heads/raw-wayback-dump',cwd=folder,env=env)
    mark_retained(a.state,a.report,a.run_id)
    print('Private retention confirmed for run',a.run_id)
if __name__=='__main__':main()
