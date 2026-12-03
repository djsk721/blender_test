"""Configured HTTP image generation for the text entry point."""

from __future__ import annotations

import base64
import binascii
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .jobs import MAX_IMAGE_BYTES
from .settings import ImageSettings, InputError


class NoRedirect(HTTPRedirectHandler):
    """Use only the configured endpoint, including when a bearer token is present."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def generate_image(settings: ImageSettings, prompt: str) -> bytes:
    brief = ("Create a single original static 3D-prop concept as an image. "
             "Frame the whole prop in a three-quarter view on a clean background. "
             "Omit text, labels, background objects, and multi-view panels.\n\n" + prompt)
    body = json.dumps({"model": settings.model, "prompt": brief, "n": 1, "size": settings.size}).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if settings.api_key_env:
        key = os.environ.get(settings.api_key_env)
        if not key:
            raise InputError(f"Set {settings.api_key_env} for the configured image backend")
        headers["Authorization"] = f"Bearer {key}"
    request = Request(settings.endpoint, data=body, headers=headers, method="POST")
    limit = 4 * ((MAX_IMAGE_BYTES + 2) // 3) + 65536
    try:
        with build_opener(NoRedirect).open(request, timeout=settings.timeout_sec) as response:
            payload = response.read(limit + 1)
    except HTTPError as exc:
        raise InputError(f"Image backend returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise InputError("Image backend did not respond successfully") from exc
    if len(payload) > limit:
        raise InputError("Image backend response is too large")
    try:
        images = json.loads(payload)["data"]
        if len(images) != 1:
            raise ValueError("Expected one image")
        return base64.b64decode(images[0]["b64_json"], validate=True)
    except (KeyError, IndexError, TypeError, ValueError, binascii.Error) as exc:
        raise InputError("Image backend must return one image in data[0].b64_json") from exc
