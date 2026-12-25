import unittest,sys,tempfile,json
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'board/pineguard'))
from guard import Guard
from screen import render
from fall import Fall,Motion,angle,joints
from PIL import Image
import review
def body(shoulder,hip,knee,foot):
    pts=[None]*17
    for k,(x,y) in zip((5,11,13,15),(shoulder,hip,knee,foot)):
        pts[k]=(x-10,y)
        pts[k+1]=(x+10,y)
    return pts
UP=body((120,80),(120,180),(120,270),(120,360))
LOW=body((270,300),(175,260),(120,260),(70,260))
BEND=body((220,190),(120,180),(120,270),(120,360))
SIT=body((120,170),(120,270),(200,270),(200,360))
def samples(g,raw):
    for i,pts in enumerate([UP]*6+[LOW]*8):
        g.sample(i*.2,raw,pts,1)
        if g.page=='alarm':break
class Logic(unittest.TestCase):
    def check_negative(self,seq,n=1):
        f=Motion()
        for i,p in enumerate([UP]*6+seq):
            self.assertNotEqual(f.observe(i*.2,p,n if i>=6 else 1),'ALARM')
    def test_pickup(self):self.check_negative([BEND]*35+[UP]*8)
    def test_sit(self):self.check_negative([SIT]*30)
    def test_recover_fast(self):self.check_negative([LOW]*4+[UP]*20)
    def test_covered(self):self.check_negative([None]*25+[UP]*5)
    def test_enter_lying(self):self.check_negative([None]*10+[LOW]*30)
    def test_multiple(self):self.check_negative([LOW]*30,2)
    def test_short_occlusion(self):self.check_negative([LOW]*2+[None]*3+[UP]*10)
    def test_slow_lie(self):
        seq=[[None if not a else tuple(a[j]+(b[j]-a[j])*k/30 for j in (0,1)) for a,b in zip(UP,LOW)] for k in range(31)]
        self.check_negative(seq+[LOW]*30)
    def test_lost_after_drop(self):
        f=Motion()
        for i,p in enumerate([UP]*6+[LOW]*3+[None]*9): f.observe(i*.2,p,int(bool(p)))
        self.assertEqual(f.state,'ALARM')
    def test_abrupt_seat(self):
        self.check_negative([body((155,195),(125,275),(212,275),(212,365))]*30)
    def runseq(self,*seq):
        f=Fall()
        return [f.step(t,a) for t,a in seq]
    def test_guard_border(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Guard,'speak'):
            g=Guard(Path(d)/'events.json')
            g.act('start')
            def edge(t):
                return render(g,t).getpixel((320,5))
            green=(20,100,72)
            self.assertEqual(edge(0),green)
            raw=Image.new('RGB',(640,480))
            for i,pts in enumerate([UP]*6+[LOW]):
                g.sample(i*.2,raw,pts,1)
            self.assertEqual(g.det.state,'SUSPECT')
            self.assertEqual(edge(.5),green)
            for i in range(7,14):g.sample(i*.2,raw,LOW,1)
            self.assertEqual(g.page,'alarm')
            self.assertGreater(edge(.5)[0],edge(0)[0])
            g.act('silence')
            self.assertEqual(edge(.5),(255,46,65))
            g.act('clear')
            self.assertEqual(edge(1),green)
    def test_wait(self):
        self.assertEqual(self.runseq((0,40),(.41,40),(.6,80),(.9,75),(1,80),(4.99,80),(5,80),(8,0)),['NORMAL']*4+['SUSPECT']*2+['ALARM']*2)
    def test_missing(self):
        self.assertEqual(self.runseq((0,None),(4,None),(5,80),(5.5,60),(6,None),(7,None),(7.21,None)),['NORMAL']*3+['SUSPECT']*3+['ALARM'])
    def test_recover(self):
        self.assertEqual(self.runseq((0,80),(.41,60),(1,10),(1.99,10),(2,10))[-2:],['SUSPECT','NORMAL'])
    def test_interrupted(self):
        self.assertEqual(self.runseq((0,70),(.5,75),(1,10),(1.8,None),(2.1,10))[-1],'SUSPECT')
    def test_xy(self):
        p=joints([-1]*34)
        self.assertIsNone(angle(p))
        p[5]=(10,10);p[0]=(10,5)
        self.assertEqual(angle(p),0)
        p[12]=(30,10)
        self.assertEqual(angle(p),90)
    def test_review(self):
        self.assertEqual(review.parse('{"motion":"头晕摔倒","floor":"确定有水","before":"行走中"}'),['行走中','无法判断','无法判断'])
    @patch.object(Guard,'speak')
    def test_alarm(self,sound):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'events.json'
            g=Guard(path)
            render(g,0);g.tap(90,320)
            self.assertTrue(g.demo)
            render(g,0);g.tap(401,431)
            self.assertEqual(g.page,'alarm')
            g.tap(320,262)
            self.assertEqual(g.page,'home')
            self.assertFalse(path.exists())
            g.act('start')
            raw=Image.new('RGB',(640,480))
            samples(g,raw)
            pts=UP.copy()
            self.assertEqual(g.page,'alarm')
            frozen=list(g.shots)

            g.sample(7,Image.new('RGB',(640,480),'white'),pts,1)
            self.assertEqual(g.a,0)
            self.assertEqual(g.frame.getpixel((0,0)),(255,255,255))
            self.assertEqual(g.shots,frozen)
            self.assertEqual(g.page,'alarm')
            self.assertEqual(len(g.events),1)
            self.assertGreaterEqual(len(g.shots),3)
            self.assertEqual([c.args[0] for c in sound.call_args_list],['drill','start','suspect','alarm'])
            self.assertEqual(Guard(path).page,'alarm')
            g.act('silence');self.assertEqual(g.page,'alarm')
            render(g,1);g.tap(320,262);self.assertEqual(g.page,'live')
            self.assertEqual(render(g,2).getpixel((55,135)),(255,255,255))
            self.assertEqual(Guard(path).page,'home')
            g.act('stop');g.act('review')
            render(g,0)
            g.act('forget');self.assertFalse(g.shots)
    @patch.object(Guard,'speak')
    @patch('review.urllib.request.urlopen')
    def test_consent(self,send,speak):
        with tempfile.TemporaryDirectory() as d:
            g=Guard(Path(d)/'events.json')
            g.shots=[(1,Image.new('RGB',(384,288)))]
            g.review_status='未发送'
            g.act('review');g.act('consent');g.act('review')
            send.assert_not_called()
            response=send.return_value.__enter__.return_value
            response.read.return_value=json.dumps({'choices':[{'message':{'content':'{"before":"行走中"}'}}]}).encode()
            with patch.dict('os.environ',MODELBEST_API_KEY='mock'):
                self.assertEqual(review.analyze(g.shots)[0],'行走中')
            self.assertEqual(send.call_count,1)
    def test_audio(self):
        import wave
        for n in ('alarm','test'):
            with wave.open(sys.path[0]+'/'+n+'.wav') as w:
                self.assertEqual((w.getnchannels(),w.getframerate(),w.getsampwidth()),(1,16000,2))
