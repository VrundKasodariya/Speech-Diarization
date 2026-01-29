import json
import librosa
import numpy as np
import soundfile as sf

from funasr import AutoModel

AUDIO_PATH = "audio.wav"
DIAR_PATH = "diarization.json"
OUT_PATH = "segments_with_text.json"

# TODO: change model to an English ASR model you want to use
# Examples vary; if this errors, tell me and I'll give the correct model name for your setup.
asr = AutoModel(model="paraformer-zh", model_revision="v2.0.4")  # <-- replace for English

audio, sr = librosa.load(AUDIO_PATH, sr=16000, mono=True)

with open(DIAR_PATH, "r", encoding="utf-8") as f:
    diar = json.load(f)

out = []
for seg in diar:
    start_s, end_s = seg["start"], seg["end"]
    start = max(0, int(start_s * sr))
    end = min(len(audio), int(end_s * sr))
    if end <= start:
        continue

    chunk = audio[start:end]
    tmp = "tmp_asr.wav"
    sf.write(tmp, chunk, sr)

    res = asr.generate(input=tmp)

    # normalize ASR output to text
    text = ""
    if isinstance(res, list) and len(res) > 0:
        r0 = res[0]
        if isinstance(r0, dict):
            text = r0.get("text", "") or r0.get("preds", "") or r0.get("sentence", "")
        else:
            text = str(r0)
    else:
        text = str(res)

    out.append({
        "speaker": seg["speaker"],
        "start": start_s,
        "end": end_s,
        "text": text.strip()
    })

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2, ensure_ascii=False)

print(f"Saved {OUT_PATH} with {len(out)} segments")
