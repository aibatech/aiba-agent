from __future__ import annotations
import hashlib,json,os,re,shutil,tempfile,threading,urllib.error,urllib.request,zipfile
from pathlib import Path
from urllib.parse import urlparse

class _HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlparse(newurl).scheme!='https':raise UpdateError('Update redirect must retain HTTPS')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _open(url,timeout):
    # GitHub asset redirects remain supported, but never downgrade to plaintext.
    return urllib.request.build_opener(_HTTPSRedirect()).open(url,timeout=timeout)

VERSION_RE=re.compile(r'^\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?$')
def version_tuple(value):
    if not isinstance(value,str) or not VERSION_RE.fullmatch(value):raise ValueError('Invalid semantic version')
    return tuple(int(x) for x in value.split('+',1)[0].split('-',1)[0].split('.'))

def version_key(value):
    core=version_tuple(value);release=value.split('+',1)[0]
    pre=release.split('-',1)[1] if '-' in release else None
    return core+(1 if pre is None else 0,tuple((0,int(p)) if p.isdigit() else (1,p) for p in pre.split('.')) if pre is not None else ())

class UpdateError(RuntimeError):pass
class UpdateFeedMissing(UpdateError):pass
class UpdateManager:
    # Source replacement retains the existing guarded extraction/recovery path.
    MAX_DOWNLOAD=512*1024*1024
    def __init__(self,root:Path,data_dir:Path,*,staging_dir:Path|None=None):
        self.root=root.resolve();self.data_dir=data_dir.resolve();self.dir=staging_dir.resolve() if staging_dir is not None else self.data_dir/'updates'
        self.dir.mkdir(parents=True,exist_ok=True)
        self.manifest_url=os.getenv('AIBA_UPDATE_MANIFEST_URL','').strip();self.state_path=self.dir/'state.json'
    @property
    def current_version(self):return (self.root/'VERSION').read_text().strip()
    def status(self):
        from security.private_file import read_private_text
        state={}
        if self.state_path.is_file():
            try:state=json.loads(read_private_text(self.state_path))
            except (ValueError,OSError):raise UpdateError('Update state needs owner recovery') from None
        return {'current_version':self.current_version,'configured':bool(self.manifest_url),**state}
    def _state(self,value):
        from security.private_file import write_private_text
        write_private_text(self.state_path,json.dumps(value,indent=2))
    def _publisher(self,manifest):
        from updates.publisher import verify_manifest
        try:return verify_manifest(manifest,self.root/'config/update_publishers.json')
        except ValueError as exc:raise UpdateError(str(exc)) from None
    @staticmethod
    def _manifest(manifest):
        if not isinstance(manifest,dict):raise UpdateError('Invalid update manifest')
        if not isinstance(manifest.get('version'),str) or not VERSION_RE.fullmatch(manifest['version']):raise UpdateError('Update manifest version is invalid')
        if not isinstance(manifest.get('sha256'),str) or not re.fullmatch(r'[A-Fa-f0-9]{64}',manifest['sha256']):raise UpdateError('Update checksum is invalid')
        url=manifest.get('url');parsed=urlparse(url) if isinstance(url,str) else None
        if parsed is None or parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise UpdateError('Credential-free HTTPS update archive required')
        return dict(manifest)
    @staticmethod
    def _digest(path):
        from tools.workspace_io import binary_reader
        digest=hashlib.sha256()
        with binary_reader(path) as source:
            while chunk:=source.read(1024*1024):digest.update(chunk)
        return digest.hexdigest()
    def check(self,*,persist=True):
        if not self.manifest_url:return {'available':False,'reason':'AIBA_UPDATE_MANIFEST_URL is not configured','current_version':self.current_version}
        parsed=urlparse(self.manifest_url)
        if parsed.scheme!='https' or parsed.username or parsed.password:raise UpdateError('Update manifest must use credential-free HTTPS')
        try:
            with _open(self.manifest_url,timeout=20) as r:
                raw=r.read(1024*1024+1)
                if len(raw)>1024*1024:raise UpdateError('Update manifest exceeds size limit')
                manifest=self._manifest(json.loads(raw))
                self._publisher(manifest)
        except UpdateError:raise
        except urllib.error.HTTPError as exc:
            if exc.code==404:raise UpdateFeedMissing('No update manifest at the configured release endpoint') from None
            raise UpdateError(f'Update feed returned HTTP {exc.code}') from None
        except Exception as exc:raise UpdateError(f'Update check failed: {type(exc).__name__}') from None
        available=version_key(manifest['version'])>version_key(self.current_version)
        state={'available':available,'latest_version':manifest['version'],'manifest':manifest if available else None}
        if persist:self._state(state)
        return {'current_version':self.current_version,**state}
    def stage(self,manifest=None):
        from tools.workspace_io import atomic_write
        manifest=manifest or self.check().get('manifest')
        if not manifest:return {'staged':False,'reason':'No update is available'}
        manifest=self._manifest(manifest)
        self._publisher(manifest)
        target=self.dir/f"aiba-{manifest['version']}.zip";digest=hashlib.sha256()
        def download(output):
            total=0
            with _open(manifest['url'],timeout=120) as response:
                while chunk:=response.read(1024*1024):
                    total+=len(chunk)
                    if total>self.MAX_DOWNLOAD:raise UpdateError('Update download exceeds size limit')
                    digest.update(chunk);output.write(chunk)
            if digest.hexdigest().lower()!=manifest['sha256'].lower():raise UpdateError('Update checksum verification failed')
        try:atomic_write(target,download)
        except UpdateError:raise
        except Exception as exc:raise UpdateError(f'Update download failed: {type(exc).__name__}') from None
        self._validate_archive(target)
        state={'available':True,'latest_version':manifest['version'],'staged_version':manifest['version'],'staged_path':str(target),'sha256':digest.hexdigest(),'publisher_manifest':manifest}
        self._state(state);return {'staged':True,**state}
    @staticmethod
    def _validate_archive(path):
        from pathlib import PurePosixPath
        from tools.workspace_io import binary_reader
        with binary_reader(path) as source,zipfile.ZipFile(source) as archive:
            infos=archive.infolist()
            if len(infos)>10000 or sum(i.file_size for i in infos)>2*1024*1024*1024:raise UpdateError('Update archive exceeds extraction limits')
            seen=set()
            for info in infos:
                name=info.orig_filename;p=PurePosixPath(name)
                if not name or '\\' in name or ':' in name or '\x00' in name or p.is_absolute() or '..' in p.parts:
                    raise UpdateError('Unsafe path in update archive')
                if name.casefold() in seen:raise UpdateError('Duplicate or ambiguous update path')
                seen.add(name.casefold())
                mode=(info.external_attr>>16)&0o170000
                if mode not in {0,0o100000,0o040000}:raise UpdateError('Links and special files are not permitted in updates')
                if info.file_size>256*1024*1024:raise UpdateError('Update member exceeds extraction limit')
            names=[i for i in infos if i.filename.endswith('/VERSION') or i.filename=='VERSION']
            if len(names)!=1 or names[0].is_dir():raise UpdateError('Update archive requires exactly one VERSION')
    def apply_staged(self,*,require_newer=False):
        from operations.maintenance import ProfileLeases
        state=self.status()
        if state.get('apply_failed'):raise UpdateError('Previous update failed; recover the retained code backup before starting AIBA')
        if not state.get('staged_path'):return {'applied':False,'reason':'No staged update'}
        with ProfileLeases(self.data_dir,self.root/'skills'):
            return self._apply_staged(require_newer=require_newer)
    def _apply_staged(self,*,require_newer=False):
        from security.policy import PolicyDecision
        from tools.sandbox import Sandbox
        from tools.workspace_io import binary_reader,atomic_write,tree_entries,unlink_identity
        from types import SimpleNamespace
        state=self.status()
        if state.get('apply_failed'):raise UpdateError('Previous update failed; recover the retained code backup before starting AIBA')
        if not state.get('staged_path'):return {'applied':False,'reason':'No staged update'}
        version=state.get('staged_version');digest=state.get('sha256')
        if not isinstance(version,str) or not VERSION_RE.fullmatch(version) or not isinstance(digest,str) or not re.fullmatch('[a-fA-F0-9]{64}',digest):raise UpdateError('Invalid staged update state')
        if require_newer and version_key(version)<=version_key(self.current_version):raise UpdateError('A chat update must be newer than the installed version')
        path=Path(state['staged_path'])
        expected=self.dir/f'aiba-{version}.zip'
        if path!=expected:raise UpdateError('Staged archive must be the recorded private update file')
        if not path.is_file():raise UpdateError('Recorded staged archive is missing; restage the update')
        manifest=self._manifest(state.get('publisher_manifest'))
        self._publisher(manifest)
        if manifest['version']!=version or manifest['sha256'].lower()!=digest.lower():raise UpdateError('Staged state does not match the publisher-signed release')
        if self._digest(path)!=digest.lower():raise UpdateError('Staged update changed after verification')
        self._validate_archive(path)
        backup=self.data_dir/'update-backups'/self.current_version
        # Keep runtime data, credentials and owner-authored authorization outside
        # the code replacement, including a custom data root inside the install.
        excluded={'.env','agent_system','.venv','.git','__pycache__'}
        protected={Path('config/permissions.json'),Path('config/mcp_servers.json'),Path('config/update_publishers.json')}
        def retained(relative):
            target=self.root/relative
            return relative.parts[0] in excluded or relative in protected or target==self.data_dir or self.data_dir in target.parents
        with tempfile.TemporaryDirectory(prefix='aiba-update-') as tmp:
            staging=Path(tmp).resolve();archive=staging/'payload.zip'
            with binary_reader(path) as archive_stream:
                atomic_write(archive,lambda output:shutil.copyfileobj(archive_stream,output))
            # Bind the exact bytes used for extraction, not a second mutable open.
            if self._digest(archive)!=digest.lower():raise UpdateError('Update archive changed while staging')
            policy=SimpleNamespace(check_path=lambda p:PolicyDecision(p.is_relative_to(staging)))
            extracted=Sandbox(staging,30,policy).extract_archive('payload.zip','extracted')
            if not extracted.ok:raise UpdateError('Unsafe or corrupt update archive')
            extracted_root=staging/'extracted';children=list(extracted_root.iterdir())
            source=children[0] if len(children)==1 and children[0].is_dir() else extracted_root
            if not (source/'VERSION').is_file() or (source/'VERSION').read_text().strip()!=version:raise UpdateError('Staged update version does not match manifest')
            files=[p.relative_to(source) for p,is_dir in tree_entries(source) if not is_dir and not retained(p.relative_to(source))]
            if Path('VERSION') not in files:raise UpdateError('Installation and runtime data roots overlap; use an offline owner-reviewed upgrade')
            files.sort(key=lambda p:(p==Path('VERSION'),str(p)))  # Commit version last.
            # Preserve the existing complete code-backup contract, not just the
            # files changed by this release. Never include private runtime roots.
            from operations.maintenance import LOCK_NAME
            skips={self.root/name for name in excluded}|{self.root/p for p in protected}|{self.root/'skills'/LOCK_NAME}
            if self.data_dir.is_relative_to(self.root):skips.add(self.data_dir)
            for old,is_dir in tree_entries(self.root,excluded=skips):
                if not is_dir:
                    with binary_reader(old) as current:
                        atomic_write(backup/old.relative_to(self.root),lambda output:shutil.copyfileobj(current,output))
            originals={};modes={}
            for relative in files:
                target=self.root/relative
                try:
                    with binary_reader(target) as current:
                        modes[relative]=os.fstat(current.fileno()).st_mode&0o777
                        destination=backup/relative
                        atomic_write(destination,lambda output:shutil.copyfileobj(current,output))
                    originals[relative]=destination
                except FileNotFoundError:originals[relative]=None
            written=[]
            try:
                for relative in files:
                    with binary_reader(source/relative) as current:
                        def copy(output):
                            shutil.copyfileobj(current,output)
                            if os.name!='nt' and relative in modes:os.fchmod(output.fileno(),modes[relative])
                        identity=atomic_write(self.root/relative,copy)
                    written.append((relative,identity))
            except Exception as exc:
                rollback=True
                for relative,identity in reversed(written):
                    try:
                        old=originals[relative]
                        if old is None:unlink_identity(self.root/relative,identity)
                        else:
                            with binary_reader(old) as current:
                                def restore(output):
                                    shutil.copyfileobj(current,output)
                                    if os.name!='nt':os.fchmod(output.fileno(),modes[relative])
                                atomic_write(self.root/relative,restore)
                    except OSError:rollback=False
                self._state({**state,'apply_failed':True,'rollback_complete':rollback,'backup':str(backup)})
                raise UpdateError('Update failed; restored written code where possible. Owner recovery of retained backup is required before restart') from None
        path.unlink(missing_ok=True);self._state({'available':False,'last_applied_version':version})
        return {'applied':True,'version':version,'backup':str(backup)}

class UpdateChecker:
    def __init__(self,manager:UpdateManager,interval_seconds=None,on_available=None):
        self.manager=manager;self.interval=int(interval_seconds or os.getenv('AIBA_UPDATE_INTERVAL_SECONDS','86400'));self.stop_event=threading.Event();self.thread=None;self.last_error=None;self.on_available=on_available;self._announced_version=None
    def run_once(self):
        try:
            result=self.manager.check()
            if result.get('available'):
                version=result.get('latest_version')
                # Prompt-first is the safe default. Operators can explicitly opt
                # back into unattended staging with AIBA_AUTO_UPDATE=true.
                if os.getenv('AIBA_AUTO_UPDATE','false').lower() in {'1','true','yes','on'}:
                    result=self.manager.stage(result['manifest'])
                elif self.on_available is not None and version != self._announced_version:
                    self.on_available(result);self._announced_version=version
            self.last_error=None;return result
        except Exception:
            self.last_error='Update check or staging failed. Check the configured release, network and private update files; recover any retained backup before restart.'
            return {'error':self.last_error}
    def start(self):
        if not self.manager.manifest_url:return self
        def loop():
            while not self.stop_event.is_set():self.run_once();self.stop_event.wait(self.interval)
        self.thread=threading.Thread(target=loop,daemon=True,name='aiba-updater');self.thread.start();return self
    def stop(self):self.stop_event.set();self.thread and self.thread.join(timeout=3)
