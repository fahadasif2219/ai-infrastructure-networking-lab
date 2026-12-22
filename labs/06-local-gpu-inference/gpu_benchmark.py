from time import perf_counter

import numpy as np
import onnx
import onnxruntime as ort

for n in (512, 2048):
    model = onnx.load("matmul.onnx")
    for tensor in [*model.graph.input, *model.graph.output]:
        for dim in tensor.type.tensor_type.shape.dim:
            dim.dim_value = n
    onnx.checker.check_model(model)
    arr = np.ones((n, n), dtype=np.float32)
    inputs = {"A": arr, "B": arr}

    for provider in ("CPUExecutionProvider", "DmlExecutionProvider"):
        options = ort.SessionOptions()
        options.enable_mem_pattern = False
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        if provider == "DmlExecutionProvider":
            options.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
        session = ort.InferenceSession(
            model.SerializeToString(), options, providers=[provider]
        )
        if session.get_providers()[0] != provider:
            raise RuntimeError(f"Requested backend unavailable: {provider}")
        session.disable_fallback()

        t = perf_counter()
        result = session.run(None, inputs)[0]
        first = (perf_counter() - t) * 1000
        if not np.all(result == n):
            raise RuntimeError(f"Wrong answer: {provider}, size {n}")

        for _ in range(5):
            session.run(None, inputs)
        samples = []
        for _ in range(50):
            t = perf_counter()
            session.run(None, inputs)
            samples.append((perf_counter() - t) * 1000)
        p50, p95 = np.percentile(samples, [50, 95])
        print(f"{n}x{n} | {provider} | first={first:.2f} ms | p50={p50:.2f} ms | p95={p95:.2f} ms")
