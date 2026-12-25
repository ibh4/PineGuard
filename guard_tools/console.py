"""Loopback-only event desk. The CAM does not listen on the network."""
from pathlib import Path
import sys,os,json,threading,time,base64,subprocess,socket,re,webbrowser,urllib.request,urllib.error
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'board/pineguard'))
import review
from camera_link import Camera
cam=Camera()
SOCK=ROOT/'runs/fall/live.sock'
DEMO=ROOT/'runs/fall/dec24/events.json'
URL='http://127.0.0.1:8795'
lock=threading.RLock()
api_key=os.getenv('MODELBEST_API_KEY','')
events={e['id']:e for e in json.loads(DEMO.read_text())} if DEMO.exists() else {}
host=''
links={'Mac':'未连接','CAM':'未连接'}
number=0
policy=dict(review.OPTIONS)
policy['after']=['趴卧并用手支撑','平躺','侧卧','手臂撑起上身','仍在低位','已站起','无法判断']
policy['surface']=['床面','沙发','地板','地毯','无法判断']
prompt=review.PROMPT.split('仅返回JSON')[0]+'''after描述末帧姿态，surface为身体接触的支撑面。接触床面不等于跌倒，不推测意图。仅返回一个 JSON 对象，各字段严格选择下列枚举中的一个字符串：'''+json.dumps(policy,ensure_ascii=False)
def infer(e,key):
    content=[]
    for t,b in e['frames']:
        content.extend([dict(type='text',text=f'{t:.2f} 秒'),dict(type='image_url',image_url=dict(url='data:image/jpeg;base64,'+b))])
    content.append(dict(type='text',text=prompt))
    body=dict(model=review.MODEL,messages=[dict(role='user',content=content)],temperature=0,max_tokens=900,stream=False)
    start=time.monotonic()
    req=urllib.request.Request('https://api.modelbest.cn/v1/chat/completions',json.dumps(body).encode(),
        {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    info={}
    try:
        with urllib.request.urlopen(req,timeout=45) as r:
            resp=json.load(r)
            info.update(request=r.headers.get('X-Request-Id') or resp.get('id'),usage=resp.get('usage'))
        raw=resp['choices'][0]['message']['content'].strip()
        answer=json.loads(raw.removeprefix('```json').removesuffix('```').strip())
        if not isinstance(answer,dict) or not all(answer.get(k) in vs for k,vs in policy.items()):
            raise ValueError()
        info.update(stage='完成',answer={k:answer[k] for k in policy})
    except urllib.error.HTTPError as exc: info.update(stage='请求失败',error='MAP HTTP '+str(exc.code))
    except (ValueError,KeyError,IndexError,AttributeError,TypeError): info.update(stage='校验失败',error='未得到完整的结构化结果')
    except Exception: info.update(stage='请求失败',error='网络或服务连接异常')
    info['seconds']=round(time.monotonic()-start,2)
    with lock:e['ai']=info

def ingest(src,data):
    global number
    obj=json.loads(data)
    page=obj['page']
    item=obj.get('event')
    with lock:
        links[src]={'home':'已连接 · 待机','live':'正在监测','alarm':'报警界面','error':'检测故障'}.get(page,'已连接 · 未监测')
        if not item:return
        ident=item['id']
        if not re.fullmatch('[0-9a-f]{20}',ident): raise ValueError()
        if ident in events:
            events[ident]['status']=item['status']
            return
        if not 0<len(item['frames'])<=4:raise ValueError()
        for _,b in item['frames']:base64.b64decode(b,validate=True)
        number+=1
        item.pop('ai',None)
        item['seq']=number
        if src=='CAM':item['origin']='松果 CAM'
        events[ident]=item
        if len(events)>53:del events[next(k for k in events if events[k].get('seq'))]
def read_socket(path):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        s.connect(str(path))
        return s.makefile('rb').readline(1024*1024)
def poll(src):
    while True:
        target=host
        try:
            if src=='Mac':data=read_socket(SOCK)
            elif not target:
                links[src]='未连接'
                time.sleep(1)
                continue
            else:
                command="""python3 -c 'import socket,sys;s=socket.socket(socket.AF_UNIX);s.settimeout(2);s.connect("/root/pineguard/live.sock");sys.stdout.buffer.write(s.makefile("rb").readline(1048576))'"""
                data=subprocess.check_output(['ssh','-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=3','-oControlMaster=auto','-oControlPersist=30','-oControlPath='+str(Path.home()/'.ssh/pg-%C'),'root@'+target,command],stderr=subprocess.DEVNULL,timeout=6)
                if target!=host: continue
            ingest(src,data)
        except Exception:
            links[src]='连接失败 · 检查 SSH 与应用' if src=='CAM' else '未连接'
        time.sleep(1.5 if src=='CAM' else .8)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,obj,kind='application/json',code=200):
        b=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(b)))
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.headers.get('Host')!=URL[7:]:return self.send_error(403)
        if self.path=='/camera':return self.reply(cam.state())
        if self.path=='/camera.jpg':
            with cam.lock:
                jpeg=cam.jpeg if cam.state()['online'] else None
            if jpeg:return self.reply(jpeg,'image/jpeg')
            return self.reply({},code=503)
        if self.path=='/':return self.reply((HERE/'console.html').read_bytes(),'text/html;charset=utf-8')
        if self.path.startswith('/video/'):
            name=self.path[7:]
            if not re.fullmatch('fall_test_0[123]\\.mp4',name):return self.send_error(404)
            b=(ROOT/'松果守护/新版实测'/name).read_bytes()
            part=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            if not part:return self.reply(b,'video/mp4')
            start=int(part[1]);end=min(int(part[2] or len(b)-1),len(b)-1)
            if not 0<=start<=end:return self.send_error(416)
            self.send_response(206)
            self.send_header('Content-Range',f'bytes {start}-{end}/{len(b)}')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type','video/mp4')
            self.send_header('Content-Length',str(end-start+1))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(b[start:end+1]);return
        with lock:
            if self.path=='/state':
                items=[{k:v for k,v in e.items() if k not in ('frames','trace','trials')} for e in events.values()]
                return self.reply(dict(items=items,links=links,host=host,key=bool(api_key),model=review.MODEL,prompt=prompt))
            if self.path.startswith('/item/') and self.path[6:] in events:
                return self.reply(events[self.path[6:]])
        self.send_error(404)
    def do_POST(self):
        global host,api_key
        if self.headers.get('Origin')!=URL or self.headers.get('Host')!=URL[7:] or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<4096:raise ValueError()
            data=json.loads(self.rfile.read(length))
            with lock:
                if self.path=='/connect':
                    value=data['host'].strip()
                    if value and not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,100}',value):raise ValueError()
                    cam.connect(value)
                    host=value;links['CAM']='连接中' if host else '未连接'
                elif self.path=='/key':
                    value=data['value'].strip()
                    if value and not re.fullmatch('[!-~]{10,512}',value): raise ValueError()
                    cam.start('stop',None)
                    api_key=value
                elif self.path=='/behavior':
                    mode=data.get('mode')
                    if mode not in ('once','auto','stop') or (mode!='stop' and data.get('consent') is not True):raise ValueError()
                    cam.start(mode,api_key)
                elif self.path=='/analyze' and api_key and data.get('consent') is True:
                    e=events[data['id']]
                    if e.get('ai',{}).get('stage')=='分析中':raise ValueError()
                    e['ai']={'stage':'分析中'}
                    threading.Thread(target=infer,args=(e,api_key),daemon=True).start()
                else: raise ValueError()
        except Exception:return self.reply({'error':'请检查输入、密钥及授权'},code=400)
        self.reply({'ok':True})
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8795),Handler)
    host=os.getenv('PINEGUARD_HOST','')
    cam.connect(host)
    threading.Thread(target=cam.tick,args=(lambda:api_key,),daemon=True).start()
    for src in links:threading.Thread(target=poll,args=(src,),daemon=True).start()
    if '--no-open' not in sys.argv:webbrowser.open(URL)
    server.serve_forever()
