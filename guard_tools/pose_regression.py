"""Replay saved poses at several sampling rates without uploading images."""
import json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'board/pineguard'))
from fall import Motion

def detect(rows,fps,stride,offset):
    m=Motion()
    for i in range(offset,len(rows),stride):
        if m.observe(i/fps,*rows[i])=='ALARM':
            return round(i/fps,2)
    return None

if __name__=='__main__':
    for p in sorted((root/'runs/fall/dec24').glob('*.json')):
        if p.stem=='events':continue
        fps=12 if p.stem=='pose_test_person' else 30
        rows=json.loads(p.read_text())
        for hz in [3,4,5,6]:
            stride=round(fps/hz)
            times=[detect(rows,fps,stride,i) for i in range(stride)]
            print(p.stem,round(fps/stride,2),'Hz',len(times)-times.count(None),'/',stride,times)
