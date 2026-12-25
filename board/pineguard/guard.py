import sys
import json,os,time,shutil,threading,subprocess
from pathlib import Path
from collections import deque
from PIL import ImageDraw
from fall import Motion,angle,shape
from feed import packet
import review

ROOT=Path(__file__).resolve().parent
def model_file():
    for name in ('yolov8n_pose','yolo11n_pose'):
        for parent in (ROOT,Path('/root/models')):
            f=parent/(name+'.mud')
            if f.is_file(): return f

class Guard:
    def __init__(self,path):
        self.path=Path(path)
        self.latest=None
        self.origin="松果 CAM"
        self.events=[]
        try:
            records=json.loads(self.path.read_text())
            if isinstance(records,list): self.events=records[:50]
        except (OSError,ValueError): pass
        self.page='home'
        self.buttons=[]
        self.model=model_file().stem if model_file() else '缺少 Pose 模型'
        self.audio_tool='可用' if shutil.which('afplay' if sys.platform=='darwin' else 'aplay') else '缺少 aplay'
        self.key_state='已配置' if os.getenv('MODELBEST_API_KEY') or review.KEY.is_file() else '未配置'
        self.last_suspect=-100
        self.voice_result=None
        self.frame_time=0
        self.sample_time=0
        self.player=None
        self.sound_status=self.reason=self.error=''
        self.working=self.demo=self.silent=False
        self.shots=[]
        self.result=None
        self.frame=None
        self.camera_error=False
        self.points=None
        self.generation=0
        self.offset=0
        self.det=Motion()
        self.a=None
        self.count=0
        self.recovery=None
        self.rearmed=False
        self.buf=deque(maxlen=30)
        if self.events and self.events[0]['status']=='待确认':
            self.alarm(self.events[0]['reason'],restore=True)

    def save(self):
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.events,ensure_ascii=False))
            tmp.replace(self.path)
        except OSError: self.sound_status='记录写入失败，请检查存储'

    def hush(self):
        if self.player and self.player.poll() is None:
            self.player.terminate()
            try: self.player.wait(.3)
            except subprocess.TimeoutExpired: self.player.kill()
        self.player=None

    def speak(self,name):
        if self.page=="alarm" and name not in ("alarm","drill"):return
        self.hush()
        try:
            self.player=subprocess.Popen((['afplay'] if sys.platform=='darwin' else ['aplay','-q','-D','plughw:0,1'])+[str(ROOT/(name+'.wav'))])
            self.sound_status='正在播放' if name=='test' else ''
        except OSError: self.sound_status='语音不可用，请检查喇叭'

    def poll(self):
        if self.voice_result:
            name,self.voice_result=self.voice_result,None
            if self.page=='review': self.speak(name)
        if self.player and self.player.poll() is not None:
            if self.player.returncode: self.sound_status='播报失败，请检查音频'
            elif self.sound_status=='正在播放': self.sound_status='播放结束'
            self.player=None

    def alarm(self,reason,demo=False,restore=False):
        self.return_live=self.page=='live' or not demo
        if self.page=='alarm' and self.events and not demo and not restore:
            self.events[0]['status']='后续再报'
        self.recovery=None
        self.rearmed=False
        self.page='alarm'
        self.camera_error=False
        self.demo=demo
        self.reason=reason
        self.silent=False
        self.speak('drill' if demo else 'alarm')
        if demo or restore: return
        self.generation+=1
        self.result=None
        self.review_status='关键帧仅在本机内存中，尚未发送'
        self.shots=[]
        # Two seconds before suspect, onset, halfway, alarm.
        if self.buf:
            for target in (self.det.summary["start"],self.det.since,max(self.det.summary["peakAt"],self.det.since+.4),self.buf[-1][0]):
                f=min(self.buf,key=lambda v:abs(v[0]-target))
                if not self.shots or f[0]>self.shots[-1][0]: self.shots.append(f)
        self.events.insert(0,dict(id=os.urandom(10).hex(),at=time.strftime('%Y-%m-%d %H:%M:%S'),reason=reason,status='待确认'))
        del self.events[50:]
        self.latest=packet(self,self.origin)
        self.save()

    def preview(self,raw):
        points=self.points
        self.frame=raw.copy()
        if points:
            d=ImageDraw.Draw(self.frame)
            for j,(a,b) in enumerate([(5,6),(5,11),(6,12),(11,12),(5,7),(7,9),(6,8),(8,10),(11,13),(13,15),(12,14),(14,16)]):
                if points[a] and points[b]:
                    d.line((points[a],points[b]),fill='#78ff99' if j<4 else '#50dfff',width=4)
        self.frame_time=time.monotonic()

    def sample(self,t,raw,points,count):
        self.sample_time=t
        self.points=points
        self.count=count
        self.a=angle(points)
        self.preview(raw)
        if self.page=='alarm':
            if self.demo:return
            # Keep the alert latched until a tap. Resume detection only after
            # a continuous upright period, never from a single noisy pose.
            if not self.rearmed:
                q=shape(points)
                if not (count==1 and q and self.a is not None and self.a<25 and q[3]<.85):
                    self.recovery=None
                    return
                if self.recovery is None or t-self.recovery[1]>.65:
                    self.recovery=(t,t)
                self.recovery=(self.recovery[0],t)
                if t-self.recovery[0]<1-1e-6:return
                self.rearmed=True
                self.det=Motion()
                self.buf.clear()
        previous=self.det.state
        state=self.det.observe(t,points,count)
        if previous=='NORMAL' and state=='SUSPECT' and t-self.last_suspect>20:
            self.last_suspect=t
            self.speak('suspect')
        if not self.buf or t-self.buf[-1][0]>=.16 or state=='ALARM':
            self.buf.append((t,raw.resize((384,288))))
        if state=='ALARM':
            self.alarm(self.det.reason)
            self.buf.clear()

    def request(self):
        if self.working or not self.shots: return
        if self.key_state=='未配置':
            self.review_status='未配置 MAP 密钥，请查看安装说明'
            return
        generation=self.generation
        batch=list(self.shots)
        self.working=True
        self.review_status='分析中，请稍候…'
        def worker():
            try:
                result=review.analyze(batch)
                if self.generation==generation: self.result=result
            except Exception:
                if self.generation==generation: self.review_status='复盘失败，请检查网络、密钥或返回格式'
            finally:
                self.working=False
                if self.generation==generation:self.voice_result='done' if self.result else 'failed'
        threading.Thread(target=worker,daemon=True).start()

    def tap(self,x,y):
        for (l,u,r,b),act in self.buttons:
            if l<=x<=r and u<=y<=b:
                self.act(act)
                break

    def act(self,act):
        if self.page=='alarm':
            if act=='silence':
                self.hush()
                self.silent=True
            elif act=='clear':
                self.hush()
                if not self.demo:
                    self.events[0]['status']='已解除'
                    if self.latest: self.latest=dict(self.latest,status='已解除')
                    self.save()
                self.page='live' if self.return_live and not self.camera_error else 'home'
                if not self.rearmed or self.page=='home':
                    self.det=Motion()
                    self.buf.clear()
                self.rearmed=False
                self.recovery=None
                if self.page=='home': self.frame=self.points=self.a=None
                self.camera_error=False
                if not self.demo: self.speak('clear' if self.page=='live' else 'closed')
                self.demo=False
            return
        if act=='drill': self.alarm('模拟身体倾斜',True)
        elif act=='start':
            self.hush()
            self.det=Motion()
            self.page='live'
            self.speak('start')
        elif act=='listen': self.speak('test')
        elif act=='stop':
            self.buf.clear()
            self.points=self.a=None
            self.frame=None
            self.page='home'
            self.speak('stop')
        elif act=='next':
            if self.offset+5<len(self.events): self.offset+=5
        elif act=='prev': self.offset=max(0,self.offset-5)
        elif act=='forget':
            self.latest=None
            self.generation+=1
            self.shots=[]
            self.result=None
        elif act=='send':
            self.page='review'
            self.request()
        elif act=='consent' and self.working: return
        else:
            self.hush()
            self.offset=0
            self.page=act
            if act in ("review","history","check","help"):self.speak(act)
