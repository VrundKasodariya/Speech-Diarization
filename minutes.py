import json
from collections import defaultdict

INP = "segments_with_text.json"
OUT = "minutes.md"

with open(INP, "r", encoding="utf-8") as f:
    segs = json.load(f)

# Group by speaker
by_speaker = defaultdict(list)
for s in segs:
    text = (s.get("text") or "").strip()
    if text:
        by_speaker[s["speaker"]].append((s["start"], s["end"], text))

lines = []
lines.append("# Meeting Minutes (Auto-generated)\n")
lines.append("## Speaker-wise Notes\n")

for spk in sorted(by_speaker.keys()):
    lines.append(f"### {spk}\n")
    for st, en, tx in by_speaker[spk]:
        tx = tx.replace("\n", " ").strip()
        lines.append(f"- **{st:.2f}–{en:.2f}**: {tx}")
    lines.append("")

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"Saved {OUT}")
