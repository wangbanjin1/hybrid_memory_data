"""从仓库根目录执行 python 因子组合实验/run.py。"""
from pathlib import Path
import os, subprocess, sys
folder=Path(__file__).resolve().parent
for step in (['experiment.py'],['control.py'],['test_routes.py'],['publish.py']+([] if '--no-excel' in sys.argv else ['--xlsx'])):
    subprocess.run([sys.executable,'-u',*step],cwd=folder,env={**os.environ,'PYTHONUTF8':'1'},check=True)

