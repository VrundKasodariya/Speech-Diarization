import json
import numpy as np
import librosa
import torch
import soundfile as sf

from funasr import AutoModel
from sklearn.cluster import AgglomerativeClustering



AUDIO_PATH = "audio.wav"
N_SPEAKERS = 2
WIN_SEC = 2.0
HOP_SEC = 1.0
MIN_SEC = 1.0



def normalize_vad(vad_out):
    """
    Try to normalize FunASR VAD outputs into a list of (start_sec, end_sec).
    Different FunASR versions/models return slightly different formats.
    """
    segments = []

    # case: list of dicts like [{"start":..., "end":...}, ...]
    if isinstance(vad_out, list):
        for item in vad_out:
            if isinstance(item, dict) and "start" in item and "end" in item:
                segments.append((float(item["start"]), float(item["end"])))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                segments.append((float(item[0]), float(item[1])))

    # case: list with one dict wrapper
    if not segments and isinstance(vad_out, list) and len(vad_out) == 1 and isinstance(vad_out[0], dict):
        d = vad_out[0]
        for k in ["value", "segments", "times"]:
            if k in d and isinstance(d[k], list):
                for seg in d[k]:
                    if isinstance(seg, dict) and "start" in seg and "end" in seg:
                        segments.append((float(seg["start"]), float(seg["end"])))
                    elif isinstance(seg, (list, tuple)) and len(seg) >= 2:
                        segments.append((float(seg[0]), float(seg[1])))

    return segments

def fix_time_units(segments):
    """
    Detect whether segments are in ms or seconds.
    If values look like thousands (e.g., 2500, 8400), treat as milliseconds and convert to seconds.
    """
    if not segments:
        return segments

    max_t = max(e for s, e in segments)
    # if max time is huge (like > 300), it is probably milliseconds
    # (300 seconds = 5 minutes; most VAD outputs won't exceed that unless ms)
    if max_t > 300:
        return [(s / 1000.0, e / 1000.0) for s, e in segments]

    return segments

def merge_same_speaker(turns, max_gap=0.3):
    """
    Merge consecutive segments if same speaker and gap is small.
    turns: list of dicts with speaker/start/end
    """
    if not turns:
        return []

    turns = sorted(turns, key=lambda x: x["start"])
    merged = [turns[0]]

    for cur in turns[1:]:
        prev = merged[-1]
        if cur["speaker"] == prev["speaker"] and cur["start"] - prev["end"] <= max_gap:
            prev["end"] = max(prev["end"], cur["end"])
        else:
            merged.append(cur)

    return merged


def main():
    # Load audio
    audio, sr = librosa.load(AUDIO_PATH, sr=16000, mono=True)
    print(f"Loaded {AUDIO_PATH} sr={sr} length_sec={len(audio)/sr:.2f}")

    # 1) VAD
    vad = AutoModel(model="fsmn-vad", model_revision="v2.0.4")
    vad_out = vad.generate(input=AUDIO_PATH)
    segments = normalize_vad(vad_out)
    segments = fix_time_units(segments)

    print("Raw VAD output type:", type(vad_out))
    print("Segments found (raw):", len(segments))
    print("First 10 segments:", segments[:10])


    if not segments:
        print("VAD output preview:", str(vad_out)[:500])
        raise RuntimeError("No speech segments found. Try a different audio or check VAD output format.")

    # 2) Speaker embeddings
    spk = AutoModel(model="cam++", model_revision="v2.0.2")

    embeddings = []
    kept = []

    for seg_start, seg_end in segments:
        t = seg_start
        while t + WIN_SEC <= seg_end:
            w_start_s = t
            w_end_s = t + WIN_SEC

            start = max(0, int(w_start_s * sr))
            end = min(len(audio), int(w_end_s * sr))

            if end <= start:
                t += HOP_SEC
                continue

            dur_sec = (end - start) / sr
            if dur_sec < MIN_SEC:
                t += HOP_SEC
                continue

            chunk = audio[start:end]

            tmp_path = "tmp_chunk.wav"
            sf.write(tmp_path, chunk, sr)

            emb = spk.generate(input=tmp_path)

            # FunASR CAM++ output format: [ { "spk_embedding": tensor([[...]]) } ]
            if isinstance(emb, list) and len(emb) > 0 and isinstance(emb[0], dict):
                if "spk_embedding" in emb[0]:
                    emb = emb[0]["spk_embedding"]
                else:
                    raise RuntimeError(f"Unknown embedding keys: {emb[0].keys()}")

            if isinstance(emb, torch.Tensor):
                emb = emb.detach().cpu().numpy()

            emb = np.asarray(emb).reshape(-1)
            if emb.size < 10:
                t += HOP_SEC
                continue

            embeddings.append(emb)
            kept.append((w_start_s, w_end_s))

            t += HOP_SEC



    print("Embeddings extracted:", len(embeddings))

    if len(embeddings) < N_SPEAKERS:
        raise RuntimeError("Not enough embeddings for clustering. Use longer audio or reduce N_SPEAKERS.")

    X = np.vstack(embeddings)

    # 3) Clustering
    cluster = AgglomerativeClustering(n_clusters=N_SPEAKERS, linkage="average")
    labels = cluster.fit_predict(X)

    # 4) Output JSON
    diar = []
    for (start_s, end_s), lab in zip(kept, labels):
        diar.append({
            "speaker": f"SPEAKER_{lab}",
            "start": round(start_s, 2),
            "end": round(end_s, 2),
        })
        
    diar = merge_same_speaker(diar)

    with open("diarization.json", "w", encoding="utf-8") as f:
        json.dump(diar, f, indent=2)

    print("Saved diarization.json")
    print("Preview:")
    for row in diar[:10]:
        print(row)


if __name__ == "__main__":
    main()
