"""Compare explicit map Class imports against same-package class exports."""
from pathlib import Path
import sys,json
from pc_packages import inspect

def classes(root):
    result=set()
    for path in root.glob('*.U'):
        for name,_,cls,*_ in inspect(path,True)['export_table']:
            if cls==0:
                result.add((path.stem+'.'+name).casefold())
    return result

def compare(pc,xbox):
    native=classes(pc/'Builds/Release')
    supplied=classes(xbox)
    report={}
    for path in sorted((xbox/'Maps').glob('*.bsm')):
        if '_' in path.stem:
            continue
        imports=inspect(path,True)['import_table']
        refs={imports[-outer-1][3]+'.'+name for pkg,cls,outer,name,num in imports
              if cls=='Class' and outer<0 and imports[-outer-1][1]=='Package'}
        report[path.name]=dict(class_imports=len(refs),
            xbox_only=sorted(r for r in refs if r.casefold() in supplied-native),
            unresolved_both=sorted(r for r in refs if r.casefold() not in native|supplied))
    return report

if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1]),Path('xbox_ure')),indent=2))
