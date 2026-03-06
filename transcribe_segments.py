import json
import re
from pathlib import Path

import librosa
import numpy as np
from faster_whisper import WhisperModel

AUDIO_PATH = "audio.wav"
DIAR_PATH = "diarization.json"
OUT_PATH = "segments_with_text.json"

SR = 16000
PAD_LEFT_SEC = 0.25
PAD_RIGHT_SEC = 0.25
MIN_CHUNK_SEC = 0.35

CACHE_ROOT = Path(".cache")
WHISPER_CACHE = CACHE_ROOT / "faster_whisper"
WHISPER_CACHE.mkdir(parents=True, exist_ok=True)


def preprocess_chunk(chunk: np.ndarray) -> np.ndarray:
    if chunk.size == 0:
        return chunk
    trimmed, _ = librosa.effects.trim(chunk, top_db=28)
    if trimmed.size > 0:
        chunk = trimmed
    peak = float(np.max(np.abs(chunk)))
    if peak > 1e-8:
        chunk = (0.98 * chunk / peak).astype(np.float32)
    return chunk.astype(np.float32)


def keep_english_text(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s\.,!\?'\-:;\"()/]", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def transcribe_chunk(model: WhisperModel, chunk: np.ndarray) -> str:
    segments, _ = model.transcribe(
        chunk,
        language="en",
        task="transcribe",
        beam_size=5,
        best_of=5,
        temperature=0.0,
        condition_on_previous_text=True,
        vad_filter=True,
    )
    text = " ".join((seg.text or "").strip() for seg in segments).strip()
    return keep_english_text(text)


def main():
    model = WhisperModel(
        "medium.en",
        device="cpu",
        compute_type="int8",
        download_root=str(WHISPER_CACHE.resolve()),
    )
    print("ASR backend: faster-whisper medium.en")

    audio, sr = librosa.load(AUDIO_PATH, sr=SR, mono=True)

    with open(DIAR_PATH, "r", encoding="utf-8") as f:
        diar = json.load(f)

    out = []
    for seg in diar:
        start_s = float(seg["start"])
        end_s = float(seg["end"])
        if end_s <= start_s:
            continue

        padded_start = max(0.0, start_s - PAD_LEFT_SEC)
        padded_end = min(len(audio) / sr, end_s + PAD_RIGHT_SEC)

        start = int(padded_start * sr)
        end = int(padded_end * sr)
        if end <= start:
            continue

        chunk = preprocess_chunk(audio[start:end])
        if chunk.size < int(MIN_CHUNK_SEC * sr):
            continue

        text = transcribe_chunk(model, chunk)
        out.append(
            {
                "speaker": seg["speaker"],
                "start": start_s,
                "end": end_s,
                "text": text,
            }
        )

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print(f"Saved {OUT_PATH} with {len(out)} segments")


if __name__ == "__main__":
    main()
