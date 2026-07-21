"""JPEG encoding helpers kept separate for timing and future buffer reuse."""

import time


def encode_jpeg(img, quality):
    started = time.time()
    encoded = img.to_jpeg(quality=quality)
    payload = bytes(encoded.to_bytes())
    return payload, (time.time() - started) * 1000.0

