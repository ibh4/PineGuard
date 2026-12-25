import unittest,sys,tempfile,json,threading,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
import console
from feed import Feed
from test_guard import samples,Guard
class Desk(unittest.TestCase):
    @patch.object(Guard,'speak')
    def test_feed(self,sound):
        with tempfile.TemporaryDirectory() as d:
            g=Guard(Path(d)/'event.json')
            g.act('start')
            sock=Path(d)/'feed'
            feed=Feed(g,sock)
            try:
                samples(g,Image.new('RGB',(640,480)))
                data=console.read_socket(sock)
                self.assertEqual(json.loads(data)['page'],'alarm')
                with patch.dict(console.events,{},clear=True):
                    console.ingest('CAM',data);console.ingest('CAM',data)
                    self.assertEqual(len(console.events),1)
                    item=next(iter(console.events.values()))
                    self.assertEqual(len(item['frames']),4)
                    self.assertEqual(item['status'],'待确认')
                    g.act('clear')
                    console.ingest('CAM',console.read_socket(sock))
                    self.assertEqual(item['status'],'已解除')
            finally:feed.close()
    @patch('console.urllib.request.urlopen')
    def test_response(self,send):
        e={'frames':[[0,'AA==']]}
        result={k:v[0] for k,v in console.policy.items()}
        r=send.return_value.__enter__.return_value
        r.headers={'X-Request-Id':'test'}
        r.read.return_value=json.dumps(dict(choices=[dict(message=dict(content=json.dumps(result)))])).encode()
        console.infer(e,'fake')
        self.assertEqual(e['ai']['answer'],result)
        self.assertEqual(e['ai']['request'],'test')
        result['motion']='头晕导致跌倒'
        r.read.return_value=json.dumps(dict(choices=[dict(message=dict(content=json.dumps(result)))])).encode()
        console.infer(e,'fake')
        self.assertEqual(e['ai']['stage'],'校验失败')
        self.assertNotIn('answer',e['ai'])
    @patch('console.infer')
    def test_upload_requires_consent(self,send):
        with console.ThreadingHTTPServer(('127.0.0.1',0),console.Handler) as web:
            url='http://127.0.0.1:'+str(web.server_port)
            with patch.object(console,'URL',url),patch.object(console,'api_key','test'):
                thread=threading.Thread(target=web.handle_request);thread.start()
                req=urllib.request.Request(url+'/analyze',b'{"id":"fall_test_01"}',{'Content-Type':'application/json','Origin':url})
                with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(req)
                thread.join();send.assert_not_called()
