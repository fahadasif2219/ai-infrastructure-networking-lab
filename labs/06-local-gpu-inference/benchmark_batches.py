import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort
from PIL import Image

with Image.open("dog.jpg") as source:
    image = source.convert("RGB")
w, h = image.size
scale = 256 / min(w, h)
image = image.resize((round(w * scale), round(h * scale)), Image.Resampling.BILINEAR)
x, y = (image.width - 224) // 2, (image.height - 224) // 2
pixels = np.asarray(image.crop((x, y, x + 224, y + 224)), dtype=np.float32) / 255
mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
photo = ((pixels - mean) / std).transpose(2, 0, 1)[None]
labels = Path("labels.txt").read_text(encoding="utf-8").splitlines()

def open_model(provider, n, profile=False):
    opts = ort.SessionOptions()
    opts.enable_mem_pattern = False
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_profiling = profile
    opts.add_free_dimension_override_by_name("batch_size", n)
    s = ort.InferenceSession("mobilenetv2.onnx", opts, providers=[provider])
    if s.get_providers()[0] != provider:
        raise RuntimeError(f"{provider} did not initialize")
    s.disable_fallback()
    return s

for n in (1, 4, 8):
    batch = np.ascontiguousarray(np.repeat(photo, n, axis=0))
    predictions = []
    for provider in ("CPUExecutionProvider", "DmlExecutionProvider"):
        session = open_model(provider, n)
        feed = {session.get_inputs()[0].name: batch}
        for _ in range(5):
            scores = session.run(None, feed)[0]
        classes = scores.reshape(n, len(labels)).argmax(axis=1)
        predictions.append(classes)
        times = []
        for _ in range(20):
            start = perf_counter()
            session.run(None, feed)
            times.append((perf_counter() - start) * 1000)
        p50, p95 = np.percentile(times, [50, 95])
        del session
        print(f"batch={n} | {provider} | p50={p50:.2f} ms | p95={p95:.2f} ms | photos/s={n * 1000 / p50:.1f}")
    print(f"Top prediction: {labels[predictions[0][0]]} | all predictions agree: {np.array_equal(*predictions)}")

# Verify deployment of the largest batch outside the timed runs.
session = open_model("DmlExecutionProvider", 8, profile=True)
session.run(None, {session.get_inputs()[0].name: batch})
events = json.loads(Path(session.end_profiling()).read_text(encoding="utf-8"))
counts = Counter(e["args"]["provider"] for e in events
                 if e.get("cat") == "Node" and "provider" in e.get("args", {}))
print(f"Batch 8 profile: {dict(counts)}")
