#!/usr/bin/env python3
"""口径调整后重算全部自动记录（不影响手动录入）。

    python3 reclassify.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import init_db, reclassify_all

if __name__ == '__main__':
    init_db()
    n = reclassify_all()
    print(f'已重算 {n} 条记录')
