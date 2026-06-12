#!/usr/bin/env python3
import multiprocessing as mp
import os
import sys
import traceback

TIMEOUT_SECONDS = 105
MAX_POSTS = 3


def _worker(queue):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from discover_posts import discover_viral_posts_and_commenters
        posts, added = discover_viral_posts_and_commenters(max_posts=MAX_POSTS)
        queue.put((0, f"Viral posts: {len(posts)} | Leads added: {added}"))
    except Exception as exc:
        queue.put((1, "Error: " + str(exc) + "\n" + traceback.format_exc()))


def main():
    queue = mp.Queue()
    proc = mp.Process(target=_worker, args=(queue,))
    proc.start()
    proc.join(TIMEOUT_SECONDS)
    if proc.is_alive():
        proc.terminate()
        proc.join(10)
        print(f"TIMEOUT: post discovery exceeded {TIMEOUT_SECONDS}s; partial work may have been saved.")
        return 0
    if not queue.empty():
        code, message = queue.get()
        print(message)
        return code
    return proc.exitcode or 0


if __name__ == '__main__':
    raise SystemExit(main())
