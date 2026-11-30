#!/usr/bin/env python3
"""启动脚本：一个进程同时提供地图页与新闻页。

    python3 run.py          # http://127.0.0.1:8765  （地图）
                            # http://127.0.0.1:8765/news （新闻信号）
"""
import os
import sys

import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8765))
    uvicorn.run('app.main:app', host='127.0.0.1', port=port, reload=False)
