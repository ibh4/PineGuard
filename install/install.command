#!/bin/zsh
set -eu
cd "${0:A:h}"
host=${1:-}
if [[ $# -eq 0 ]]; then
  read "target?松果 CAM 的 IP 或主机名 "
  host=${target:-$host}
fi
[[ "$host" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 2
remote=root@$host
archive=PineGuard-0.4.0.tar.gz
shasum -a 256 -c SHA256SUMS
ssh -oConnectTimeout=6 "$remote" 'set -e; test -f /maixapp/apps/gen_app_info.py; test ! -e /maixapp/modelbest/run/busy || { echo "请先退出正在使用摄像头的应用"; exit 1; }; python3 -c "import maix,PIL,numpy"; command -v aplay; ls /root/models/*pose* 2>/dev/null || echo "未发现预装姿态模型，仅可先运行演练"'
temp=$(ssh "$remote" 'mktemp -d /tmp/pineguard.XXXXXX')
[[ "$temp" =~ ^/tmp/pineguard\.[a-zA-Z0-9]+$ ]] || exit 3
scp "$archive" "$remote:$temp/app.tar.gz"
ssh "$remote" "cd '$temp' && sh -s" <<'BOARD'
set -eu
tar xzf app.tar.gz
python3 -m compileall -q pineguard
test ! -e /maixapp/modelbest/run/busy
dir=/maixapp/apps/pineguard
backup=/root/pineguard-backup-$(date +%Y%m%d%H%M%S)
if test -e "$dir"; then
  grep -q '^id: pineguard$' "$dir/app.yaml"
  test ! -e "$backup"
  mv "$dir" "$backup"
  echo "上版已备份至 $backup"
fi
if ! cp -R pineguard /maixapp/apps/ || ! (cd /maixapp/apps && python3 gen_app_info.py); then
  if test -e "$dir"; then mv "$dir" "$backup.failed"; fi
  if test -d "$backup"; then mv "$backup" "$dir"; fi
  (cd /maixapp/apps && python3 gen_app_info.py)
  exit 1
fi
echo '安装完成。请从设备首页打开松果守护，先检查声音和模型。'
BOARD
