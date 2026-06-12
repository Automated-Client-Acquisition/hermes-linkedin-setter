#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reply_monitor import check_replies
try:
    count = check_replies()
    print(f"Replies processed: {count}")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
