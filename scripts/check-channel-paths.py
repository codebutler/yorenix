#!/usr/bin/env python3
"""Fetch every store path a published channel needs from its binary cache.

  check-channel-paths.py <cache base url> <store path>...

Follows each path's References, downloads every narinfo and every NAR (the
bytes are counted and thrown away), and names what is missing. A root that is
there with a dependency gone would leave a guest that starts and has nothing in
it, so the whole closure is walked.

Exit codes: 0 all there; 1 something is gone; 2 the cache could not be asked.
"""

import concurrent.futures
import re
import sys
import time
import urllib.error
import urllib.request

WORKERS = 8
TRIES = 4
TIMEOUT = 120


# A narinfo is data from elsewhere: what it names is only ever asked for from
# the same cache, and printed.
STORE_PATH = re.compile(
    r"/nix/store/[0-9abcdfghijklmnpqrsvwxyz]{32}-[0-9A-Za-z+._?=-]{1,211}", re.ASCII
)
NAR = re.compile(r"nar/[0-9A-Za-z][0-9A-Za-z._-]*", re.ASCII)


class Gone(Exception):
    pass


def fetch(url, sink=None):
    """The body of `url`, or its length when a sink takes the bytes."""
    request = urllib.request.Request(url, headers={"User-Agent": "nix-wasm-channel-check"})
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                if sink is None:
                    return response.read()
                size = 0
                while chunk := response.read(1 << 20):
                    size += len(chunk)
                return size
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise Gone(url) from error
            failure = error
        except OSError as error:
            failure = error
        time.sleep(2**attempt)
    raise failure


def check(base, path):
    """The paths `path` refers to, and the size of its NAR."""
    entry = path.removeprefix("/nix/store/")
    info = {}
    for line in fetch(f"{base}/{entry[:32]}.narinfo").decode().splitlines():
        key, _, value = line.partition(": ")
        info[key] = value.strip()
    if info.get("StorePath") != path:
        raise Gone(f"{base}/{entry[:32]}.narinfo is for {info.get('StorePath')!r}")
    if not NAR.fullmatch(info.get("URL", "")):
        raise Gone(f"{base}/{entry[:32]}.narinfo has the URL {info.get('URL')!r}")
    size = fetch(f"{base}/{info['URL']}", sink=True)
    if info.get("FileSize") and int(info["FileSize"]) != size:
        raise Gone(f"{base}/{info['URL']} has {size} bytes, not {info['FileSize']}")
    references = [f"/nix/store/{name}" for name in info.get("References", "").split()]
    for reference in references:
        if not STORE_PATH.fullmatch(reference):
            raise Gone(f"{base}/{entry[:32]}.narinfo refers to {reference!r}")
    return references, size


def main(base, roots):
    base = base.rstrip("/")
    for root in roots:
        if not STORE_PATH.fullmatch(root):
            sys.exit(f"ERROR: not a store path: {root!r}")
    seen = set(roots)
    gone, unasked, total = [], [], 0
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        running = {pool.submit(check, base, path): path for path in seen}
        while running:
            done, _ = concurrent.futures.wait(
                running, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for work in done:
                path = running.pop(work)
                try:
                    references, size = work.result()
                except Gone as error:
                    gone.append(f"{path} ({error})")
                    continue
                except Exception as error:  # noqa: BLE001 - reported below, by name
                    unasked.append(f"{path} ({error})")
                    continue
                total += size
                for reference in references:
                    if reference not in seen:
                        seen.add(reference)
                        running[pool.submit(check, base, reference)] = reference
    for title, paths in (("GONE", gone), ("COULD NOT ASK", unasked)):
        for path in sorted(paths):
            print(f"    {title}  {path}", file=sys.stderr)
    print(f"    {len(seen)} paths, {total} bytes fetched from {base}")
    return 1 if gone else 2 if unasked else 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2:]))
