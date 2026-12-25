"""Authenticated SSH or local user can fetch the latest in-memory event. No TCP listener."""
import io,base64,threading,socket,json,os,time
from pathlib import Path

def packet(g,origin,clock=None):
    item=g.events[0].copy()
    if not g.shots or g.det.since is None: return None
    zero=g.shots[0][0] if clock is None else clock
    def stamp(v): return round(v-zero,2)
    frames=[]
    for t,im in g.shots:
        buf=io.BytesIO()
        im.save(buf,'JPEG',quality=82)
        frames.append([stamp(t),base64.b64encode(buf.getvalue()).decode()])
    stats=dict(g.det.summary)
    for name in ('start','peakAt'):
        stats[name]=stamp(stats[name])
    item.update(origin=origin,frames=frames,metrics=stats,trigger=stamp(g.shots[-1][0]),
                suspect=stamp(g.det.since),trace=[[stamp(t),a,n] for t,a,n in g.det.trace if t>=zero-.01])
    return item

class Feed:
    def __init__(self,g,path):
        self.sock=socket.socket(socket.AF_UNIX)
        self.path=Path(path)
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.path.unlink(missing_ok=True)
        self.sock.bind(str(path))
        self.path.chmod(0o600)
        self.sock.listen(3)
        self.g=g
        threading.Thread(target=self.serve,daemon=True).start()
    def serve(self):
        while True:
            try: c,_=self.sock.accept()
            except OSError: return
            with c:
                try:
                    c.settimeout(2)
                    event=self.g.latest
                    c.sendall(json.dumps(dict(page=self.g.page,event=event),ensure_ascii=False).encode()+b'\n')
                except OSError: pass
    def close(self):
        self.sock.close()
        self.path.unlink(missing_ok=True)

class Stream(Feed):
    """Send only the newest frame on a private Unix socket while connected."""
    def serve(self):
        while True:
            try: c,_=self.sock.accept()
            except OSError:return
            with c:
                c.settimeout(2)
                last=0
                try:
                    while self.sock.fileno()!=-1:
                        g=self.g
                        stamp=g.frame_time
                        frame=g.frame
                        msg=dict(page=g.page,alarm=g.page=='alarm',demo=g.demo,
                                 state=g.det.state,count=g.count,angle=g.a,stamp=stamp,
                                 sample=g.sample_time,rearmed=g.rearmed,
                                 version='0.4.0')
                        if g.page in ('live','alarm') and frame is not None and time.monotonic()-stamp<2:
                            if stamp==last:
                                time.sleep(.02)
                                continue
                            last=stamp
                            buf=io.BytesIO()
                            frame.save(buf,'JPEG',quality=73)
                            msg['jpeg']=base64.b64encode(buf.getvalue()).decode()
                        c.sendall(json.dumps(msg).encode()+b'\n')
                        time.sleep(.09 if 'jpeg' in msg else .45)
                except OSError:pass
