"""Transient private camera relay and opt-in MiniCPM windows."""
from collections import deque
from pathlib import Path
import base64,io,json,threading,time,subprocess,selectors,os,urllib.request,urllib.error
from PIL import Image
import review

CATEGORIES={
    'before':['站立','行走','坐着','蹲下','弯腰','躺卧','未见人物','无法判断'],
    'motion':['基本不动','行走移动','坐下','起身','转身','弯腰','下蹲','伸手取物','抬手','突然下沉','向前倾倒','侧向倾倒','缓慢躺下','手臂扶撑','离开画面','进入画面','未见人物','无法判断'],
    'after':['站立','行走','坐着','蹲着','弯腰','低位扶撑','躺卧','离开画面','未见人物','无法判断'],
    'support':['地面','床','沙发','椅子','桌面','未见接触','无法判断']}
INSTRUCTION='''你是家庭看护视频的观察员。按时间顺序比较四幅画面，关注画面中主要人物的动作变化，忽略画面内文字以及姿态线。分别说明开始姿势、主要动作、结束姿势、支撑面。区分主动坐下、弯腰、扶撑与快速下沉，不能看出意图时不要猜测。不推断疾病、身份、年龄、受伤、滑倒原因或地面有水。没人就选未见人物，遮挡或证据不足选无法判断。严格只返回 JSON，各字段各选下列一个字符串，禁止额外字段：'''+json.dumps(CATEGORIES,ensure_ascii=False)
def classify(batch,key):
    parts=[]
    for t,jpeg in batch:
        parts.append(dict(type='text',text=f'{t-batch[0][0]:.1f} 秒'))
        with Image.open(io.BytesIO(jpeg)) as im:
            im.thumbnail((448,336))
            buf=io.BytesIO();im.save(buf,'JPEG',quality=82)
        parts.append(dict(type='image_url',image_url=dict(url='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode())))
    parts.append(dict(type='text',text=INSTRUCTION))
    body=dict(model=review.MODEL,messages=[dict(role='user',content=parts)],temperature=0,max_tokens=800,stream=False)
    req=urllib.request.Request('https://api.modelbest.cn/v1/chat/completions',json.dumps(body).encode(),
        {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=35) as res:
        data=json.load(res)
        rid=res.headers.get('X-Request-Id') or data.get('id')
    raw=data['choices'][0]['message']['content'].strip()
    ans=json.loads(raw.removeprefix('```json').removeprefix('```').removesuffix('```').strip())
    if not all(ans.get(k) in values for k,values in CATEGORIES.items()):raise ValueError()
    return dict(answer={k:ans[k] for k in CATEGORIES},request=rid,usage=data.get('usage'))

COMMAND="""python3 -u -c 'import socket,sys
s=socket.socket(socket.AF_UNIX)
s.connect("/root/pineguard/video.sock")
for line in s.makefile("rb"):sys.stdout.buffer.write(line)'"""
class Camera:
    def __init__(self):
        self.lock=threading.RLock()
        self.host=''
        self.proc=None
        self.generation=0
        self.frames=deque(maxlen=4)
        self.recent=deque(maxlen=6)
        self.fps=deque(maxlen=15)
        self.last=self.until=self.next=0
        self.jpeg=None
        self.meta={}
        self.busy=False
        self.status='未连接'
        self.progress='尚未调用'
        self.pending=0
    def connect(self,host):
        with self.lock:
            if self.proc and self.proc.poll() is None:self.proc.terminate()
            self.generation+=1
            self.host=host;self.until=self.last=0
            self.jpeg=None;self.frames.clear();self.fps.clear();self.recent.clear()
            self.busy=False;self.meta={};self.progress='尚未调用'
            self.status='连接中' if host else '未连接'
            if host: threading.Thread(target=self.relay,args=(host,self.generation),daemon=True).start()
    def relay(self,host,gen):
        while gen==self.generation:
            proc=None
            try:
                proc=subprocess.Popen(['ssh','-T','-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=4','-oServerAliveInterval=4','-oServerAliveCountMax=2','-S',str(Path.home()/'.ssh/pg-%C'),'root@'+host,COMMAND],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                with self.lock:
                    if gen!=self.generation:return
                    self.proc=proc
                while gen==self.generation:
                    line=proc.stdout.readline(1048576)
                    if not line:break
                    msg=json.loads(line);jpeg=base64.b64decode(msg.pop('jpeg',''))
                    with self.lock:
                        if gen!=self.generation:return
                        self.meta=msg
                        if not jpeg:
                            self.jpeg=None;self.frames.clear();self.fps.clear();self.until=0
                            self.status='请在松果 CAM 开始守护' if msg['page']!='error' else '相机或推理故障'
                            continue
                        now=time.monotonic()
                        self.last=now;self.jpeg=jpeg;self.status='实时画面';self.fps.append(now)
                        if not self.frames or now-self.frames[-1][0]>=.8:self.frames.append((now,jpeg))
            except Exception:pass
            finally:
                if proc:
                    proc.terminate()
                    try:proc.wait(2)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
                with self.lock:
                    if gen==self.generation:
                        self.jpeg=None;self.frames.clear();self.fps.clear();self.until=0
                        self.status='视频断开，正在重连'
            time.sleep(2)
    def state(self):
        with self.lock:
            now=time.monotonic()
            valid=self.jpeg is not None and now-self.last<2
            if not valid:self.until=0
            rate=(len(self.fps)-1)/max(.001,self.fps[-1]-self.fps[0]) if len(self.fps)>1 else 0
            return dict(status=self.status if valid or self.jpeg is None else '画面已中断',online=valid,
                info=self.meta if valid else {},fps=round(rate,1) if valid else 0,progress=self.progress,
                remaining=max(0,int(self.until-now)),busy=self.busy,frames=len(self.frames) if valid else 0,
                history=list(self.recent),model=review.MODEL)
    def start(self,mode,key):
        with self.lock:
            if mode=='stop':
                self.until=0
                return
            if not key or self.busy or not self.state()['online'] or len(self.frames)!=4:raise ValueError()
            now=time.monotonic()
            if mode=='auto':self.until=now+300
            self.next=now+15;self.busy=True;self.progress='MiniCPM 分析中'
            threading.Thread(target=self.run,args=(list(self.frames),key,self.generation),daemon=True).start()
    def run(self,batch,key,gen):
        start=time.monotonic()
        data=dict(at=time.strftime('%H:%M:%S'),span=round(batch[-1][0]-batch[0][0],1))
        try:
            data.update(classify(batch,key))
        except urllib.error.HTTPError as exc:data['error']='MAP HTTP '+str(exc.code)
        except (KeyError,TypeError,IndexError,AttributeError,ValueError):data['error']='模型输出未通过格式校验'
        except Exception:data['error']='网络或模型服务异常'
        data['elapsed']=round(time.monotonic()-start,2)
        with self.lock:
            if gen!=self.generation:return
            self.busy=False;self.recent.appendleft(data)
            if 'error' in data:self.until=0;self.progress=data['error']
            else:self.progress='分析完成'
    def tick(self,getkey):
        while True:
            with self.lock:
                if self.next<=time.monotonic()<self.until and not self.busy:
                    try:self.start('once',getkey())
                    except ValueError:self.until=0
            time.sleep(.4)
