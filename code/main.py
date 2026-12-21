"""main.py — ProbeFuzz 入口点"""
import sys
from pathlib import Path

# 将 code/ 目录加入 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

from app.ui import ProbeFuzzApp


def main():
    app = ProbeFuzzApp()
    app.mainloop()


if __name__ == "__main__":
    main()
