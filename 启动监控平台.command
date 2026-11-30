#!/bin/zsh
# 一键启动「印尼中资制造业落地监控」（地图 + 新闻信号，单服务单端口）
cd "$(dirname "$0")" || exit 1

PORT="${PORT:-8765}"
URL="http://127.0.0.1:${PORT}"

# 已经在跑：直接打开浏览器
if curl -fsS "${URL}/api/status" >/dev/null 2>&1; then
  open "${URL}"
  exit 0
fi

# 端口被别的程序占用
if lsof -nP -iTCP:"${PORT}" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "端口 ${PORT} 已被占用，请先关闭占用进程后重试。"
  echo "（新闻监控旧服务的 8766 端口已不再需要）"
  read -r -n 1
  exit 1
fi

if ! python3 -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo "缺少依赖，正在安装 requirements.txt …"
  python3 -m pip install -r requirements.txt || {
    echo "依赖安装失败，请手动执行：python3 -m pip install -r requirements.txt"
    read -r -n 1
    exit 1
  }
fi

mkdir -p .logs
echo "正在启动监控服务（端口 ${PORT}）…"
nohup python3 run.py > .logs/monitor.log 2>&1 &
PID=$!

for _ in {1..40}; do
  if curl -fsS "${URL}/api/status" >/dev/null 2>&1; then
    open "${URL}"
    echo "已启动（PID ${PID}）→ ${URL}"
    echo "新闻信号页：${URL}/news"
    exit 0
  fi
  sleep 0.5
done

echo "启动超时，请查看 .logs/monitor.log："
tail -n 20 .logs/monitor.log
read -r -n 1
