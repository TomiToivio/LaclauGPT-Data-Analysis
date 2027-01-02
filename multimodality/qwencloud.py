"""Qwen Cloud client for the social semiotics module (issue #436).

Only what Step 1 needs: non-real-time speech recognition through the DashScope
native interface. Credentials, endpoint and model names are read from the
environment so nothing machine-specific is hardcoded:

- ``LACLAUGPT_QWENCLOUD_API_KEY`` (falls back to ``DASHSCOPE_API_KEY``)
- ``LACLAUGPT_QWENCLOUD_BASE_URL`` (falls back to ``DASHSCOPE_BASE_URL``;
  expected to end with ``/compatible-mode/v1`` like the OpenAI-compatible path)
- ``LACLAUGPT_QWENCLOUD_ASR_MODEL`` (default ``qwen-audio-3.0-asr-flash``)

Verified 2026-12-05 against the live Token Plan workspace (``token-plan.maas.
qwencloudapi.com``): ``Authorization: Bearer`` auth works, ``qwen3.8-flash``
chat works via the OpenAI-compatible endpoint, and the DashScope native
``aigc/multimodal-generation`` endpoint accepts base64 audio and returns the
documented ``sentence``/``words`` structure with timestamps. The ASR engine on
that workspace returned empty transcription for a synthetic probe, so callers
must treat an empty result as *reported by the service*, never as success.

The data URI form is used for local files; recordings longer than ~5 minutes
and OSS-only access are out of scope for Step 1 (documented in the issue).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_ASR_MODEL = "qwen-audio-3.0-asr-flash"
DEFAULT_CHAT_MODEL = "qwen3.8-flash"
DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
#: Largest 16 kHz mono WAV sent in one ASR request. Measured 2026-12-08: 9.92 MB
#: (13.2 MB as base64) is refused with HTTP 400, 1.9 MB (2.5 MB base64) is fine;
#: 4 MB of PCM is ~125 s of audio and stays well inside the accepted envelope.
DEFAULT_ASR_MAX_AUDIO_BYTES = 4_000_000


def _base_url() -> str:
    """Resolve the Qwen Cloud base URL from the environment."""
    return (
        os.getenv("LACLAUGPT_QWENCLOUD_BASE_URL")
        or os.getenv("DASHSCOPE_BASE_URL")
        or DEFAULT_BASE_URL
    ).rstrip("/")


def _api_key() -> str:
    key = os.getenv("LACLAUGPT_QWENCLOUD_API_KEY") or os.getenv("DASHSCOPE_API_KEY") or ""
    if not key:
        raise QwenCloudError(
            "No Qwen Cloud API key: set LACLAUGPT_QWENCLOUD_API_KEY or DASHSCOPE_API_KEY."
        )
    return key


class QwenCloudError(RuntimeError):
    """Raised when a Qwen Cloud call fails or returns an unusable result."""


@dataclass
class Word:
    """One recognised word with its position inside the audio."""

    text: str
    start_s: float | None = None
    end_s: float | None = None


@dataclass
class Sentence:
    """One recognised sentence with optional timing."""

    text: str
    begin_s: float | None = None
    end_s: float | None = None
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcription:
    """Parsed ASR result: full text plus sentence/word structure."""

    text: str
    sentences: list[Sentence] = field(default_factory=list)
    model: str = ""
    request_id: str = ""

    def as_readable_text(self) -> str:
        """Human-readable transcript, with timestamps where the model gave them."""
        if not self.sentences:
            return self.text or ""
        lines = []
        for sent in self.sentences:
            stamp = ""
            if sent.begin_s is not None and sent.end_s is not None:
                stamp = f"[{sent.begin_s:7.2f}s -> {sent.end_s:7.2f}s] "
            elif sent.begin_s is not None:
                stamp = f"[{sent.begin_s:7.2f}s] "
            lines.append(f"{stamp}{sent.text}")
        return "\n".join(lines)


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _time_scale(values: list[Any]) -> float:
    """Infer the timestamp unit from the response's raw times.

    The DashScope-native ASR models return ``begin_time``/``end_time`` in
    **milliseconds** (verified live 2026-12-05: an 8.31 s clip produced
    ``begin_time: 1240``), while some other backends return seconds. Seconds
    for a <=5-minute clip stay below 1000; milliseconds reach thousands, so a
    threshold heuristic is safe for the Step 1 scope and documented here.
    ``None`` and non-numeric values are ignored.
    """
    times = [t for t in (_as_float(v) for v in values) if t is not None]
    return 0.001 if (times and max(times) >= 1000.0) else 1.0


def _parse_response(payload: dict[str, Any], model: str) -> Transcription:
    """Parse the DashScope-native ASR response into a :class:`Transcription`.

    The service returns the same structure at the top level and under
    ``output``. Sentence-level timing lives in ``sentence`` (single) or
    ``sentences`` (list) with ``begin_time``/``end_time`` and optional
    ``words[].start``/``end``.
    """
    output_node = payload.get("output")
    node: dict[str, Any] = output_node if isinstance(output_node, dict) else payload
    text = str(node.get("text") or payload.get("text") or "")
    request_id = str(payload.get("request_id") or node.get("request_id") or "")

    sentences: list[Sentence] = []
    raw_sentences: list[Any] | None = node.get("sentences") or payload.get("sentences")
    single = node.get("sentence")
    if raw_sentences is None and isinstance(single, dict):
        # Single-sentence shape.
        raw_sentences = [single]

    for raw in raw_sentences or []:
        if not isinstance(raw, dict):
            continue
        raw_words = raw.get("words") or []
        scale = _time_scale(
            [raw.get("begin_time"), raw.get("end_time")]
            + [w.get("start") or w.get("begin_time") for w in raw_words if isinstance(w, dict)]
            + [w.get("end") or w.get("end_time") for w in raw_words if isinstance(w, dict)]
        )
        words = [
            Word(
                text=str(w.get("text") or w.get("word") or ""),
                start_s=_as_float(w.get("start") or w.get("begin_time")),
                end_s=_as_float(w.get("end") or w.get("end_time")),
            )
            for w in raw_words
            if isinstance(w, dict)
        ]
        for word in words:
            if word.start_s is not None:
                word.start_s *= scale
            if word.end_s is not None:
                word.end_s *= scale
        begin_s = _as_float(raw.get("begin_time"))
        end_s = _as_float(raw.get("end_time"))
        sentences.append(
            Sentence(
                text=str(raw.get("text") or ""),
                begin_s=begin_s * scale if begin_s is not None else None,
                end_s=end_s * scale if end_s is not None else None,
                words=words,
            )
        )

    if not sentences and text:
        sentences.append(Sentence(text=text))
    return Transcription(text=text, sentences=sentences, model=model, request_id=request_id)


def _asr_payload_audio(audio_path: Path) -> str:
    """Base64 data URI for one audio file."""
    return f"data:audio/x-wav;base64,{base64.b64encode(audio_path.read_bytes()).decode('ascii')}"


def _asr_request(body: dict[str, Any], endpoint: str) -> dict[str, Any]:
    key = _api_key()
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "X-DashScope-SSE": "disable",
        },
    )
    try:
        with urllib.request.urlopen(
            req, timeout=int(os.getenv("LACLAUGPT_QWENCLOUD_TIMEOUT", "120"))
        ) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        raise QwenCloudError(f"Qwen Cloud ASR HTTP {exc.code}: {raw[:500]}") from exc
    except urllib.error.URLError as exc:
        raise QwenCloudError(f"Qwen Cloud ASR transport error: {exc}") from exc


def _asr_body(model: str, data_uri: str) -> dict[str, Any]:
    return {
        "model": model,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "input_audio", "audio": data_uri}],
                }
            ]
        },
        "parameters": {"format": "wav", "sample_rate": 16000},
    }


def _ffmpeg_binary(name: str = "ffmpeg") -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise QwenCloudError(
            f"{name} is required to prepare audio for transcription; add it to PATH"
        )
    return resolved


def _audio_duration(seconds_source: Path) -> float:
    result = subprocess.run(
        [
            _ffmpeg_binary("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(seconds_source),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise QwenCloudError(
            f"cannot read media duration from {seconds_source.name}: {result.stderr.strip()[:200]}"
        ) from exc


def _extract_wav(
    source: Path, destination: Path, *, start: float = 0.0, duration: float | None = None
) -> Path:
    """Write 16 kHz mono PCM WAV (the ASR input format) from any media file."""
    command = [_ffmpeg_binary(), "-nostdin", "-v", "error"]
    if start:
        command += ["-ss", f"{start:.3f}"]
    command += ["-i", str(source)]
    if duration is not None:
        command += ["-t", f"{duration:.3f}"]
    command += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-y", str(destination)]
    subprocess.run(command, capture_output=True, text=True, timeout=3600, check=False)
    if not destination.is_file() or destination.stat().st_size == 0:
        raise QwenCloudError(f"audio extraction produced no bytes for {source.name}")
    return destination


def chunk_spans(
    duration_s: float, max_bytes: int, *, bytes_per_second: int = 32000
) -> list[tuple[float, float]]:
    """Split ``duration_s`` into ``(start, length)`` spans under ``max_bytes``.

    ``bytes_per_second`` is 16 kHz mono PCM16 (32 000 B/s), which is what
    :func:`_extract_wav` writes. A whole file that already fits yields one span
    covering everything, so short clips keep the single-request path.
    """
    if duration_s <= 0:
        return [(0.0, 0.0)]
    span_seconds = max(1.0, max_bytes / bytes_per_second)
    if duration_s <= span_seconds:
        return [(0.0, duration_s)]
    spans: list[tuple[float, float]] = []
    start = 0.0
    while start < duration_s:
        length = min(span_seconds, duration_s - start)
        spans.append((round(start, 3), round(length, 3)))
        start += length
    return spans


def merge_transcriptions(parts: list[tuple[float, Transcription]]) -> Transcription:
    """Concatenate chunk transcripts, shifting timestamps by each chunk's offset."""
    sentences: list[Sentence] = []
    request_ids: list[str] = []
    model = ""
    for offset, part in parts:
        if part.model:
            model = part.model
        if part.request_id:
            request_ids.append(part.request_id)
        if not part.sentences:
            if part.text:
                sentences.append(Sentence(text=part.text))
            continue
        for sent in part.sentences:
            words = [
                Word(
                    text=word.text,
                    start_s=None if word.start_s is None else round(word.start_s + offset, 3),
                    end_s=None if word.end_s is None else round(word.end_s + offset, 3),
                )
                for word in sent.words
            ]
            sentences.append(
                Sentence(
                    text=sent.text,
                    begin_s=None if sent.begin_s is None else round(sent.begin_s + offset, 3),
                    end_s=None if sent.end_s is None else round(sent.end_s + offset, 3),
                    words=words,
                )
            )
    return Transcription(
        text="\n".join(s.text for s in sentences).strip(),
        sentences=sentences,
        model=model,
        request_id=",".join(request_ids),
    )


def transcribe_audio(path: str | Path) -> Transcription:
    """Transcribe one local audio/video file through Qwen Cloud.

    The audio is converted to 16 kHz mono WAV and sent as a base64 data URI
    (DashScope native format). A whole file is only sent in one request while it
    fits ``LACLAUGPT_QWENCLOUD_ASR_MAX_AUDIO_BYTES``; longer media is cut into
    spans and the transcripts are merged with offsets.

    Measured during the #178 smoke test (2026-12-08): a 5-minute speech as one
    WAV (9.92 MB, 13.2 MB base64) was refused with HTTP 400 and an empty
    ``sentence``, while the same audio in 60-second spans transcribed correctly.
    Before this, Step 1 silently produced ``_transcription error:`` for every
    real AI26/FI27 video and only short clips ever worked.

    Raises :class:`QwenCloudError` on auth/transport errors or when the service
    returns an error payload; an *empty* transcript from the service is passed
    through as an empty :class:`Transcription` and callers may decide whether
    it is legitimate (silence) or suspect.
    """
    audio_path = Path(path)
    _api_key()  # config errors first: auth is more fundamental than a missing file
    if not audio_path.is_file():
        raise QwenCloudError(f"Audio file not found: {audio_path}")

    base = _base_url()
    model = os.getenv("LACLAUGPT_QWENCLOUD_ASR_MODEL") or DEFAULT_ASR_MODEL
    # The DashScope native generation endpoint lives on the host, not under the
    # OpenAI-compatible /compatible-mode/v1 suffix.
    host = base.rsplit("/compatible-mode", 1)[0]
    endpoint = host + "/api/v1/services/aigc/multimodal-generation/generation"
    max_bytes = int(
        os.getenv("LACLAUGPT_QWENCLOUD_ASR_MAX_AUDIO_BYTES", str(DEFAULT_ASR_MAX_AUDIO_BYTES))
    )

    if audio_path.suffix.lower() == ".wav" and audio_path.stat().st_size <= max_bytes:
        payload = _asr_request(_asr_body(model, _asr_payload_audio(audio_path)), endpoint)
        if isinstance(payload, dict) and payload.get("code"):
            raise QwenCloudError(
                f"Qwen Cloud ASR error {payload.get('code')}: {payload.get('message', '')[:500]}"
            )
        return _parse_response(payload, model)

    with tempfile.TemporaryDirectory(prefix="laclaugpt-asr-") as workdir:
        whole = _extract_wav(audio_path, Path(workdir) / "audio.wav")
        spans = chunk_spans(_audio_duration(whole), max_bytes)
        parts: list[tuple[float, Transcription]] = []
        for index, (start, length) in enumerate(spans):
            chunk = whole
            if len(spans) > 1:
                chunk = _extract_wav(
                    audio_path,
                    Path(workdir) / f"chunk{index:03d}.wav",
                    start=start,
                    duration=length,
                )
            payload = _asr_request(_asr_body(model, _asr_payload_audio(chunk)), endpoint)
            if isinstance(payload, dict) and payload.get("code"):
                raise QwenCloudError(
                    f"Qwen Cloud ASR error {payload.get('code')}: "
                    f"{payload.get('message', '')[:500]}"
                )
            parts.append((start, _parse_response(payload, model)))
    return merge_transcriptions(parts)


# --------------------------------------------------------------------------
# OpenAI-compatible multimodal chat (Steps 2–4)


def _chat_completion(
    system_prompt: str,
    content,
    *,
    model: str | None = None,
    max_tokens: int | None = None,
) -> str:
    """POST one OpenAI-compatible chat completion; return the assistant text.

    ``content`` is either a plain string (text-only synthesis, Step 4) or a
    list of multimodal content parts (video_url/image_url data URIs, Steps 2–3).
    Model resolution: ``model`` argument, else ``LACLAUGPT_QWENCLOUD_CHAT_MODEL``,
    else ``qwen3.8-flash``. If ``enable_thinking`` is not explicitly enabled
    through ``LACLAUGPT_QWENCLOUD_ENABLE_THINKING``, thinking is kept off for
    readable step output (mirrors the human ``laclaugpt_multimodal.py`` probe).
    Raises :class:`QwenCloudError` on config/transport/service errors.
    """
    key = _api_key()  # config errors first (documented in transcribe_audio)
    base = _base_url()
    resolved_model = model or os.getenv("LACLAUGPT_QWENCLOUD_CHAT_MODEL") or DEFAULT_CHAT_MODEL
    endpoint = base + "/chat/completions"

    body: dict[str, Any] = {
        "model": resolved_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content},
        ],
    }
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    if os.getenv("LACLAUGPT_QWENCLOUD_ENABLE_THINKING", "").lower() not in ("1", "true", "yes"):
        body["extra_body"] = {"enable_thinking": False}

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(
            req, timeout=int(os.getenv("LACLAUGPT_QWENCLOUD_TIMEOUT", "300"))
        ) as resp:
            payload: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        raise QwenCloudError(f"Qwen Cloud chat HTTP {exc.code}: {raw[:500]}") from exc
    except urllib.error.URLError as exc:
        raise QwenCloudError(f"Qwen Cloud chat transport error: {exc}") from exc

    if isinstance(payload, dict) and payload.get("error"):
        raise QwenCloudError(
            f"Qwen Cloud chat error {payload['error'].get('code', '')}: "
            f"{payload['error'].get('message', '')[:500]}"
        )
    try:
        return payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise QwenCloudError(f"Unexpected chat response shape: {str(payload)[:300]}") from exc


def chat_video(
    video_path: str | Path,
    *,
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    fps: int = 2,
    max_tokens: int | None = None,
) -> str:
    """Analyse one whole video through the OpenAI-compatible chat endpoint.

    The video is sent as a base64 ``video_url`` data URI (the format the Qwen
    Cloud OpenAI-compatible endpoint accepts; verified live 2026-12-05 with a
    synthetic MP4 on ``qwen3.8-flash``). ``system_prompt`` carries the
    human-written methodological prompt; ``user_prompt`` carries the readable
    preprocessing context (transcript, metadata, main text).
    """
    video_path = Path(video_path)
    if not video_path.is_file():
        raise QwenCloudError(f"Video file not found: {video_path}")

    video_b64 = base64.b64encode(video_path.read_bytes()).decode("ascii")
    content: list[dict[str, Any]] = [
        {
            "type": "video_url",
            "video_url": {"url": f"data:video/mp4;base64,{video_b64}"},
            "fps": fps,
        },
        {"type": "text", "text": user_prompt},
    ]
    return _chat_completion(system_prompt, content, model=model, max_tokens=max_tokens)


def chat_image(
    image_path: str | Path,
    *,
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    max_tokens: int | None = None,
) -> str:
    """Analyse one image through the OpenAI-compatible chat endpoint.

    The image is sent as a base64 ``image_url`` data URI (Step 3: individual
    image attachments and video frames).
    """
    image_path = Path(image_path)
    if not image_path.is_file():
        raise QwenCloudError(f"Image file not found: {image_path}")

    image_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    content: list[dict[str, Any]] = [
        {
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
        },
        {"type": "text", "text": user_prompt},
    ]
    return _chat_completion(system_prompt, content, model=model, max_tokens=max_tokens)


def chat_text(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    max_tokens: int | None = None,
) -> str:
    """Run a text-only chat completion (Step 4: social semiotics synthesis)."""
    return _chat_completion(system_prompt, user_prompt, model=model, max_tokens=max_tokens)
