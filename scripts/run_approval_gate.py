#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from approval_gate import queue_drafts_for_approval, send_approved_via_unipile
try:
    queued = queue_drafts_for_approval()
    sent = send_approved_via_unipile()
    print(f"Queued: {queued} | Sent: {sent}")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
