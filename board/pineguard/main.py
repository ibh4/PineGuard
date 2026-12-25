import os,time,traceback
from pathlib import Path
from PIL import Image
from guard import Guard,model_file
from screen import render
from fall import joints

def main():
    from maix import nn,app,camera,display,touchscreen,image
    busy=Path('/maixapp/modelbest/run/busy')
    busy.parent.mkdir(parents=True,exist_ok=True)
    if busy.exists():
        # A previous unclean power-off may leave a marker from a prior boot.
        start=time.time()-float(Path('/proc/uptime').read_text().split()[0])
        pid=busy.read_text().strip()
        if busy.stat().st_mtime<start-60 and pid.isdigit() and not Path('/proc',pid).exists():
            busy.rename('/tmp/pineguard-stale-'+str(time.time_ns()))
    with busy.open('x') as f: f.write(str(os.getpid()))
    cam=guard=net=feed=stream=None
    try:
        guard=Guard('/root/pineguard/events.json')
        from feed import Feed,Stream
        try:
            feed=Feed(guard,"/root/pineguard/live.sock")
            stream=Stream(guard,"/root/pineguard/video.sock")
        except OSError: traceback.print_exc()
        touch=touchscreen.TouchScreen()
        disp=display.Display()
        if guard.page=='home':
            if os.getenv('PINEGUARD_START')=='1' or app.get_start_param()=='monitor':guard.act('start')
            else:guard.speak('welcome')
        last=False
        deadline=0
        next_sample=0
        while not app.need_exit() and guard.page!='exit':
            now=time.monotonic()
            x,y,down=touch.read()
            if down and not last:
                guard.tap(x,y)
                deadline=0
            last=down
            if guard.page=='exit': break
            guard.poll()
            if guard.page in ('live','alarm') and not guard.camera_error:
                try:
                    if cam is None:
                        path=model_file()
                        if guard.page=='live' and not path: raise FileNotFoundError('Missing Pose MUD')
                        if net is None and path:
                            cls=nn.YOLOv8 if path.stem.startswith('yolov8') else nn.YOLO11
                            net=cls(model=str(path),dual_buff=False)
                        cam=camera.Camera(640,480,net.input_format() if net else image.Format.FMT_RGB888)
                        next_sample=0
                    img=cam.read()
                    rgb=image.image2cv(img,ensure_bgr=True)[:,:,::-1].copy()
                    frame=Image.fromarray(rgb)
                    if net and now>=next_sample:
                        objs=net.detect(img,conf_th=.4,iou_th=.7,keypoint_th=.3)
                        person=max(objs,key=lambda o:o.w*o.h,default=None)
                        pts=joints(person.points) if person is not None else None
                        guard.sample(time.monotonic(),frame,pts,len(objs))
                        next_sample=now+.14
                    else:
                        guard.preview(frame)
                    deadline=0
                except Exception:
                    traceback.print_exc()
                    if guard.page=='alarm':
                        guard.camera_error=True
                    else:
                        guard.error='请安装 Pose 模型' if not model_file() else '相机或姿态推理异常，请检查系统日志'
                        guard.page='error'
                        guard.speak('error')
                        guard.buf.clear()
                    guard.frame=guard.points=guard.a=None
            if (guard.page not in ('live','alarm') or guard.camera_error) and cam is not None:
                cam.close()
                cam=None
            if now>=deadline:
                ui=render(guard,now)
                disp.show(image.from_bytes(640,480,image.Format.FMT_RGB888,ui.tobytes()))
                deadline=now+(.08 if guard.page=='alarm' else .32)
            time.sleep(.02)
    finally:
        try:
            if stream: stream.close()
            if feed: feed.close()
            if guard: guard.hush()
            if cam is not None: cam.close()
        finally:
            if busy.read_text().strip()==str(os.getpid()): busy.unlink()

if __name__=='__main__': main()
