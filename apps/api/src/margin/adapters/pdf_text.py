"""One short-lived parser per bounded upload. No credentials inherited."""

import io
import os
import resource
import sys
import threading
import time


def monitor_memory() -> None:
    # Darwin does not support setting RLIMIT_AS. Its peak RSS is in bytes.
    while True:
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 384 * 1024**2:
            os._exit(1)
        time.sleep(0.02)


def extract() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    if sys.platform != "darwin":
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
    else:
        threading.Thread(target=monitor_memory, daemon=True).start()
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(2 * 1024**2)), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 5:
        raise ValueError
    for page in reader.pages:
        text = page.extract_text()
        if len(text) > 16000:
            raise ValueError
        print(text)


if __name__ == "__main__":
    extract()
