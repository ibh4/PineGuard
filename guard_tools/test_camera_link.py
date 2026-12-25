import io,json,sys,time,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'board/pineguard'))
import camera_link as link

class CameraTest(unittest.TestCase):
    def setUp(self):
        buf=io.BytesIO()
        Image.new('RGB',(640,480)).save(buf,'JPEG')
        self.batch=[(i,buf.getvalue()) for i in range(4)]

    @patch('camera_link.urllib.request.urlopen')
    def test_window(self,send):
        answer=dict(before='站立',motion='坐下',after='坐着',support='椅子')
        response=io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(answer)))])).encode())
        response.headers={'X-Request-Id':'test'}
        send.return_value=response
        result=link.classify(self.batch,'test')
        self.assertEqual(result['answer'],answer)
        self.assertEqual(result['request'],'test')
        body=json.loads(send.call_args.args[0].data)
        self.assertEqual(body['model'],link.review.MODEL)
        parts=body['messages'][0]['content']
        self.assertEqual([x['text'] for x in parts[:-1:2]],['0.0 秒','1.0 秒','2.0 秒','3.0 秒'])
        self.assertEqual([x['type'] for x in parts[1::2]],['image_url']*4)

    @patch('camera_link.classify',side_effect=ValueError)
    def test_failure_stops(self,call):
        c=link.Camera()
        c.until=time.monotonic()+300
        c.run(self.batch,'test',0)
        self.assertFalse(c.until)
        self.assertIn('error',c.recent[0])

    def test_offline(self):
        c=link.Camera()
        c.frames.extend(self.batch)
        with self.assertRaises(ValueError):c.start('once','test')
