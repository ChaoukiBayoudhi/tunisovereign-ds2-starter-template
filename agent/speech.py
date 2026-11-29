"""Transcription audio via l'API Whisper de Groq. Meilleur effort : la darja n'est pas une langue officielle du modèle."""
import os
from typing import Callable

import httpx

ALLOWED_EXTENSIONS = {"wav", "mp3", "m4a", "ogg", "webm", "flac", "mp4", "mpeg", "mpga"}
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 Mo : suffisant pour un court message


class SpeechError(Exception):
    """Transcription indisponible ou inutilisable."""


class SpeechClient:
    def __init__(self, provider: str | None = None, post: Callable = httpx.post, timeout: float = 60.0):
        self.provider = (provider or os.getenv("STT_PROVIDER", os.getenv("LLM_PROVIDER", "none"))).lower()
        self._post = post
        self.timeout = timeout

    def transcribe(self, audio: bytes, filename: str) -> str:
        if self.provider != "groq":
            raise SpeechError("Transcription non configurée (STT_PROVIDER=groq requis)")
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise SpeechError("GROQ_API_KEY absente")
        try:
            resp = self._post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": (filename, audio)},
                data={
                    "model": os.getenv("GROQ_STT_MODEL", "whisper-large-v3"),
                    "language": "ar",
                    "response_format": "json",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            text = resp.json()["text"]
        except Exception as exc:
            raise SpeechError(f"Transcription échouée : {exc}") from exc
        if not text or not text.strip():
            raise SpeechError("Transcription vide")
        return text.strip()