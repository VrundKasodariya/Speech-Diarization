import shutil
import subprocess
import sys

INPUT_FILE = "input.mp3"   # change if your file is .wav
OUTPUT_FILE = "audio.wav"

ffmpeg = shutil.which("ffmpeg")
if not ffmpeg:
    raise SystemExit(
        "ffmpeg is required but was not found in PATH. "
        "Install ffmpeg and try again."
    )

# Convert to 16kHz mono WAV
cmd = [
    ffmpeg,
    "-y",
    "-i",
    INPUT_FILE,
    "-ac",
    "1",
    "-ar",
    "16000",
    "-vn",
    OUTPUT_FILE,
]
result = subprocess.run(cmd, capture_output=True, text=True)
if result.returncode != 0:
    sys.stderr.write(result.stderr)
    raise SystemExit("ffmpeg conversion failed.")

print("Converted to audio.wav (16kHz mono)")
