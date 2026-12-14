"""Opt-in settings and adapters for the existing five multimodality steps."""

import base64
import functools
import mimetypes
import os
import subprocess
import tempfile
from pathlib import Path

from multimodality.qwencloud import QwenCloudError

PROFILES = {
    "roihu": ("vllm", "ollama"),
    "noopunk": ("qwen", "qwen"),
    "laskin": ("skip", "ollama"),
    "ollama-cloud": ("skip", "ollama-cloud"),
}
MODELS = {
    "vllm": "Qwen/Qwen3-VL-32B-Instruct",
    "ollama": "qwen3:8b",
    "qwen": "qwen3-vl-plus",
    "ollama-cloud": "gpt-oss:120b",
}


def profile():
    name = os.getenv("MSS_PROFILE", "")
    if name and name not in PROFILES:
        raise ValueError("Invalid MSS_PROFILE")
    return name


def provider(step):
    return PROFILES[profile()][0 if step in (2, 3) else 1]


def text_only():
    return bool(profile()) and provider(2) == "skip"


def cloud():
    return bool(profile()) and provider(4) in {"qwen", "ollama-cloud"}


def prompt(step):
    return (
        (Path(__file__).parent / "minimal_prompts" / f"{step}.md")
        .read_text(encoding="utf8")
        .strip()
    )


def frame_path(output):
    return output.with_suffix(".frame-1s.jpg")


def extract(video, output):
    target = frame_path(output)
    target.unlink(missing_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            image = Path(tmp) / "one.jpg"
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-i",
                    str(video),
                    "-ss",
                    "1.000",
                    "-frames:v",
                    "1",
                    str(image),
                ],
                check=True,
                timeout=90,
                capture_output=True,
            )
            if image.exists() and image.stat().st_size:
                image.replace(target)
                return str(target)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


@functools.lru_cache(maxsize=1)
def whisper_model(name):
    import whisper

    return whisper.load_model(name)


def whisper_local(path):
    try:
        result = whisper_model(os.getenv("MSS_WHISPER", "small")).transcribe(
            str(path), fp16=False
        )
        return {
            "transcripts": "\n".join(
                f"[{s['start']:.2f}-{s['end']:.2f}s] {s['text']}"
                for s in result["segments"]
            )
        }
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise RuntimeError("Local Whisper unavailable or audio unreadable") from exc


def complete(step, default, system, user, model=None, media=None):
    service = provider(step)
    if service == "skip":
        raise QwenCloudError("Text-only profile cannot process media")
    if cloud() and os.getenv("MSS_CLOUD_APPROVED") != "1":
        raise QwenCloudError("Requires a pre-screened, approved cloud batch")
    model = model or os.getenv(f"MSS_MODEL_{step}") or MODELS[service]
    if service == "qwen":
        if media:
            return default(media, system_prompt=system, user_prompt=user, model=model)
        return default(system, user, model=model)
    import requests

    headers = {}
    if service == "ollama-cloud":
        url = "https://ollama.com/api/chat"
        headers["Authorization"] = "Bearer " + os.environ["OLLAMA_API_KEY"]
    else:
        port = int(
            os.getenv("MSS_VLLM_PORT", "8000")
            if service == "vllm"
            else os.getenv("MSS_OLLAMA_PORT", "11434")
        )
        url = f"http://127.0.0.1:{port}" + (
            "/v1/chat/completions" if service == "vllm" else "/api/chat"
        )
        if "cloud" in model.lower():
            raise QwenCloudError("Cloud model on a local route")
    content = user
    if media:
        kind = "video_url" if step == 2 else "image_url"
        mime = mimetypes.guess_type(str(media))[0]
        data = base64.b64encode(media.read_bytes()).decode()
        content = [
            {"type": "text", "text": user},
            {"type": kind, kind: {"url": f"data:{mime};base64,{data}"}},
        ]
    body = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ],
    }
    if step == 5:
        body["format"] = "json"
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                url,
                json=body,
                headers=headers,
                timeout=(10, 600),
                allow_redirects=False,
            )
            response.raise_for_status()
            result = response.json()
            answer = (result["choices"][0] if service == "vllm" else result)["message"][
                "content"
            ]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("empty")
            return answer
    except (
        requests.RequestException,
        KeyError,
        IndexError,
        ValueError,
        TypeError,
    ) as exc:
        raise QwenCloudError("MSS provider failed; no fallback") from exc


def blocked(directory):
    if (directory / "MSS_SKIP_MEDIA").exists():
        return True
    if text_only() and directory.is_dir():
        from multimodality.step_1_preprocess import kind_of

        if any(kind_of(p) in {"video", "audio", "image"} for p in directory.iterdir()):
            return True
    if cloud():
        import json

        from multimodality.researcher import is_restricted_ep24

        path = directory / "metadata.json"
        if not path.exists() or (directory / "CLOUD_GATED.txt").exists():
            return True
        meta = json.loads(path.read_text(encoding="utf8"))
        return (
            is_restricted_ep24(meta)
            or meta.get("cloud_approved") is not True
            and meta.get("cloud_approved") != "true"
            or any(
                word in json.dumps(meta).lower()
                for word in ("mobile", "ep24", "ep2024", "restricted")
            )
        )
    return False
