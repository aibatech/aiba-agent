"""Build existing source distribution and native installer payloads.

Never publishes, generates a publisher identity, or reads owner runtime data.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from updates.manager import VERSION_RE
from updates.publisher import canonical_manifest,verify_manifest


def run(*args,**kwargs):return subprocess.run(args,check=True,**kwargs)


def require_ci_evidence(records, *, full_gate=False):
    """Focused diagnostic runs never substitute for full production CI."""
    if not isinstance(records,list) or any(not isinstance(row,dict) for row in records):
        raise ValueError('Invalid CI evidence')
    if not any(row.get('conclusion')=='success' and
               (not full_gate or row.get('displayTitle')=='Production Gate') for row in records):
        raise ValueError('Passing full CI evidence required' if full_gate else 'Passing CI evidence required')


def version():
    value=(ROOT/'VERSION').read_text().strip()
    if not VERSION_RE.fullmatch(value):raise ValueError('Invalid release version')
    return value


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while chunk:=stream.read(1024*1024):h.update(chunk)
    return h.hexdigest()


def source(output):
    output.mkdir(parents=True,exist_ok=True)
    archive=output/f'aiba-agent-{version()}-source.zip'
    # Only the committed tree, never .env, profiles, venvs or untracked files.
    run('git','-C',str(ROOT),'archive','--format=zip','--prefix=aiba-agent/','--output',str(archive),'HEAD')
    publishers=os.getenv('AIBA_UPDATE_PUBLISHERS_JSON','').strip()
    if publishers:
        keys=json.loads(publishers)
        if not isinstance(keys,dict) or not keys or len(keys)>32:raise ValueError('Bounded publisher public-key map required')
        for key,value in keys.items():
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',key) or len(base64.b64decode(value,validate=True))!=32:raise ValueError('Invalid publisher public key')
        with zipfile.ZipFile(archive,'a') as z:
            name='aiba-agent/config/update_publishers.json'
            if name in z.namelist():raise ValueError('Publisher trust already committed; do not overwrite it')
            z.writestr(name,json.dumps(keys,sort_keys=True)+'\n')
    try:
        with tempfile.TemporaryDirectory(prefix='aiba-source-check-') as tmp:payload(archive,Path(tmp))
    except Exception:
        archive.unlink(missing_ok=True)
        raise
    return archive


def payload(archive,destination):
    # Reuse the updater's member/path/size validation on the build input.
    from updates.manager import UpdateManager
    UpdateManager._validate_archive(archive)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir():continue
            parts=Path(info.filename).parts
            if not parts or parts[0]!='aiba-agent':raise ValueError('Release payload prefix mismatch')
            relative=Path(*parts[1:])
            if not relative.parts or relative.parts[0] in {'.env','agent_system','.git','.venv'}:raise ValueError('Private data in release payload')
            target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(info));target.chmod(0o755 if info.external_attr>>16&0o111 else 0o644)
    if (destination/'VERSION').read_text().strip()!=version():raise ValueError('Package source/version mismatch')


def native(archive,output,platform,signed=False):
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aiba-package-') as tmp:
        stage=Path(tmp)/'payload';payload(archive,stage)
        if platform=='windows':
            compiler=os.getenv('ISCC') or shutil.which('ISCC.exe') or r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
            options=[]
            if signed:
                helper=ROOT/'installers/windows/sign-file.ps1'
                options=['/DSignedBuild',f'/Sowner=powershell.exe -NoProfile -File $q{helper}$q $f']
            run(compiler,f'/DSourceDir={stage}',f'/DReleaseVersion={version()}',f'/O{output}',*options,str(ROOT/'installers/windows/package.iss'))
        else:
            component=Path(tmp)/'component.pkg'
            run('/usr/bin/pkgbuild','--root',str(stage),'--identifier','com.aibatech.agent','--version',version().split('-',1)[0].split('+',1)[0],
                '--install-location','/Applications/AIBA Agent','--scripts',str(ROOT/'installers/macos/package-scripts'),str(component))
            run('/usr/bin/productbuild','--distribution',str(ROOT/'installers/macos/distribution.xml'),
                '--resources',str(ROOT/'installers/macos/resources'),'--package-path',tmp,str(output/f'aiba-agent-{version()}-macos-unsigned.pkg'))


def manifest(archive,output,url,sign):
    from updates.manager import UpdateManager
    commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
    value={'version':version(),'url':url,'sha256':digest(archive),'commit':commit,
           'key_id':os.getenv('AIBA_RELEASE_KEY_ID','unconfigured')}
    UpdateManager._manifest(value)
    if sign:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        secret=os.getenv('AIBA_RELEASE_SIGNING_KEY','')
        if not secret:raise ValueError('Owner publisher signing identity is not provisioned')
        key=load_pem_private_key(secret.encode(),password=None)
        if not isinstance(key,Ed25519PrivateKey):raise ValueError('Ed25519 publisher key required')
        value['signature']=base64.b64encode(key.sign(canonical_manifest(value))).decode()
        # Ensure the signing key matches the public trust shipped in this source.
        with tempfile.TemporaryDirectory(prefix='aiba-trust-') as tmp:
            trust=Path(tmp)/'publishers.json'
            with zipfile.ZipFile(archive) as z:trust.write_bytes(z.read('aiba-agent/config/update_publishers.json'))
            verify_manifest(value,trust.resolve())
    output.write_text(json.dumps(value,indent=2)+'\n')


def inventory(directory):
    files=sorted(p for p in directory.iterdir() if p.is_file() and p.name not in {'SHA256SUMS','build-provenance.json'})
    records={p.name:digest(p) for p in files}
    signed=False
    if (directory/'update-manifest.json').is_file():
        value=json.loads((directory/'update-manifest.json').read_text())
        archives=list(directory.glob('*-source.zip'))
        if len(archives)!=1 or value.get('sha256')!=digest(archives[0]):raise ValueError('Signed source inventory mismatch')
        with tempfile.TemporaryDirectory(prefix='aiba-inventory-trust-') as tmp:
            trust=Path(tmp)/'publishers.json'
            with zipfile.ZipFile(archives[0]) as z:trust.write_bytes(z.read('aiba-agent/config/update_publishers.json'))
            verify_manifest(value,trust.resolve())
        signed=True
    # This is metadata, not a fabricated signature. Workflow OIDC attestation
    # independently binds final artifact digests to the actual build execution.
    record={'commit':subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
            'version':version(),'artifacts':records,'workflow_run':os.getenv('GITHUB_RUN_ID'),
            'repository':os.getenv('GITHUB_REPOSITORY'),'publisher_signed_manifest':signed}
    (directory/'build-provenance.json').write_text(json.dumps(record,indent=2)+'\n')
    records['build-provenance.json']=digest(directory/'build-provenance.json')
    (directory/'SHA256SUMS').write_text(''.join(f'{value}  {name}\n' for name,value in sorted(records.items())))


def smoke(directory):
    """Focused native first-install and non-destructive reinstall check in CI."""
    env={**os.environ,'AIBA_INSTALL_NO_LAUNCH':'true'}
    if sys.platform=='win32':
        files=list(directory.glob('*-windows-unsigned.exe'))
        if len(files)!=1:raise ValueError('One unsigned native installer required')
        with tempfile.TemporaryDirectory(prefix='aiba-native-') as tmp:
            root=Path(tmp)/'AIBA Native Smoke'
            command=[str(files[0]),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',f'/DIR={root}']
            run(*command)
            if not (root/'VERSION').is_file():raise ValueError('Native payload missing')
            run('powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(root/'installers/windows/install.ps1'),env=env)
            before=digest(root/'.env');second=subprocess.run(command,check=False)
            if second.returncode==0 or digest(root/'.env')!=before:raise ValueError('Existing installation was not preserved')
            policy=root/'config/permissions.json';policy_hash=digest(policy)
            run(str(root/'unins000.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
            if digest(root/'.env')!=before or digest(policy)!=policy_hash:raise ValueError('Uninstall removed owner credentials or policy')
            if subprocess.run(command,check=False).returncode==0:raise ValueError('Installer overwrote a retained profile after uninstall')
    elif sys.platform=='darwin':
        files=list(directory.glob('*-macos-unsigned.pkg'))
        if len(files)!=1:raise ValueError('One unsigned native package required')
        root=Path.home()/'Applications/AIBA Agent'
        if root.exists():raise ValueError('Native smoke requires a disposable clean home; never overwrite an existing installation')
        command=['/usr/sbin/installer','-pkg',str(files[0]),'-target','CurrentUserHomeDirectory']
        run(*command)
        if not (root/'VERSION').is_file():raise ValueError('Home-domain payload missing')
        run('bash',str(root/'installers/macos/install.sh'),env=env)
        before=digest(root/'.env');second=subprocess.run(command,check=False)
        if second.returncode==0 or digest(root/'.env')!=before:raise ValueError('Existing installation was not preserved')
    else:raise ValueError('Native smoke requires Windows or macOS')


def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='action',required=True)
    p=sub.add_parser('source');p.add_argument('--output',type=Path,required=True)
    p=sub.add_parser('native');p.add_argument('--archive',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--platform',choices=['windows','macos'],required=True);p.add_argument('--signed',action='store_true')
    p=sub.add_parser('manifest');p.add_argument('--archive',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--url',required=True);p.add_argument('--sign',action='store_true')
    p=sub.add_parser('inventory');p.add_argument('--directory',type=Path,required=True)
    p=sub.add_parser('smoke');p.add_argument('--directory',type=Path,required=True)
    args=parser.parse_args()
    if args.action=='source':source(args.output.resolve())
    elif args.action=='native':native(args.archive.resolve(),args.output.resolve(),args.platform,args.signed)
    elif args.action=='manifest':manifest(args.archive.resolve(),args.output.resolve(),args.url,args.sign)
    elif args.action=='inventory':inventory(args.directory.resolve())
    else:smoke(args.directory.resolve())


if __name__=='__main__':main()
