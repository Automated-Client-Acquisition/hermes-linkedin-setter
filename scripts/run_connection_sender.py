#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from send_connections import send_connection_requests
try:
    sent = send_connection_requests(limit=5, dry_run=False, agent_name='linkedin-setter')
    print(f"Sent: {sent}")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
