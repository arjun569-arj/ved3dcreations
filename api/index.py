import sys
import os
from pathlib import Path

# Add the root directory to sys.path so we can import 'backend'
path = str(Path(__file__).parent.parent)
if path not in sys.path:
    sys.path.append(path)

from backend.server import app

# This is required for Vercel to find the app
index = app
