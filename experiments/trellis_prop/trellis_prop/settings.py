"""Project settings and the input contract shared by the MCP server and workers."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import json
from pathlib import Path
import re


GPU_UUID = re.compile(r"GPU-[0-9a-fA-F-]{36}")
ASSET_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
MODEL_ID = re.compile(r"[^/\s#]+(?:/[^/\s#]+)+(?:#[^/\s#]+)?")
RESOLUTIONS = ("512", "1024", "1024_cascade", "1536_cascade")
PIVOTS = ("floor_center", "center")
SAMPLER_STAGES = {
    "structure": "sparse_structure_sampler_params",
    "shape": "shape_slat_sampler_params",
    "texture": "tex_slat_sampler_params",
}
SAMPLER_LIMITS = {
    "steps": ("integer", 1, 50),
    "guidance_strength": ("number", 1, 10),
    "guidance_rescale": ("number", 0, 1),
    "rescale_t": ("number", 1, 6),
}
GENERATION_LIMITS = {
    "raw_triangle_budget": (1000, 1_000_000),
    "texture_size": (256, 4096),
    "max_num_tokens": (1024, 262_144),
}
PREVIEW_LIMITS = {"preview_resolution": (128, 1024), "preview_samples": (1, 64)}
QUALITY_PRESETS = {
    "preview": {"resolution": "512", "triangle_budget": 25_000},
    "high": {
        "resolution": "1024_cascade", "raw_triangle_budget": 300_000, "triangle_budget": 100_000,
        "texture_size": 2048, "max_num_tokens": 49_152, "preview_resolution": 768, "preview_samples": 16,
    },
    "max": {
        "resolution": "1536_cascade", "raw_triangle_budget": 1_000_000, "triangle_budget": 500_000,
        "texture_size": 4096, "max_num_tokens": 98_304, "preview_resolution": 1024, "preview_samples": 24,
    },
}
PRESET_SAMPLER_STEPS = {"high": 16, "max": 24}


class InputError(ValueError):
    """An input or project setting the operator can correct."""


def integer(value, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"{name} must be an integer between {minimum} and {maximum}")
    return value


@dataclass(frozen=True)
class TrellisSettings:
    python: str | None = None
    source_dir: str | None = None
    model_revision: str | None = None
    weights_dir: str | None = None
    gpu_uuid: str | None = None
    min_free_mib: int = 22528
    raw_triangle_budget: int = 150000
    texture_size: int = 1024
    low_vram: bool = True
    timeout_sec: int = 1800
    fallback_gpu_uuids: tuple[str, ...] = ()


@dataclass(frozen=True)
class BlenderSettings:
    port: int = 19876
    resolution: int = 480
    samples: int = 8
    timeout_sec: int = 300


@dataclass(frozen=True)
class ImageSettings:
    endpoint: str | None = None
    model: str = ""
    api_key_env: str | None = None
    size: str = "1024x1024"
    timeout_sec: int = 120
    provider: str = "http"
    python: str | None = None
    source_dir: str | None = None
    gpu_uuid: str | None = None

    def validate(self) -> None:
        if not isinstance(self.model, str) or not self.model.strip():
            raise InputError("image_backend.model must be configured")
        if not isinstance(self.size, str) or not re.fullmatch(r"\d{2,4}x\d{2,4}", self.size):
            raise InputError("image_backend.size must be WIDTHxHEIGHT")
        if self.provider == "comfy_sdxl":
            if self.endpoint is not None or self.api_key_env is not None:
                raise InputError("comfy_sdxl uses local weights and does not take HTTP settings")
            for name in ("python", "source_dir"):
                path = getattr(self, name)
                if not isinstance(path, str) or not Path(path).is_absolute():
                    raise InputError(f"image_backend.{name} must be an absolute path for comfy_sdxl")
            if self.gpu_uuid is not None and (not isinstance(self.gpu_uuid, str) or not GPU_UUID.fullmatch(self.gpu_uuid)):
                raise InputError("image_backend.gpu_uuid must be an NVIDIA GPU UUID or null for CPU")
            if Path(self.model).name != self.model or not self.model.endswith(".safetensors"):
                raise InputError("image_backend.model must name a local .safetensors checkpoint")
            if any(value % 8 or not 256 <= value <= 1536 for value in map(int, self.size.split("x"))):
                raise InputError("ComfyUI image dimensions must be multiples of 8 from 256 to 1536")
            integer(self.timeout_sec, "image_backend.timeout_sec", 1, 7200)
            return
        if self.provider != "http":
            raise InputError("image_backend.provider must be http or comfy_sdxl")
        from urllib.parse import urlsplit

        if not isinstance(self.endpoint, str):
            raise InputError("image_backend.endpoint must be a URL")
        endpoint = urlsplit(self.endpoint)
        if endpoint.scheme not in {"http", "https"} or not endpoint.netloc or endpoint.username or endpoint.password:
            raise InputError("image_backend.endpoint must be an HTTP(S) URL without credentials")
        if self.api_key_env is not None and (not isinstance(self.api_key_env, str)
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.api_key_env)):
            raise InputError("image_backend.api_key_env must be an environment variable name")
        if self.api_key_env and endpoint.scheme == "http" and endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise InputError("Use HTTPS when sending an image backend API key to another host")
        integer(self.timeout_sec, "image_backend.timeout_sec", 1, 600)


def _section(config, name: str, cls):
    values = config.get(name, {})
    if not isinstance(values, dict):
        raise InputError(f"{name} must be a JSON object")
    unknown = values.keys() - {f.name for f in fields(cls)}
    if unknown:
        raise InputError(f"Unknown {name} settings: {', '.join(sorted(unknown))}")
    try:
        return cls(**values)
    except TypeError as exc:
        raise InputError(f"Incomplete {name} settings: {exc}") from exc


@dataclass(frozen=True)
class Settings:
    project: Path
    queue: Path
    trellis: TrellisSettings
    blender: BlenderSettings
    image_backend: ImageSettings | None
    review_timeout_sec: int
    text_quality: str | None = None

    @classmethod
    def load(cls, project: Path) -> Settings:
        project = project.resolve()
        path = project / ".opencode" / "trellis-prop.json"
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            config = {}
        if not isinstance(config, dict):
            raise InputError("trellis-prop.json must contain an object")
        unknown = config.keys() - {"queue_dir", "trellis", "blender", "image_backend", "review_timeout_sec", "text_quality"}
        if unknown:
            raise InputError(f"Unknown project settings: {', '.join(sorted(unknown))}")
        queue = config.get("queue_dir", "output/trellis-props")
        if not isinstance(queue, str) or not queue.strip():
            raise InputError("queue_dir must be a nonempty path")
        trellis = _section(config, "trellis", TrellisSettings)
        for key in ("python", "source_dir", "weights_dir", "model_revision", "gpu_uuid"):
            value = getattr(trellis, key)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise InputError(f"trellis.{key} must be a nonempty string or null")
        if trellis.gpu_uuid and not GPU_UUID.fullmatch(trellis.gpu_uuid):
            raise InputError("trellis.gpu_uuid must be an NVIDIA GPU UUID")
        alternates = trellis.fallback_gpu_uuids
        if not isinstance(alternates, (list, tuple)) or any(
                not isinstance(device, str) or not GPU_UUID.fullmatch(device) for device in alternates):
            raise InputError("trellis.fallback_gpu_uuids must be a list of NVIDIA GPU UUIDs")
        if len(set(alternates)) != len(alternates) or trellis.gpu_uuid in alternates:
            raise InputError("Each configured GPU UUID must appear only once")
        trellis = replace(trellis, fallback_gpu_uuids=tuple(alternates))
        if trellis.weights_dir and trellis.model_revision:
            raise InputError("Configure either a local weights_dir or a Hugging Face model_revision")
        integer(trellis.min_free_mib, "trellis.min_free_mib", 1024, 200000)
        for key in ("raw_triangle_budget", "texture_size"):
            integer(getattr(trellis, key), f"trellis.{key}", *GENERATION_LIMITS[key])
        if type(trellis.low_vram) is not bool:
            raise InputError("trellis.low_vram must be a boolean")
        integer(trellis.timeout_sec, "trellis.timeout_sec", 10, 7200)
        blender = _section(config, "blender", BlenderSettings)
        integer(blender.port, "blender.port", 1024, 65535)
        if blender.port == 9876:
            raise InputError("Choose a dedicated Blender port other than the default interactive port 9876")
        integer(blender.resolution, "blender.resolution", 128, 1024)
        integer(blender.samples, "blender.samples", 1, 64)
        integer(blender.timeout_sec, "blender.timeout_sec", 10, 1800)
        image = None if config.get("image_backend") is None else _section(config, "image_backend", ImageSettings)
        if image:
            image.validate()
        text_quality = config.get("text_quality")
        if text_quality is not None and (not isinstance(text_quality, str) or text_quality not in QUALITY_PRESETS):
            raise InputError(f"text_quality must be one of {', '.join(QUALITY_PRESETS)}")
        return cls(project, (project / Path(queue).expanduser()).resolve(), trellis, blender, image,
                   integer(config.get("review_timeout_sec", 180), "review_timeout_sec", 10, 900), text_quality)

    def reference_path(self, path: str) -> Path:
        if not isinstance(path, str) or not path.strip():
            raise InputError("image_path must name a project image")
        candidate = (self.project / path).resolve()
        if not candidate.is_relative_to(self.project) or not candidate.is_file():
            raise InputError("image_path must be an existing file inside the project")
        return candidate


@dataclass(frozen=True)
class AssetRequest:
    asset_name: str
    prompt: str = ""
    height_m: float | None = None
    pivot: str = "floor_center"
    triangle_budget: int | None = None
    resolution: str | None = None
    seed: int = 42
    reviewer_model: str | None = None
    quality: str | None = None
    raw_triangle_budget: int | None = None
    texture_size: int | None = None
    max_num_tokens: int | None = None
    sampler: dict | None = None
    remesh: bool | None = None
    low_vram: bool | None = None
    preview_resolution: int | None = None
    preview_samples: int | None = None

    def __post_init__(self):
        if not isinstance(self.asset_name, str) or not ASSET_NAME.fullmatch(self.asset_name):
            raise InputError("asset_name must use 1–64 ASCII letters, numbers, underscores or hyphens")
        if not isinstance(self.prompt, str) or len(self.prompt) > 6000:
            raise InputError("prompt must be text of at most 6000 characters")
        if self.height_m is not None:
            if type(self.height_m) not in (int, float) or not 0.001 <= self.height_m <= 1000:
                raise InputError("height_m must be between 0.001 and 1000 meters")
        if self.pivot not in PIVOTS:
            raise InputError("pivot must be floor_center or center")
        if self.quality is not None and (not isinstance(self.quality, str) or self.quality not in QUALITY_PRESETS):
            raise InputError(f"quality must be one of {', '.join(QUALITY_PRESETS)}")
        preset = QUALITY_PRESETS[self.quality or "preview"]
        for name, value in preset.items():
            if getattr(self, name) is None:
                object.__setattr__(self, name, value)
        integer(self.triangle_budget, "triangle_budget", 4, 1000000)
        if self.resolution not in RESOLUTIONS:
            raise InputError(f"resolution must be one of {', '.join(RESOLUTIONS)}")
        integer(self.seed, "seed", 0, 4294967295)
        for name, limits in (GENERATION_LIMITS | PREVIEW_LIMITS).items():
            value = getattr(self, name)
            if value is not None:
                integer(value, name, *limits)
        for name in ("remesh", "low_vram"):
            value = getattr(self, name)
            if value is not None and type(value) is not bool:
                raise InputError(f"{name} must be a boolean")
        object.__setattr__(self, "sampler", self._sampler_settings())
        if self.reviewer_model is not None and (
            not isinstance(self.reviewer_model, str) or not MODEL_ID.fullmatch(self.reviewer_model)
        ):
            raise InputError("reviewer_model must be an OpenCode provider/model ID")

    def _sampler_settings(self) -> dict:
        values = {} if self.sampler is None else self.sampler
        if not isinstance(values, dict) or values.keys() - SAMPLER_STAGES.keys():
            raise InputError(f"sampler must contain only {', '.join(SAMPLER_STAGES)}")
        steps = PRESET_SAMPLER_STEPS.get(self.quality)
        result = {stage: {"steps": steps} for stage in SAMPLER_STAGES} if steps is not None else {}
        for stage, options in values.items():
            if not isinstance(options, dict) or options.keys() - SAMPLER_LIMITS.keys():
                raise InputError(f"Unknown sampler.{stage} settings")
            for name, value in options.items():
                kind, minimum, maximum = SAMPLER_LIMITS[name]
                field = f"sampler.{stage}.{name}"
                if kind == "integer":
                    integer(value, field, minimum, maximum)
                elif type(value) not in (int, float) or not minimum <= value <= maximum:
                    raise InputError(f"{field} must be a number between {minimum} and {maximum}")
            result.setdefault(stage, {}).update(options)
        return result
