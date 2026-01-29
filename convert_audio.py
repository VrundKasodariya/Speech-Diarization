import librosa
import soundfile as sf

INPUT_FILE = "input.mp3"   # change if your file is .wav
OUTPUT_FILE = "audio.wav"

# Load audio and resample to 16kHz mono
audio, sr = librosa.load(INPUT_FILE, sr=16000, mono=True)

# Save as WAV
sf.write(OUTPUT_FILE, audio, 16000)

print("Converted to audio.wav (16kHz mono)")
