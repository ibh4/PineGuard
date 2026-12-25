"""640 by 480 touch screens, shared with the desktop simulator."""
import time,math
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
BG='#10151f'; PANEL='#212c3c'; WHITE='#f3f7ff'; DIM='#afc1d7'
MINT='#78f5bc'; GOLD='#ffca77'; BLUE='#80c3ff'; RED='#ff6979'
FONT=next((str(p) for p in map(Path,['/maixapp/share/font/SourceHanSansCN-Regular.otf','/System/Library/Fonts/STHeiti Medium.ttc','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']) if p.exists()),'DejaVuSans.ttf')
@lru_cache(20)
def font(size): return ImageFont.truetype(FONT,size)

def symbol(d,x,y,k,c):
    def line(*pts):
        d.line([(x+a,y+b) for a,b in pts],fill=c,width=4,joint='curve')
    def circle(r,b=0): d.ellipse((x-r,y+b-r,x+r,y+b+r),outline=c,width=4)
    if k==0:
        line((0,-24),(21,-16),(19,6),(13,16),(0,24),(-13,16),(-19,6),(-21,-16),(0,-24))
        line((-12,1),(-6,1),(-2,-7),(4,8),(8,1),(13,1))
    elif k==1:
        circle(22);line((0,-13),(0,1),(10,7))
    elif k==2:
        line((-2,-22),(4,-5),(20,1),(4,7),(-2,23),(-8,7),(-23,1),(-8,-5),(-2,-22))
        line((16,-24),(16,-12));line((10,-18),(22,-18))
    elif k==3:
        line((-21,13),(-16,6),(-15,-8),(-10,-16),(0,-20),(10,-16),(15,-8),(16,6),(21,13),(-21,13))
        line((-5,20),(5,20))
    elif k==4:
        line((-22,-7),(-14,-7),(-3,-18),(-3,18),(-14,7),(-22,7),(-22,-7))
        for r in (13,22): d.arc((x-r,y-r,x+r,y+r),-53,53,fill=c,width=4)
    else:
        circle(22);line((0,-3),(0,12));line((0,-13),(0,-9))

def render(s,t):
    im=Image.new('RGB',(640,480),BG)
    d=ImageDraw.Draw(im)
    s.buttons=[]
    def txt(x,y,v,z=20,c=WHITE,a='lm'):
        d.text((x,y),v,font=font(z),fill=c,anchor=a)
    def btn(box,action,v='',bg=PANEL,c=WHITE,z=20):
        x,y,r,b=box
        s.buttons.append((box,action))
        d.rounded_rectangle(box,17,bg)
        if v: txt((x+r)//2,(y+b)//2,v,z,c,'mm')
    page=s.page
    alarm=page=='alarm'
    if page=='live' or alarm:
        pulse=(1-math.cos(t*math.pi*2))/2
        edge=(int(150+105*pulse),46,65) if alarm else '#146448'
        d.rounded_rectangle((1,1,638,478),30,outline=edge,width=11)
    if page=='home':
        symbol(d,48,46,0,MINT)
        txt(84,35,'松果守护',26)
        txt(84,65,'P I N E G U A R D',13,DIM)
        txt(468,44,time.strftime('%H:%M'),20,DIM,'rm')
        btn((490,18,618,72),'exit','退出',PANEL,DIM)
        for i,(v,a,c) in enumerate(zip(['开始守护','事件记录','AI 复盘','报警演练','设备自检','使用指南'],
                 ['start','history','review','drill','check','help'],[BG,BLUE,'#c7abff',RED,GOLD,MINT])):
            x=20+i%3*204;y=98+i//3*157
            btn((x,y,x+191,y+144),a,bg=MINT if i==0 else PANEL)
            symbol(d,x+95,y+51,i,c)
            txt(x+95,y+108,v,22,BG if not i else WHITE,'mm')
        d.ellipse((25,438,36,449),fill=GOLD)
        txt(49,443,'待机中  ·  点击开始守护后才会检测',18,DIM)
        return im
    title={'alarm':'报警演练' if s.demo else '实时守护','live':'实时守护','history':'事件记录','review':'MiniCPM 事件复盘','check':'设备自检','help':'使用指南','error':'检测已停止','consent':'发送画面前请确认','stop':'结束本次守护？'}[page]
    txt(24,41,title,25)
    if alarm:
        txt(173,41,'模拟触发' if s.demo else '仅本机报警',17,RED)
        btn((477,16,618,68),'silence','已静音' if s.silent else '停止播报','#562334')
    else:
        btn((497,12,618,69),'stop' if page=='live' else 'home','停止' if page=='live' else '返回')
    if page=='live' or alarm:
        if s.frame and not s.camera_error:
            im.paste(s.frame.resize((448,336)),(16,85))
        else:
            txt(25,124,'视频不可用' if s.camera_error else '正在连接摄像头…',20,GOLD)
        d.rounded_rectangle((475,85,623,421),18,PANEL)
        suspect=s.det.state=='SUSPECT'
        color=RED if alarm else GOLD if suspect else MINT
        txt(549,128,'报警中' if alarm else '疑似摔倒' if suspect else ('检测中' if s.a is not None else '姿态不清'),21,color,'mm')
        txt(549,202,'躯干倾角',17,DIM,'mm')
        txt(549,249,'—' if s.a is None or s.camera_error else str(round(s.a))+'°',39,WHITE,'mm')
        txt(549,333,'画面人数',17,DIM,'mm')
        txt(549,378,'—' if s.camera_error else str(s.count),26,WHITE,'mm')
        if alarm:
            txt(20,450,s.sound_status or ('警报待解除  ·  已恢复检测' if s.rearmed else s.reason+'  ·  请到场确认'),17,GOLD)
            txt(614,450,'未拨打求助电话',16,DIM,'rm')
            d.rounded_rectangle((203,174,437,308),22,'#761129')
            d.rounded_rectangle((203,171,437,304),22,'#c91f39',outline='#ff8492',width=2)
            txt(320,203,'摔倒危险',29,WHITE,'mm')
            btn((222,236,418,289),'clear','解除警报','#fff6f6','#971029',23)
            return im
        txt(20,450,'多人入镜 · 请切换到单人场景' if s.count>1 else '仅本机检测 · 未开启自动上传',17,DIM)
        txt(614,450,s.model,16,BLUE,'rm')
    elif page=='history':
        for i,r in enumerate(s.events[s.offset:s.offset+5]):
            y=86+i*59
            d.rounded_rectangle((18,y,620,y+52),12,PANEL)
            txt(30,y+26,r['at'][-14:],16,DIM)
            txt(181,y+26,r['reason'],18)
            txt(603,y+26,r['status'],17,MINT if r['status']=='已解除' else GOLD,'rm')
        if not s.events: txt(320,220,'暂无报警记录',23,DIM,'mm')
        btn((20,396,200,462),'prev','上一页')
        txt(320,431,'本机保留最近 50 条',16,DIM,'mm')
        btn((440,396,620,462),'next','下一页')
    elif page=='review':
        if s.shots:
            for i,(_,f) in enumerate(s.shots):
                im.paste(f.resize((144,108)),(14+156*i,89))
            if s.result:
                for i,(k,v) in enumerate(zip(['事前动作','姿态变化','地面线索'],s.result)):
                    txt(24,224+i*36,k,18,DIM);txt(150,224+i*36,v,20)
            else: txt(24,252,s.review_status,20,GOLD)
            txt(24,341,'仅供复核。反光不能证实积水，头晕需本人说明。',18,DIM)
            btn((20,389,232,460),'forget','删除本次画面')
            btn((249,389,619,460),'consent','分析中…' if s.working else '用 MiniCPM 分析',MINT,BG)
        else:
            txt(26,154,'暂无可复盘画面',26)
            txt(26,222,'本机退出清空画面，已连接的 Mac 可保留副本。',19,DIM)
            txt(26,268,'演练不会拍摄。默认不向云端发送照片。',19,DIM)
    else:
        lines={'help':['将相机水平固定，确保肩、髋、脚和地面可见。','结合肩髋下降、倾角和身体宽高变化检测。','快速下沉后低位 1.2 秒，缓慢倾斜低位 4 秒。','恢复直立 1 秒可取消疑似，报警后需手动解除。','仅限单人。多人不启动新判断，躺卧可能误报。','本机不会拨打电话，不能替代现场看护。'],
        'check':['姿态模型    '+s.model,'播放工具    '+s.audio_tool,'云端密钥    '+s.key_state,'请先试听，确认实际音量。','演练只检查界面与声音，不验证识别准确率。'],
        'error':[s.error,'当前未检测。请排查设备后重新开始。'],
        'consent':['本次将把最多 4 张家庭画面发送给面壁 MAP。','图片可能包含人脸、家人和室内环境。','请先取得入镜人员同意，再决定是否发送。','复盘仅描述可见行为，无法确定病因。','本页不在监测中。']}[page]
        for i,v in enumerate(lines): txt(24,114+i*48,v,19,DIM if i else WHITE)
        if page=='check':
            btn((20,385,290,456),'listen','试听喇叭',MINT,BG)
            txt(315,422,s.sound_status,16,GOLD)
        if page=='consent':
            btn((20,381,288,454),'review','取消')
            btn((303,381,619,454),'send','同意并发送本次',MINT,BG)
    return im
