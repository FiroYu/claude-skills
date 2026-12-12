#!/usr/bin/env bash
# 并行 curl 下载器: 4 并发, 断点跳过已完成文件
# 用法: bash download_curl.sh <manifest.tsv路径> [并发数]
# 注意: 必须用 curl, 不要用 python requests —— 直连 GitHub 时 requests 实测会卡死(0 KB/s)
MANIFEST="${1:?用法: download_curl.sh <manifest.tsv> [并发数]}"
WORKERS="${2:-4}"
MDIR="$(cd "$(dirname "$MANIFEST")" && pwd)"
FAILLOG="$MDIR/download_fails.txt"
OKLOG="$MDIR/download_ok.txt"
> "$FAILLOG"; > "$OKLOG"

download_one() {
  local url="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [ -s "$dest" ]; then
    echo "SKIP $dest" >> "$OKLOG"; return 0
  fi
  if curl -sSL --retry 3 --retry-delay 2 --connect-timeout 30 --max-time 900 \
       -o "$dest.part" "$url" && mv -f "$dest.part" "$dest"; then
    echo "OK $dest" >> "$OKLOG"
  else
    rm -f "$dest.part"
    echo "FAIL $dest :: $url" >> "$FAILLOG"
  fi
}

while IFS=$'\t' read -r url dest size; do
  [ -z "$url" ] && continue
  while [ "$(jobs -rp | wc -l)" -ge "$WORKERS" ]; do sleep 1; done
  download_one "$url" "$dest" &
done < "$MANIFEST"
wait
OK=$(grep -c '^OK' "$OKLOG" 2>/dev/null)
SKIP=$(grep -c '^SKIP' "$OKLOG" 2>/dev/null)
FAIL=$(grep -c '^FAIL' "$FAILLOG" 2>/dev/null)
echo "DONE ok=$OK skip=$SKIP fail=$FAIL"
[ "$FAIL" -gt 0 ] && { echo "失败清单见: $FAILLOG"; exit 1; }
exit 0
