from pathlib import Path
import sys,json
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()/'board/pineguard'))
from guard import Guard
from PIL import Image
import oldguard, original
oldguard.Motion=original.Motion
D=Path(__file__).parent
rows=[json.loads(x) for x in (D/'trace.jsonl').read_text().splitlines() if x.endswith('}')]
data=[json.loads(x) for x in (D/'poses.jsonl').read_text().splitlines()]
raw=Image.new('RGB',(64,48))
clear_times=[b['sec'] for a,b in zip(rows,rows[1:]) if a['alarm'] and not b['alarm']]
for cls in (oldguard.Guard,Guard):
 for step in (1,2,3):
    for off in range(step):
        with patch.object(cls,'speak'),patch.object(cls,'save'):
            g=cls(D/'unused');g.act('start')
            events=[]
            prev=False
            for i in range(off,len(data),step):
                t=rows[i]['sec']
                if any(rows[max(0,i-step)]['sec']<s<=t for s in clear_times) and g.page=='alarm':g.act('clear')
                g.sample(t,raw,*data[i])
                if len(g.events)>len(events):events.append(t)
            print(cls.__module__,step,off,events,flush=True)
