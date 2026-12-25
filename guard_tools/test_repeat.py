import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from test_guard import UP,LOW,BEND,SIT,body,Guard,Image,Motion

BED=body((280,192),(175,190),(125,202),(65,230))

class Repeat(unittest.TestCase):
    def observe(self,seq):
        m=Motion()
        for i,p in enumerate([UP]*8+seq):
            m.observe(.2*i,p,int(bool(p)))
        return m
    def test_high_support(self):
        self.assertEqual(self.observe([BED]*11).state,'ALARM')
    def test_momentary_pose_failure(self):
        self.assertEqual(self.observe([LOW]*3+[None]+[LOW]*4).state,'ALARM')
    def test_lean_on_bed_then_recover(self):
        self.assertEqual(self.observe([BED]*5+[UP]*10).state,'NORMAL')
    def test_bed_occluded(self):
        self.assertNotEqual(self.observe([BED]+[None]*15).state,'ALARM')
    def test_bent_standing(self):
        self.assertNotEqual(self.observe([BEND]*30).state,'ALARM')
    @patch.object(Guard,'speak')
    def test_second_event_while_latched(self,voice):
        with tempfile.TemporaryDirectory() as folder:
            g=Guard(Path(folder)/'events.json')
            raw=Image.new('RGB',(640,480))
            g.act('start')
            seq=[UP]*8+[LOW]*14+[UP]*3+[LOW]*14+[UP]*15+[BED]*15
            for i,p in enumerate(seq):
                g.sample(i*.2,raw,p,1)
                if i==22:g.act('silence')
                if i>20:self.assertEqual(g.page,'alarm')
                if i==38:self.assertEqual(len(g.events),1)
            self.assertEqual(len(g.events),2)
            self.assertNotEqual(g.events[0]['id'],g.events[1]['id'])
            self.assertFalse(g.silent)
            self.assertEqual(g.latest['id'],g.events[0]['id'])
            self.assertEqual(sum(c.args[0]=='alarm' for c in voice.call_args_list),2)
            g.act('clear')
            self.assertEqual(g.page,'live')
