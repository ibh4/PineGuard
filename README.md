# 松果守护 PineGuard 0.4.0
松果 CAM 上的单人姿态预警原型。设备通过 YOLOv8n Pose 检测关键点，程序根据肩髋下降、倾斜、持续低位和短时丢点判断是否提醒。MiniCPM-V-4.7-35B-A3B 通过面壁 MAP 比较四张照片，描述动作、支撑面与环境。断外网仍可本地报警，云端行为分析需要独立授权和网络。

[下载松果 CAM 安装套件](https://github.com/ibh4/PineGuard/releases/download/v0.4.0/PineGuard-0.4.0-Mac.zip) · [查看 MiniCPM 调用摘要](evidence/results.json) · [对照测试结果](replay/comparison.txt)

## 一次报警如何复盘

设备在一次主动扑床模拟中记录到躯干倾角从 0.2° 增至 82.8°，从首张关键帧起 2.32 秒触发提醒。MiniCPM 读取四张图后依次给出“站立中、向前失衡、趴卧并用手支撑”，支撑面为床面。该次调用耗时 1.06 秒。模型对动作的描述不能证明意外发生。

| 环节 | 实现 |
| --- | --- |
| 真机采集与 YOLO 推理 | [main.py](board/pineguard/main.py) |
| 跌倒规则与再次检测 | [fall.py](board/pineguard/fall.py) · [guard.py](board/pineguard/guard.py) |
| MiniCPM 日常行为分类 | [camera_link.py](guard_tools/camera_link.py) |
| 事件中心与四帧复盘 | [console.py](guard_tools/console.py) · [console.html](guard_tools/console.html) |

## 没有设备也能复现
在项目根目录使用 Python 3.11 或更新版本。仅用 Pillow 及标准库。
```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s guard_tools
python3 replay/compare.py
python3 guard_tools/pose_regression.py
```
预期 32 项测试通过。compare.py 每行给出版本、取样间隔、起始偏移和报警时刻（秒）。逐帧模式 oldguard 输出 44.31、96.516、170.988，guard 另识别了约第 29 秒的一次动作，最后一次约在 170.564 秒。完整基准见 replay/comparison.txt。录制时设备是 0.3，报警记录是另外三个时刻。电脑用 NCNN 对带有骨架的 640×480 预览流重新检测，模型、帧率和设备不同，不能把电脑结果当成真机记录。

replay/poses.jsonl 保存 1573 帧关键点与人数，删除了眼耳坐标，保留算法所用鼻点。trace.jsonl 只保留时间和报警标志，用于按原录像的解除时刻复测。compare.py 使用空白背景测试状态机，无图像输入。runs/fall/dec24 是三段模拟动作和一段对照的预提取姿态。pose_regression.py 对三段动作各用 10+8+6+5 种取样安排，结果见 replay/previous-trials.txt。它们源于同一组调试样本，不能推算可靠性。代码包未附室内视频、照片、模型权重及个人 API 密钥。

## 真机和网页
下载并解压安装套件，在 Mac 终端运行 zsh install.command 并输入设备 IP，或将 board/pineguard 复制至 /maixapp/apps/ 后在该目录运行 python3 gen_app_info.py。设备须具备 MaixPy、Pillow、NumPy、aplay、系统字体及配套 MaixCAM2 预装 /root/models/yolov8n_pose.mud 和 .axmodel。先自检和试听，再用「报警演练」。语音由小米 MiMo TTS 预生成，部署后离线播放。姿态检测逻辑参考提供的树莓派 pose_server.py 并作移植修改。

在 Mac 终端先建立 SSH 连接，确认设备指纹并保持终端打开。把下列 CAMERA_HOST 替换成设备 IP 或主机名。
```sh
ssh -M -S ~/.ssh/pg-%C root@CAMERA_HOST
```
另一个终端进入项目根目录并激活环境，运行 python3 guard_tools/console.py。访问 http://127.0.0.1:8795/ ，在「设备与密钥」填写同一个地址，连接后在设备点「开始守护」。初次使用没有历史事件是正常的。本包只含真机事件中心，Mac 模拟器状态可忽略。设备推送最新事件，断网期间较早事件可能丢失。

## 两种 MiniCPM 请求
网页个人密钥为密码框输入，保存在服务内存中。取得所有入镜人员同意后，才可授权向面壁 MAP 发送室内照片。会消耗额度。日常模式在 guard_tools/camera_link.py 的 classify 中，每次取最近约三秒内四帧。连续模式最长五分钟，每 15 秒一次，关闭网页后仍可能运行，须主动停止。事件复盘在 guard_tools/console.py 的 infer 中，选择一次报警再点击分析，将四帧及相对时间提交。实际返回摘要在 evidence/results.json，含请求尾号和用量。示例输入是先前实拍，不随代码包发送。重测需要用户自己的设备、照片和密钥，模型输出可能不同。

## 限制
演示为成年人主动扑床。模型无法确定意图、疾病、伤害或地面是否湿滑。多人、弯腰、缓慢跌倒、遮挡、低帧率可能误报或漏报。系统不会拨打求助电话，不能作为无人看护或急救保障。不要让老人跌倒测试。0.4 在板端通过合成序列测试，尚待长期实测。
