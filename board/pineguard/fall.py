"""Single subject, monotonic seconds. Port of the supplied pose_server.py."""
from math import atan2,degrees,hypot

def joints(flat):
    if len(flat)!=34:
        raise ValueError('Expected COCO17 xy from MaixPy')
    return [(x,y) if x>=0 and y>=0 and (x or y) else None for x,y in zip(flat[::2],flat[1::2])]

def angle(points):
    def center(a,b):
        pairs=[points[i] for i in (a,b) if points[i] is not None]
        if pairs: return tuple(sum(z)/len(z) for z in zip(*pairs))
    if not points: return None
    s,h=center(5,6),center(11,12)
    if not s: return None
    h=h or points[0]
    if not h: return None
    x,y=s[0]-h[0],s[1]-h[1]
    return degrees(atan2(abs(x),abs(y))) if hypot(x,y)>=.001 else None

class Fall:
    def __init__(self):
        self.state='NORMAL'
        self.since=self.tilt=self.lost=self.up=None
        self.reason=''

    def step(self,t,a):
        if self.state=='ALARM': return self.state
        tilted=a is not None and a>40
        if self.state=='NORMAL':
            if not tilted: self.tilt=None
            elif self.tilt is None: self.tilt=t
            elif t-self.tilt>=.4:
                self.state='SUSPECT'
                self.since=t
        elif a is None:
            self.up=None
            if self.lost is None: self.lost=t
            elif t-self.lost>=1.2:
                self.state='ALARM'
                self.reason='倾斜后姿态丢失'
        else:
            self.lost=None
            if tilted:
                self.up=None
                if t-self.since>=4:
                    self.state='ALARM'
                    self.reason='身体持续倾斜'
            elif self.up is None: self.up=t
            elif t-self.up>=1: self.__init__()
        return self.state

from collections import deque

def shape(points):
    # All distances in pixels on the 640 x 480 preview.
    if not points: return None
    def mid(i):
        p=[v for v in points[i:i+2] if v]
        if p: return tuple(sum(z)/len(z) for z in zip(*p))
    s,h=mid(5),mid(11)
    if not s or not h: return None
    length=hypot(h[0]-s[0],h[1]-s[1])
    if length<20: return None
    # Ignore arms: stretching them cannot make a standing body look horizontal.
    core=[points[i] for i in (0,5,6,11,12,13,14,15,16) if points[i]]
    x,y=zip(*core)
    ratio=(max(x)-min(x))/max(1,max(y)-min(y))
    return s[1],h[1],length,ratio,(s[0]+h[0])/2

class Motion:
    """Time based single-person fall screen. No diagnosis or identity tracking."""
    def __init__(self):
        self.state='NORMAL'
        self.since=self.tilt=self.up=self.lost=None
        self.reason=''
        self.history=deque(maxlen=48)
        self.trace=deque(maxlen=120)
        self.anchor=None
        self.fast=False
        self.low=None
        self.hits=0
        self.last=None
        self.summary={}
        self.stable=None
        self.ambiguous=None
        self.last_low=None
        self.supported=False

    def observe(self,t,points,count):
        if self.state=='ALARM': return self.state
        a=angle(points)
        q=shape(points)
        if self.last is not None and t-self.last>1.1:
            self.__init__()
        self.last=t
        self.trace.append([round(t,3),None if a is None else round(a,1),count])
        # Avoid combining a standing person with a different horizontal person.
        if count>1 and self.state=='NORMAL':
            if self.ambiguous is None:self.ambiguous=t
            if t-self.ambiguous>=.45:self.history.clear()
            self.tilt=self.stable=None
            return self.state
        self.ambiguous=None
        if not q or a is None:
            self.tilt=self.up=None
            if self.last_low is None or t-self.last_low>.65:
                self.low=None
                self.hits=0
            if self.state=='SUSPECT':
                if self.lost is None: self.lost=t
                if t-self.lost>=1.2 and self.fast and not self.supported:
                    self.state='ALARM'
                    self.reason='快速下沉后姿态丢失'
                elif t-self.lost>=2: self.__init__()
            return self.state
        self.lost=None
        s,h,length,ratio,cx=q
        if self.state=='NORMAL':
            if a<25 and ratio<.85:
                self.history.append((t,s,h,length,cx))
            refs=[b for b in self.history if .25<=t-b[0]<=1.15 and abs(cx-b[4])<2.3*b[3] and .45<length/b[3]<2.3]
            ref=max(refs,key=lambda b:b[0]) if refs else None
            # Look back to the last *upright* baseline, before a crouch begins.
            fastrefs=[b for b in refs if (t-b[0])<=.95 and (s-b[1])/b[3]>=.78 and (h-b[2])/b[3]>=.24 and (s-b[1])/b[3]/(t-b[0])>=1.05]
            fast=a>=42 and ratio>=.85 and bool(fastrefs)
            # A high support can arrest the hips early. Require visible legs,
            # a broad, nearly horizontal pose and fast shoulder descent.
            if not fast and a>=55 and ratio>=1.45 and any(points[13:17]):
                fastrefs=[b for b in refs if t-b[0]<=1.05 and
                          (s-b[1])/b[3]>=.85 and (h-b[2])/b[3]>=.035 and
                          (s-b[1])/b[3]/(t-b[0])>=1.1]
                self.supported=fast=bool(fastrefs)
            if a>40:
                if self.tilt is None:
                    self.tilt=t
                    self.stable=ref
            else:
                self.tilt=self.stable=None
            slow=self.tilt is not None and t-self.tilt>=.4-1e-6 and self.stable
            # Very gradual reclining can remain horizontal indefinitely.
            # The secondary path requires a measurable descent, not just duration.
            if slow:
                b=self.stable
                slow=(s-b[1])/b[3]/max(.01,t-b[0])>=.72
            if not (fast or slow): return self.state
            self.anchor=fastrefs[0] if fast else self.stable
            self.fast=fast
            self.since=t
            self.state='SUSPECT'
        base,sy,hy,unit,x=self.anchor
        drop=(s-sy)/unit
        hip=(h-hy)/unit
        if not self.summary or a>self.summary['peak']:
            self.summary.update(peak=round(a,1),peakAt=t)
        if 'speed' not in self.summary:
            self.summary.update(speed=round(drop/max(.01,t-base),2),start=base,fast=self.fast)
        self.summary.update(drop=round(drop,2),hip=round(hip,2),ratio=round(ratio,2))
        low=drop>=.62 and hip>=.18 and ratio>=.83 and a>=28
        if self.fast and a>=42 and ratio>=1.35 and drop>=.68 and hip>=.02 and any(points[13:17]):
            low=True
        if low:
            if self.last_low is not None and t-self.last_low>.7:
                self.low=None
                self.hits=0
            self.last_low=t
            self.up=None
            if self.low is None: self.low=t
            self.hits+=1
            if self.hits>=(4 if self.supported else 3) and t-self.low>=(1.6 if self.supported else 1.2 if self.fast else 4)-1e-6:
                self.state='ALARM'
                self.reason='快速前倾后持续横卧' if self.supported else '快速下沉后持续低位' if self.fast else '倾斜后持续低位'
        else:
            self.low=None
            self.hits=0
            if a<28 and ratio<.85 and (drop<.5 or hip<.15):
                if self.up is None:self.up=t
                if t-self.up>=1-1e-6: self.__init__()
            else:
                self.up=None
                if t-self.since>6:self.__init__()
        return self.state
