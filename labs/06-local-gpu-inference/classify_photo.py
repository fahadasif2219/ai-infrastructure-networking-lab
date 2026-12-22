import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort
from PIL import Image

# Resize the short edge to 256, then take a 224 x 224 center crop.
with Image.open("dog.jpg") as source:
    image = source.convert("RGB")
w, h = image.size
scale = 256 / min(w, h)
image = image.resize((round(w * scale), round(h * scale)), Image.Resampling.BILINEAR)
left, top = (image.width - 224) // 2, (image.height - 224) // 2
image = image.crop((left, top, left + 224, top + 224))
pixels = np.asarray(image, dtype=np.float32) / 255
mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
batch = np.ascontiguousarray(((pixels - mean) / std).transpose(2, 0, 1)[None])
labels = Path("labels.txt").read_text(encoding="utf-8").splitlines()

def open_model(provider, profile=False):
    options = ort.SessionOptions()
    options.enable_profiling = profile
    options.enable_mem_pattern = False
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession("mobilenetv2.onnx", options, providers=[provider])
    if session.get_providers()[0] != provider:
        raise RuntimeError(f"{provider} did not initialize")
    session.disable_fallback()
    return session, {session.get_inputs()[0].name: batch}

winners = []
for provider in ("CPUExecutionProvider", "DmlExecutionProvider"):
    session, feed = open_model(provider)
    t = perf_counter()
    scores = session.run(None, feed)[0].ravel()
    first = (perf_counter() - t) * 1000
    if scores.size != len(labels):
        raise ValueError(f"Model has {scores.size} scores, but {len(labels)} labels")
    top3 = np.argsort(scores)[-3:][::-1]
    winners.append(int(top3[0]))

    for _ in range(5):
        session.run(None, feed)
    timings = []
    for _ in range(30):
        t = perf_counter()
        session.run(None, feed)
        timings.append((perf_counter() - t) * 1000)
    p50, p95 = np.percentile(timings, [50, 95])
    del session

    profiled, feed = open_model(provider, profile=True)
    profiled.run(None, feed)
    events = json.loads(Path(profiled.end_profiling()).read_text(encoding="utf-8"))
    backends = Counter(e["args"]["provider"] for e in events
                       if e.get("cat") == "Node" and "provider" in e.get("args", {}))
    del profiled
    print(f"{provider} | top 3: {', '.join(labels[i] for i in top3)}")
    print(f"  first={first:.2f} ms | p50={p50:.2f} ms | p95={p95:.2f} ms | profile={dict(backends)}")
print(f"Same top prediction: {winners[0] == winners[1]}")
