"""Small, Qt-independent desktop session and durable window preferences."""
import json
from pathlib import Path

KINDS=('chat','notes','versions','references')

def visible_geometry(rect,screens,minimum=(280,200)):
    """Clamp the whole restored window to the closest available monitor."""
    x,y,w,h=map(int,rect)
    sx,sy,sw,sh=min(screens,key=lambda s:max(s[0]-x,0,x-s[0]-s[2])**2+max(s[1]-y,0,y-s[1]-s[3])**2)
    w=min(max(w,minimum[0]),sw);h=min(max(h,minimum[1]),sh)
    return [min(max(x,sx),sx+sw-w),min(max(y,sy),sy+sh-h),w,h]

class DesktopState:
    def __init__(self,path):
        self.path=Path(path);self.project='';self.language='en';self.owner='';self.revision=0;self.windows={};self.observed={}
        try:
            saved=json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(saved,dict):return
            self.project=saved.get('project','') if isinstance(saved.get('project',''),str) else ''
            self.language='zh' if saved.get('language')=='zh' else 'en'
            for key,value in saved.get('windows',{}).items():
                if key not in (*KINDS,'dock') or not isinstance(value,dict):continue
                rect=value.get('geometry',[])
                if len(rect)==4 and all(type(n) is int and abs(n)<100000 for n in rect):
                    self.windows[key]={'geometry':rect,**{k:bool(value.get(k,False)) for k in ('pinned','folded','hidden','user_hidden')}}
        except (OSError,ValueError,TypeError,AttributeError):pass

    def snapshot(self):return {'project':self.project,'language':self.language,'owner':self.owner,'revision':self.revision}
    def acquire(self,window):
        if window not in KINDS or self.owner not in ('',window):return False
        self.owner=window;return True
    def release(self,window):
        if self.owner==window:self.owner='';self.revision+=1;return True
        return False
    def select(self,window,project):
        if self.owner not in ('',window):return False
        if not isinstance(project,str) or len(project)>80:return False
        self.project=project;self.save();return True
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temporary=self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'project':self.project,'language':self.language,'windows':self.windows},ensure_ascii=False,indent=2),encoding='utf-8')
        temporary.replace(self.path)
