import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper

n = 512
def tensor(name):
    return helper.make_tensor_value_info(name, TensorProto.FLOAT, [n, n])

graph = helper.make_graph(
    [helper.make_node("MatMul", ["A", "B"], ["C"], name="LabMatMul")],
    "gpu_smoke_test", [tensor("A"), tensor("B")], [tensor("C")]
)
model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
model.ir_version = 8
onnx.checker.check_model(model)
onnx.save(model, "matmul.onnx")

inputs = {name: np.ones((n, n), dtype=np.float32) for name in ("A", "B")}
for requested in ("CPUExecutionProvider", "DmlExecutionProvider"):
    options = ort.SessionOptions()
    options.enable_profiling = True
    options.enable_mem_pattern = False
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession("matmul.onnx", options, providers=[requested])
    result = session.run(["C"], inputs)[0]
    profile = json.loads(Path(session.end_profiling()).read_text(encoding="utf-8"))
    actual = sorted({e["args"]["provider"] for e in profile
                     if e.get("cat") == "Node" and "provider" in e.get("args", {})})
    print(f"Requested: {requested} | Executed by: {actual} | Correct: {np.all(result == n)}")
