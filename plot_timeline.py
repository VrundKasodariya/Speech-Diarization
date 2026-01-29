import json
import matplotlib.pyplot as plt

IN_PATH = "segments_with_text.json"   # needs speaker,start,end,text
OUT_IMG = "timeline.png"

with open(IN_PATH, "r", encoding="utf-8") as f:
    segs = json.load(f)

# collect speakers in stable order
speakers = sorted(set(s["speaker"] for s in segs))
y_map = {spk: i for i, spk in enumerate(speakers)}

fig, ax = plt.subplots(figsize=(14, max(3, len(speakers) * 1.2)))

for s in segs:
    y = y_map[s["speaker"]]
    start = float(s["start"])
    end = float(s["end"])
    dur = max(0.0, end - start)
    if dur <= 0:
        continue

    # bar
    ax.broken_barh([(start, dur)], (y - 0.35, 0.7))

    # text label (trim so it doesn't overflow)
    txt = (s.get("text") or "").strip()
    if txt:
        txt = txt.replace("\n", " ")
        if len(txt) > 35:
            txt = txt[:35] + "…"
        ax.text(start + 0.05, y, txt, va="center", fontsize=8)

ax.set_yticks(list(y_map.values()))
ax.set_yticklabels(speakers)
ax.set_xlabel("Time (seconds)")
ax.set_title("Meeting Timeline — When / Who / What")
ax.grid(True, axis="x", alpha=0.2)

plt.tight_layout()
plt.savefig(OUT_IMG, dpi=200)
print(f"Saved {OUT_IMG}")
