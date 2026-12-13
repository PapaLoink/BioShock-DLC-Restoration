"""Build and install the DLC restoration from user-supplied files; Windows only."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
WORK=ROOT/'work'
TOOLS=ROOT/'tools'
ROOMS=('Decoy','Electric','Combat')
MAPS=('museum',)+tuple('ChallengeRoom'+r for r in ROOMS)
CONFIG='Content/ConfigINI.IBF'
MENU='Content/FlashMovies/pausePC.swf'
STOCK={
 'Builds/Release/Bioshock.exe':'f8d7217a5a9ecd2076f395e141a4029bdc6a141fcc05accd3eb972c9732d0bb0',
 'Content/BulkContent/Catalog.bdc':'b8b48b798240716bbae2a3e4f614279cc775f5772b20af7a3f9e4b45972d16f7',
 'Content/BulkContent/DynamicBulkFileTextures.blk':'8834f844f129795b4e3b5f8299dcd438ea3b2390e8772cbb9a7c9b929638bf6e',
 MENU:'094ec86342ec0f4b58a2de3bbc61a3b146b37d928a786a4f054e207b6a5bd87b',
 CONFIG:'ece9e49f1d10eca837e6913d7be76d2fdbd8e006601b7047cc237e995bf3905e',
}
CHANGED=tuple(k for k in STOCK if not k.endswith('.exe'))
NEW=tuple('Content/Maps/'+m+s for m in MAPS for s in ('.bsm','_int.bsm'))+tuple(
 'Content/BulkContent/'+('Museum' if m=='museum' else m)+'Level.blk' for m in MAPS)
FILES=CHANGED+NEW
STATE='BioShockDLC-Restoration-backup'

def check(ok,message):
    if not ok:raise RuntimeError(message)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require_stopped():
    if os.name=='nt':
        result=subprocess.run(['tasklist','/FI','IMAGENAME eq Bioshock.exe','/FO','CSV','/NH'],capture_output=True,text=True,check=True)
        check('bioshock.exe' not in result.stdout.lower(),'Close BioShock before changing its files.')

def find_game():
    candidates=[]
    if os.name=='nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam') as k:
                candidates.append(Path(winreg.QueryValueEx(k,'SteamPath')[0]))
        except OSError:pass
    candidates.append(Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Steam')
    for steam in candidates:
        libraries=[steam]
        vdf=steam/'steamapps/libraryfolders.vdf'
        if vdf.exists():
            libraries += [Path(x.replace('\\\\','\\')) for x in re.findall(r'"path"\s*"([^"]+)"',vdf.read_text(encoding='utf-8',errors='replace'))]
        for lib in libraries:
            game=lib/'steamapps/common/Bioshock'
            if (game/'Builds/Release/Bioshock.exe').is_file():return game
    return None

def choose_game(value):
    game=Path(value).expanduser().resolve() if value else find_game()
    if game is None:
        from tkinter import Tk,filedialog
        root=Tk();root.withdraw()
        try:choice=filedialog.askdirectory(title='Select original BioShock Steam game folder')
        finally:root.destroy()
        check(choice,'No game folder selected.');game=Path(choice).resolve()
    check((game/'Builds/Release/Bioshock.exe').is_file(),'Select the original 2007 BioShock folder, not Remastered.')
    return game

def choose_dlc(value):
    if value:return Path(value).expanduser().resolve()
    from tkinter import Tk,filedialog
    root=Tk();root.withdraw()
    try:choice=filedialog.askopenfilename(title='Select your Xbox 360 Ultimate Rapture Edition DLC PIRS package',filetypes=[('All files','*')])
    finally:root.destroy()
    check(choice,'No DLC package selected.')
    return Path(choice).resolve()

def preflight(game,building=True,menu=True):
    require_stopped()
    check(not (game/STATE).exists(),'Existing restoration backup found. Uninstall it first, or recover an interrupted installation.')
    for rel,h in STOCK.items():
        if rel==MENU and not menu:continue
        p=game/rel
        check(p.is_file() and digest(p)==h,'Unsupported or modified PC file: '+rel+'; clean original Steam build required.')
    for rel in NEW:check(not (game/rel).exists(),'Refusing to overwrite existing '+rel)
    if building:
        check(shutil.which('ffmpeg'),'FFmpeg not found. Install using winget install --id Gyan.FFmpeg -e, then reopen the installer.')
        result=subprocess.run(['ffmpeg','-hide_banner','-decoders'],capture_output=True,text=True,check=True)
        check('xma2' in result.stdout,'FFmpeg requires XMA2 decoder support.')
        result=subprocess.run(['ffmpeg','-hide_banner','-encoders'],capture_output=True,text=True,check=True)
        check('libmp3lame' in result.stdout,'FFmpeg requires libmp3lame.')
        check(shutil.disk_usage(ROOT).free>=10*1024**3,'Allow at least 10 GiB free disk space for a fresh build.')
    check(shutil.disk_usage(game).free>=3*1024**3,'Allow at least 3 GiB on the game drive for installation and backup.')

def invoke(script,*args,output=None):
    cmd=[sys.executable,str(TOOLS/script),*map(str,args)]
    print('  '+script+' '+(' '.join(map(str,args)) if script=='challenge_build.py' else ''),flush=True)
    if output is None:subprocess.run(cmd,cwd=WORK,check=True)
    else:
        with output.open('w',encoding='utf-8') as f:subprocess.run(cmd,cwd=WORK,stdout=f,check=True)

def prepare_input(source):
    dest=WORK/'xbox_ure'
    check(not dest.exists(),'Input workspace already exists. Use --resume only with the same source and game.')
    if source.is_dir():
        check((source/'URE_DLC.ini').is_file(),'Select the extracted URE root.')
        shutil.copytree(source,dest)
    else:
        check(source.is_file(),'DLC input does not exist.')
        invoke('extract_ure.py',source)
    for m in MAPS:
        for s in ('.bsm','_int.bsm'):check((dest/'Maps'/(m+s)).is_file(),'DLC is missing '+m+s)
    check((dest/'BulkContent/Catalog.bdc').is_file(),'DLC bulk catalog missing.')

def fingerprint(source):
    if source.is_file():return digest(source)
    check(source.is_dir(),'Invalid DLC source')
    return {p.relative_to(source).as_posix():digest(p) for p in sorted(source.rglob('*')) if p.is_file()}

def build(game,source,resume=False,menu=True):
    WORK.mkdir(exist_ok=True)
    (WORK/'intermediate/museum').mkdir(parents=True,exist_ok=True)
    for r in ROOMS:(WORK/'intermediate'/('ChallengeRoom'+r)).mkdir(parents=True,exist_ok=True)
    (WORK/'staging/Content/Maps').mkdir(parents=True,exist_ok=True)
    marker=WORK/'build_input.json'
    identity=dict(game=str(game),source=str(source),fingerprint=fingerprint(source),menu=menu)
    if resume:
        check(marker.is_file() and json.loads(marker.read_text())==identity,'Resume requires the exact same inputs.')
    else:
        check(not marker.exists() and not (WORK/'xbox_ure').exists(),'Existing work folder. Use --resume with same inputs or rename work before starting fresh.')
        prepare_input(source)
        marker.write_text(json.dumps(identity,indent=2),encoding='utf-8')
    # A failed retry must not leave an old build marked ready to install.
    (WORK/'build_manifest.json').unlink(missing_ok=True)
    # Re-run deterministic stages; audio cache is reused with per-clip hashes.
    invoke('compare_classes.py',game,output=WORK/'class_gaps.json')
    invoke('challenge_config.py',game/CONFIG,WORK/'xbox_ure/ConfigINI.IBF',WORK/'staging'/CONFIG)
    invoke('museum_bulk.py',game)
    invoke('museum_voice.py',game)
    invoke('actor_records.py',game)
    for script in ('museum_geometry.py','museum_properties.py','museum_classes.py','museum_sound.py',
                   'museum_texture.py','museum_level.py','museum_extras.py','museum_animation.py',
                   'museum_physics.py','museum_level_finish.py','museum_skeletal.py'):
        invoke(script,game)
    invoke('museum_build.py')
    invoke('challenge_voice.py',game)
    invoke('challenge_sound.py')
    invoke('challenge_levels.py',game)
    invoke('challenge_models.py',game)
    invoke('challenge_rooms.py','--textures')
    for room in ROOMS:
        invoke('challenge_build.py',room)
        name='ChallengeRoom'+room+'.bsm'
        shutil.copy2(WORK/'intermediate'/('ChallengeRoom'+room)/name,WORK/'staging/Content/Maps'/name)
    if menu:
        dest=WORK/'staging/Content/FlashMovies/pausePC.swf'
        invoke('dlc_menu.py',game/'Content/FlashMovies/pausePC.swf','--output',dest)
    selected=FILES if menu else tuple(k for k in FILES if k!=MENU)
    stage=WORK/'staging'
    manifest={rel:digest(stage/rel) for rel in selected}
    (WORK/'build_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest

def atomic_copy(src,dst,expected):
    check(src.is_file() and digest(src)==expected,'Source hash mismatch: '+str(src))
    dst.parent.mkdir(parents=True,exist_ok=True)
    tmp=dst.with_name(dst.name+'.dlc-tmp')
    check(not tmp.exists(),'Temporary file already exists: '+str(tmp))
    try:
        shutil.copyfile(src,tmp)
        check(digest(tmp)==expected,'Copy hash mismatch')
        os.replace(tmp,dst)
        check(digest(dst)==expected,'Destination hash mismatch')
    finally:
        if tmp.exists():tmp.unlink()

def write_state(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,indent=2),encoding='utf-8')
    os.replace(temp,path)

def install(game,stage,manifest):
    require_stopped()
    backup=game/STATE
    check(not backup.exists(),'Existing backup found.')
    check(set(manifest) in (set(FILES),set(FILES)-{MENU}),'Invalid install manifest. Rebuild with the current tools.')
    for rel,h in STOCK.items():
        if rel not in CHANGED or rel in manifest:
            check(digest(game/rel)==h,'Stock file changed: '+rel)
    for rel in NEW:check(not (game/rel).exists(),'Refusing overwrite: '+rel)
    for rel,h in manifest.items():check(digest(stage/rel)==h,'Build hash mismatch: '+rel)
    state=dict(status='prepared',files={rel:dict(original=STOCK.get(rel),installed=h) for rel,h in manifest.items()})
    preparing=Path(tempfile.mkdtemp(prefix=STATE+'-preparing-',dir=game))
    try:
        for rel in manifest:
            if rel in STOCK:atomic_copy(game/rel,preparing/rel,STOCK[rel])
        write_state(preparing/'manifest.json',state)
        # Publish a complete backup before touching any game files.
        preparing.rename(backup)
    finally:
        if preparing.exists():shutil.rmtree(preparing)
    try:
        # Add new assets first; publish the shared catalog last.
        ordered=sorted(manifest,key=lambda x:2 if x.endswith('Catalog.bdc') else 1 if x in CHANGED else 0)
        for rel in ordered:
            print('Installing '+rel,flush=True)
            atomic_copy(stage/rel,game/rel,manifest[rel])
        state['status']='installed'
        write_state(backup/'manifest.json',state)
    except BaseException:
        if (backup/'manifest.json').exists():
            print('Installation interrupted; attempting verified rollback.',flush=True)
            restore(game)
        raise

def restore(game):
    require_stopped()
    backup=game/STATE
    state=json.loads((backup/'manifest.json').read_text())
    rows=state['files']
    # Existing installations predate the quest configuration change.
    check(set(FILES)-{MENU,CONFIG} <= set(rows) <= set(FILES),'Invalid backup manifest')
    # Validate everything before changing any file. Interrupted transactions may
    # contain a mix of original, absent, and installed files.
    for rel,row in rows.items():
        orig=row['original'];current=game/rel
        check(orig==STOCK.get(rel),'Unexpected original digest')
        if orig:check(digest(backup/rel)==orig,'Backup corrupt: '+rel)
        if current.exists():
            check(digest(current) in (orig,row['installed']),'File changed outside installer: '+rel)
        else:check(orig is None,'Original file missing: '+rel)
    for rel,row in rows.items():
        current=game/rel;orig=row['original']
        if orig:atomic_copy(backup/rel,current,orig)
        elif current.exists():current.unlink()
    check(all(digest(game/rel)==row['original'] if row['original'] else not (game/rel).exists()
              for rel,row in rows.items()),'Restored file state mismatch')
    shutil.rmtree(backup)
    print('Original files restored and verified.')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game')
    ap.add_argument('--dlc',help='PIRS package file or extracted URE directory')
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--build-only',action='store_true')
    mode.add_argument('--install-built',action='store_true',help='Install a previously verified local build without rebuilding')
    mode.add_argument('--uninstall',action='store_true')
    ap.add_argument('--resume',action='store_true')
    ap.add_argument('--no-menu',action='store_true',help='Skip experimental menu patch; use direct map launch')
    args=ap.parse_args()
    game=choose_game(args.game)
    print('Original PC game: '+str(game))
    if args.uninstall:restore(game);return
    if args.install_built:
        identity=json.loads((WORK/'build_input.json').read_text())
        check(Path(identity['game']).resolve()==game.resolve(),'Build belongs to a different game folder.')
        manifest=json.loads((WORK/'build_manifest.json').read_text())
        preflight(game,building=False,menu=MENU in manifest)
    else:
        preflight(game,menu=not args.no_menu)
        source=choose_dlc(args.dlc)
        print('DLC input: '+str(source))
        manifest=build(game,source,args.resume,not args.no_menu)
    if args.build_only:
        print('Build verified. Game unchanged. Output: '+str(WORK/'staging'));return
    print('\nInstall the locally generated DLC into '+str(game)+'?')
    if input('Type INSTALL to confirm: ').strip()!='INSTALL':
        print('Cancelled. Build retained; rerun Install-Mod.bat --install-built.');return
    install(game,WORK/'staging',manifest)
    print('\nInstalled. Start BioShock normally through Steam. Remove any map-specific launch options.')
    print('If the experimental DLC menu fails, use museum.bsm -windowed -nointro -dx9 in Steam launch options.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('\nERROR: '+str(exc),file=sys.stderr)
        print('See the message above. No unverified build is installed.',file=sys.stderr)
        sys.exit(1)
