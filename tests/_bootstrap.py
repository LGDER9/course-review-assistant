# -*- coding: utf-8 -*-
"""让 tests/ 下的用例无论从项目根目录还是用发现模式跑，都能 import 到上层模块。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))