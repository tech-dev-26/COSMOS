"""Voice lock: only the enrolled speaker is accepted.

    python voice_lock.py enroll   # record your voice once
    python voice_lock.py test     # see live match scores to tune the threshold
"""
import os
import sys
from pathlib import Path

import numpy as np
import sounddevice as sd

SR = 16000
PROFILE = Path(__file__).with_name("voiceprint.npy")
THRESHOLD = float(os.getenv("VOICE_THRESHOLD", "0.75"))   # higher = stricter

_encoder = None


def _enc():
    global _encoder
    if _encoder is None:
        import functools
        import torch
        from resemblyzer import VoiceEncoder
        # Resemblyzer's bundled weights use an old checkpoint format that torch>=2.6 rejects
        # by default. Allow the old format for this one load only, then restore torch.load.
        original_load = torch.load
        torch.load = functools.partial(original_load, weights_only=False)
        try:
            _encoder = VoiceEncoder(verbose=False)
        finally:
            torch.load = original_load
    return _encoder


def embed(audio: np.ndarray):
    """256-number voice fingerprint of an utterance, or None if too short."""
    from resemblyzer import preprocess_wav
    wav = preprocess_wav(audio.astype(np.float32), source_sr=SR)
    if len(wav) < int(SR * 0.8):
        return None
    return _enc().embed_utterance(wav)


def has_profile() -> bool:
    return PROFILE.exists()


def score(audio: np.ndarray):
    e = embed(audio)
    if e is None:
        return None
    return float(np.dot(e, np.load(PROFILE)))


def is_owner(audio: np.ndarray):
    s = score(audio)
    return (s is not None and s >= THRESHOLD), s


def _record(seconds: float) -> np.ndarray:
    a = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="float32")
    sd.wait()
    return a[:, 0]


LINES_FILE = Path(__file__).with_name("enroll_lines.txt")   # one sentence per line, edit freely


def load_lines():
    if LINES_FILE.exists():
        lines = [l.strip() for l in LINES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
        if lines:
            return lines
    return ENROLL_LINES


ENROLL_LINES = [
    "Hey Cosmos, wake up we are on.",
    "Please open my project folder and show me the latest code changes.",
    "Today I want to learn about operating systems and how memory works.",
    "Bahut mehnat ho gayi aaj ke liye chalo take some rest",
    "I enjoy building small programs and testing them on my laptop.",
    "Aaj ka mausam kafi acha hai kuch mst sa plan kiya jaye ky?",
]


def enroll():
    print("Voice enrollment. Sit in your normal spot, normal volume, quiet room.")
    embs = []
    for line in load_lines():
        while True:
            input(f'\nPress Enter, then read aloud:\n  "{line}"\n')
            e = embed(_record(7))
            if e is None:
                print("Too quiet or too short, try again.")
                continue
            embs.append(e)
            break
    sims = [float(np.dot(a, b)) for i, a in enumerate(embs) for b in embs[i + 1:]]
    print(f"\nSamples agree with each other: avg similarity {np.mean(sims):.2f} (want above 0.80)")
    profile = np.mean(embs, axis=0)
    profile /= np.linalg.norm(profile)
    np.save(PROFILE, profile)
    print(f"Saved voiceprint to {PROFILE}. Keep this file private.")


def test():
    print(f"Threshold is {THRESHOLD}. Speak after each Enter. Ctrl+C to stop.")
    print("Try your own voice, then a friend's voice, and pick a threshold between the scores.")
    while True:
        input("\nPress Enter, then speak for 4 seconds...")
        s = score(_record(4))
        print("too short" if s is None else f"match score: {s:.2f}  ->  {'ACCEPT' if s >= THRESHOLD else 'REJECT'}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "enroll":
        enroll()
    elif cmd == "test":
        test()
    else:
        print(__doc__)