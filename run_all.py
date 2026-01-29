import subprocess
import sys

PY = sys.executable  # ensures venv python is used

steps = [
    ("Convert audio", [PY, "convert_audio.py"]),
    ("Diarization", [PY, "diarize.py"]),
    ("Transcribe segments", [PY, "transcribe_segments.py"]),
    ("Plot timeline", [PY, "plot_timeline.py"]),
]

for name, cmd in steps:
    print(f"\n=== {name} ===")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print(f"\n❌ Failed at step: {name}")
        sys.exit(result.returncode)

print("\n✅ Done. Outputs:")
print("- diarization.json")
print("- segments_with_text.json")
print("- timeline.png")
