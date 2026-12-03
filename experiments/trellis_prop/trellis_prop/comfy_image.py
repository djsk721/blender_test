"""One offline, prompt-only SDXL inference in the configured ComfyUI Python environment."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from .jobs import record_progress


def main() -> int:
    request = json.load(sys.stdin)
    attempt = Path(request["attempt"])
    device = request["device"]
    sys.path.insert(0, request["source"])
    sys.argv = ["comfy-image", "--offline", "--disable-pinned-memory", "--disable-async-offload",
                "--user-directory", str(attempt)]
    if device == "cpu":
        sys.argv.append("--cpu")
    else:
        sys.argv.extend(["--lowvram", "--disable-dynamic-vram", "--reserve-vram", "0.8"])
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.utils
    import nodes
    import torch
    from PIL import Image

    width, height = map(int, request["size"].split("x"))
    steps = 28
    torch.set_num_threads(min(8, torch.get_num_threads()))
    with torch.inference_mode():
        try:
            model, clip, vae = nodes.CheckpointLoaderSimple().load_checkpoint(request["model"])
            record_progress(attempt, "image_conditioning", f"Encoding the prompt on {device.upper()}")
            encode = nodes.CLIPTextEncode().encode
            positive, = encode(clip, request["prompt"] + ", single subject, entire subject in frame, "
                               "single view, clear silhouette, detailed 3D model, best quality")
            negative, = encode(clip, "cropped, close-up, out of frame, multiple views, multiple subjects, "
                               "collage, text, watermark, logo, scenery, extra limbs, worst quality, low quality")
            latent, = nodes.EmptyLatentImage().generate(width, height)

            def progress(current, total, preview=None, **kwargs):
                record_progress(attempt, "image_sampling", f"Concept diffusion on {device.upper()}: {current}/{total}")

            comfy.utils.set_progress_bar_global_hook(progress)
            progress(0, steps)
            samples, = nodes.KSampler().sample(model, request["seed"], steps, 7.0, "euler_ancestral",
                                               "normal", positive, negative, latent)
            comfy.utils.set_progress_bar_global_hook(None)
            record_progress(attempt, "image_decoding", f"Decoding the {width} × {height} concept")
            pixels, = nodes.VAEDecode().decode(vae, samples)
            image = pixels[0].clamp(0, 1).mul(255).round().to(torch.uint8).cpu().numpy()
            Image.fromarray(image).save(attempt / "concept.png")
        except torch.cuda.OutOfMemoryError:
            if device == "cuda":
                print("Insufficient CUDA memory, retrying the same image settings on CPU.", flush=True)
                return 75
            raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
