# Local GPU Inference: CPU vs. Radeon DirectML

**Status: verified on a Windows laptop.** This module tests local inference, not Kubernetes GPU scheduling, accelerator training, or RDMA.

## Question and decision

Can the integrated Radeon GPU run a real model, produce the same result as the CPU, and improve latency or throughput? **DirectML worked and predictions agreed. For MobileNetV2 at the tested batch sizes, use CPU on this laptop.**

```mermaid
flowchart LR
    A[JPEG] --> B[Pillow resize and crop]
    B --> C[NumPy RGB tensor]
    C --> D[ONNX Runtime CPU]
    C --> E[ONNX Runtime DirectML]
    E --> F[Integrated Radeon]
    D --> G[Predictions, timing and profile]
    F --> G
```

## Environment

| Component | Observed value |
|---|---|
| Host processor | AMD Ryzen 7 7730U |
| GPU | Integrated AMD Radeon Graphics; Windows driver 31.0.21924.4004 |
| Python | 3.13, isolated virtual environment |
| Runtime and tools | onnxruntime-directml 1.24.4, onnx 1.24.0, NumPy 2.5.5, Pillow 13.0.0 |
| Real model | ONNX Model Zoo MobileNetV2 (opset 12), ImageNet classification |

ONNX is the model format. ONNX Runtime executes it. DirectML is the Windows GPU backend. Pillow decodes and transforms the image; NumPy builds the input tensor and calculates statistics.

## Validation sequence

1. **Discover the providers.** Both `CPUExecutionProvider` and `DmlExecutionProvider` were listed. Availability alone is not execution evidence.
2. **Prove execution with known output.** Multiply two 512×512 matrices filled with ones. Every output cell must equal 512. Both providers passed and the runtime profile identified the requested execution provider.
3. **Benchmark the synthetic workload.** Time 50 calls after five warm-ups at each size. Keep first inference call separate; it excludes session creation.
4. **Run an actual model.** Use the same normalized, center-cropped 224×224 RGB tensor for both backends. Compare the top three ImageNet predictions, and time 30 calls after five warm-ups. Profile a separate call to avoid putting profiling in the timed path.
5. **Check if batching changes the decision.** Specialize MobileNetV2’s symbolic batch dimension to 1, 4 and 8. Repeat the same sample photo for controlled throughput measurements and compare top-1 for every item. Time 20 calls after five warm-ups at each size. Report effective throughput as batch size divided by median batch latency.

### Matrix workload

| Size | CPU first / p50 / p95 (ms) | DirectML first / p50 / p95 (ms) |
|---|---:|---:|
| 512×512 | 1.21 / 0.70 / 0.92 | 11.62 / 1.87 / 3.55 |
| 2048×2048 | 60.44 / 53.88 / 80.37 | 177.35 / 71.03 / 80.51 |

### MobileNetV2: single photo

| Backend | First call (ms) | p50 (ms) | p95 (ms) | Profile events by backend |
|---|---:|---:|---:|---|
| CPU | 6.27 | 3.78 | 4.52 | 61 CPU |
| DirectML with CPU assignment | 2,187.38 | 9.36 | 14.90 | 101 DirectML, 3 CPU |

Both runs returned **Samoyed, Pomeranian, keeshond** in that order. ONNX Runtime reported some CPU assignments in the DirectML session. The profile confirms this was mixed execution, not total fallback. Event counts are not layer counts or runtime shares. The first-call spike was observed, but its cause was not isolated.

### MobileNetV2: batched inference

| Batch | CPU p50 / p95 (ms) | DirectML p50 / p95 (ms) | CPU photos/s | DirectML photos/s |
|---|---:|---:|---:|---:|
| 1 | 3.97 / 4.31 | 6.86 / 12.21 | 251.9 | 145.7 |
| 4 | 22.18 / 24.72 | 31.79 / 35.69 | 180.3 | 125.8 |
| 8 | 52.47 / 58.87 | 69.64 / 73.44 | 152.5 | 114.9 |

All top predictions agreed. The separately profiled eight-photo call recorded one DirectML event. Profiling granularity can vary with graph partitioning and optimization; do not compare raw event counts across sessions. The batch experiment is a separate run, so its batch-one numbers are not expected to match the earlier single-photo session exactly.

![Measured CPU and Radeon throughput at batches 1, 4 and 8](gpu-throughput.png)

## What this proves and what it does not

- CPU was about 2.5× faster at median latency in the original single-photo run. In the batch sweep, CPU led in throughput at every size. The gap narrowed for larger batches, but GPU throughput did not improve.
- The timed interval starts at model invocation with preprocessed host inputs and ends when it returns the outputs. This is not just GPU kernel time or full image-to-response service latency.
- These are measurements from one laptop, one model, and controlled inputs. They do not establish what a discrete accelerator, another runtime, or a larger model would do.
- Next module: [Lab 7 software RoCEv2](../07-soft-rocev2/README.md) and [Linux RXE](https://github.com/linux-rdma/rdma-core/blob/master/Documentation/rxe.md) host-memory RDMA between two VMs. This is distinct from hardware RoCEv2, InfiniBand, GPUDirect RDMA, and multi-node NCCL.

## Reproduce on Windows

From the lab directory in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install onnxruntime-directml==1.24.4 onnx==1.24.0 numpy==2.5.5 Pillow==13.0.0
.\.venv\Scripts\python.exe -c "import onnxruntime as ort; print(ort.get_available_providers())"
Invoke-WebRequest 'https://media.githubusercontent.com/media/onnx/models/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx' -OutFile mobilenetv2.onnx
Invoke-WebRequest 'https://raw.githubusercontent.com/pytorch/hub/master/images/dog.jpg' -OutFile dog.jpg
Invoke-WebRequest 'https://raw.githubusercontent.com/pytorch/hub/master/imagenet_classes.txt' -OutFile labels.txt
```

Preprocess in RGB: resize the shorter edge to 256 pixels, center crop to 224×224, scale to [0,1], and normalize with the upstream model's RGB mean and standard deviation. Arrange the float32 tensor as NCHW. For DirectML use sequential execution and disable memory-pattern optimization. For an auditable comparison, save the script and sanitized console outputs alongside the module. Do not commit the virtual environment, downloaded assets, or unsanitized profiles.

## Upstream assets

- [ONNX Model Zoo: MobileNetV2 model and preprocessing](https://github.com/onnx/models/blob/main/validated/vision/classification/mobilenet/README.md)
- [PyTorch Hub: example image and ImageNet labels](https://github.com/pytorch/hub/blob/master/pytorch_vision_mobilenet_v2.md)
- [ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html)
