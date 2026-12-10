# ZeroGPU Gradio Spaces (`zero-a10g`)

ZeroGPU attaches a GPU to a Gradio Space only while a `@spaces.GPU` function
runs. `zero-a10g` is the legacy flavor ID; the backing GPU changes over time
(currently an NVIDIA RTX PRO 6000 Blackwell slice). Authoritative limits,
quotas and supported versions: https://huggingface.co/docs/hub/spaces-zerogpu

## Who can use it

- Gradio SDK only. Static and Docker Spaces cannot run on ZeroGPU.
- Free personal accounts in good standing (verified email, account older than
  30 days) can host up to 2 ZeroGPU Spaces; PRO accounts 10; Team/Enterprise
  organizations 50. If creation is refused for plan or cap reasons, offer a
  Static Space instead.
- Hosting is free for the owner. Each visitor spends their own daily ZeroGPU
  quota, so short declared durations matter.

## Minimal app

```python
import spaces            # MUST be imported before torch or any CUDA-touching library
import torch
import gradio as gr
from transformers import pipeline

pipe = pipeline("image-to-text", model="OWNER/MODEL", torch_dtype=torch.bfloat16, device="cuda")

@spaces.GPU(duration=30)
def caption(image):
    """Describe an image in one sentence."""
    return pipe(image)[0]["generated_text"]

gr.Interface(fn=caption, inputs=gr.Image(type="pil"), outputs=gr.Text()).launch(mcp_server=True)
```

## Rules

1. **`import spaces` first.** It patches `torch.cuda`; if CUDA initialises
   earlier the app fails with `CUDA has been initialized before importing the
   spaces package`.
2. **Load models at module scope and move them with `.to("cuda")`** (or
   `device="cuda"`). ZeroGPU intercepts this, offloads the weights and streams
   them into VRAM on the first GPU call. Do not lazy-load inside the decorated
   function, do not use integer device IDs (`.to(0)`), and prefer
   `.to("cuda")` over `device_map="cuda"` for plain `from_pretrained` loads.
3. **Decorate the function Gradio actually binds** (the `fn=` of the event or
   Interface). Otherwise startup fails with `No @spaces.GPU function detected`.
   At least one decorated function is required.
4. **Declare a realistic `duration`** (default 60 s). The scheduler compares
   the declared duration against the visitor's remaining quota, so an inflated
   value fails calls early and queues them later. Use a callable
   (`duration=estimate`, accepting `*args, **kwargs`) for input-dependent work.
   `size="xlarge"` (full GPU) costs 2x quota; keep the default `large` unless
   the model does not fit.
5. **Return CPU data only.** Arguments and results cross a process boundary by
   pickle: return `tensor.cpu()`, numpy arrays, PIL images or file paths, never
   CUDA tensors (the call hangs) or unpicklable objects.
6. **Handlers run concurrently.** No mutable globals, no fixed output paths
   (use `tempfile`); read-only models and tokenizers are fine.
7. **No `torch.compile`** (use AoTI if compilation is needed) and no
   multiprocessing pools inside `@spaces.GPU` (threads are fine).

## Dependencies

- `README.md`: pin `python_version: "3.12"`.
- `requirements.txt`: never list `spaces` or `gradio`. Leave `torch`
  unpinned; if a dependency forces a pin, ZeroGPU accepts only `2.8.0`,
  `2.9.1`, `2.10.0` or `2.11.0` (anything else is a `CONFIG_ERROR`), and
  `torchvision`/`torchaudio` must match.
- The build image has no `nvcc`: CUDA extensions (e.g. `flash-attn`) must come
  from prebuilt wheels matching the runtime's torch, CUDA and Python tags.
  Default to PyTorch SDPA attention.

## Errors seen by visitors

| Message | Meaning |
|---------|---------|
| `ZeroGPU illegal duration` | Declared duration exceeds the visitor's per-call cap: lower `duration`. |
| `ZeroGPU quota exceeded` | Visitor's remaining quota < declared duration: wait, sign in, or lower `duration`. |
| `GPU task aborted` | The worker crashed (often an unsupported kernel or OOM); check the Space logs. |
