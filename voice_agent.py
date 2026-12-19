"""Hands-free voice loop: listens, checks it's YOU, wakes on her name, talks back."""
import collections
import difflib
import os
import re
import time

import numpy as np
import pyttsx3
import sounddevice as sd
from faster_whisper import WhisperModel

import agent
import config
import voice_lock

SR = 16000
BLOCK = 480                 # 30 ms of audio
SILENCE_BLOCKS = 27         # ~0.8 s of quiet ends an utterance
MIN_SECONDS = 0.6
MAX_SECONDS = 20
AWAKE_SECONDS = 45          # after hearing her name she keeps listening this long

LOCK_ON = os.getenv("VOICE_LOCK", "1") == "1"
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")         # Hindi needs "small" or bigger
# "en_hi" = decide per sentence between English and Hindi/Hinglish (default)
# "en" = English only, "hi" = always Hindi/Hinglish
LANG_MODE = os.getenv("WHISPER_LANG", "en_hi")
HI_THRESHOLD = float(os.getenv("HINDI_THRESHOLD", "0.3"))   # lower = more often treated as Hinglish
# Priority order: the first hint that matches an installed voice wins.
FEMALE_HINTS = ("heera", "zira", "hazel", "aria", "jenny", "susan", "eva", "female")
VOICE_NAME = os.getenv("VOICE_NAME", "").lower()            # force a voice by name fragment

QUIT_PHRASES = {"quit assistant", "exit assistant", "close assistant",
                "assistant band karo", "assistant close karo"}
SLEEP_PHRASES = {"go to sleep", "that's all", "that is all", "thats all", "stop listening",
                 "so jao", "so ja", "bas itna hi", "bas itna hi tha", "bas ho gaya", "sunna band karo"}

stt = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")


# ---------------------------------------------------------------- speaking
def clean_for_speech(text: str) -> str:
    had_code = "```" in text
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "the link", text)
    text = re.sub(r"[*#`_>|~]", "", text).strip()
    if had_code:
        text += " I have put the code on your screen."
    return text


def speak(text: str):
    text = clean_for_speech(text)
    if not text:
        return
    engine = pyttsx3.init()           # fresh engine each time avoids a known pyttsx3 hang
    hints = (VOICE_NAME,) if VOICE_NAME else FEMALE_HINTS
    voices = engine.getProperty("voices")
    chosen = next((v for h in hints for v in voices if h in v.name.lower()), None)
    if chosen:
        engine.setProperty("voice", chosen.id)
    engine.setProperty("rate", 175)
    engine.say(text)
    engine.runAndWait()
    engine.stop()


# ---------------------------------------------------------------- listening
def rms(block) -> float:
    return float(np.sqrt(np.mean(np.square(block))))


def calibrate() -> float:
    print("Measuring room noise, stay quiet for a second...")
    a = sd.rec(SR, samplerate=SR, channels=1, dtype="float32")
    sd.wait()
    return max(0.015, rms(a) * 3)


def record_utterance(threshold: float):
    pre = collections.deque(maxlen=10)            # ~0.3 s before speech starts
    frames, speaking, quiet = [], False, 0
    with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=BLOCK) as stream:
        while True:
            block, _ = stream.read(BLOCK)
            block = block[:, 0].copy()
            loud = rms(block) > threshold
            if not speaking:
                pre.append(block)
                if loud:
                    speaking, frames, quiet = True, list(pre), 0
            else:
                frames.append(block)
                quiet = 0 if loud else quiet + 1
                if quiet > SILENCE_BLOCKS or len(frames) * BLOCK / SR > MAX_SECONDS:
                    break
    audio = np.concatenate(frames)
    return audio if len(audio) / SR >= MIN_SECONDS else None


def pick_language(audio) -> str:
    """Choose Hindi or English for this sentence. Hinglish is usually detected as Hindi."""
    if LANG_MODE in ("en", "hi"):
        return LANG_MODE
    try:
        _, _, probs = stt.detect_language(audio)
        p = dict(probs)
        return "hi" if p.get("hi", 0.0) >= HI_THRESHOLD else "en"
    except Exception:
        return "hi"


def transcribe(audio) -> str:
    lang = pick_language(audio)
    # A prompt written in ROMAN-script Hinglish makes Whisper write Hindi in English letters
    # (kholo, samjhao) instead of Devanagari, which the assistant and wake-name matching expect.
    prompt = (f"{config.ASSISTANT_NAME}, aaj hum coding aur operating system padhenge. "
              f"Chrome kholo aur mere emails check karo. Thoda DBMS samjhao, please. "
              f"Hello {config.ASSISTANT_NAME}, how are you?")
    segments, _ = stt.transcribe(audio, language=lang, vad_filter=True, beam_size=1,
                                 initial_prompt=prompt)
    return " ".join(s.text for s in segments).strip()


# ---------------------------------------------------------------- wake name
_SPLIT = r"[^\s,.!?;:\"“”।]+"      # tokens; \w would cut Devanagari words at vowel signs


def find_name(text: str):
    """Fuzzy match (plus optional aliases), because speech-to-text often mishears names."""
    names = [config.ASSISTANT_NAME.lower()] + [a.lower() for a in config.WAKE_ALIASES]
    for w in re.findall(_SPLIT, text):
        if any(difflib.SequenceMatcher(None, w.lower(), n).ratio() >= 0.8 for n in names):
            return w
    return None


def strip_name(text: str, word: str) -> str:
    return re.sub(re.escape(word) + r"[,.!?।]*", "", text, count=1, flags=re.I).strip(" ,.!?।")


# ---------------------------------------------------------------- main
def main():
    if LOCK_ON and not voice_lock.has_profile():
        print("No voiceprint yet. Run:  python voice_lock.py enroll   (or set VOICE_LOCK=0 in .env)")
        return
    agent.on_permission_request = lambda: speak("I need your permission. Please check the screen.")
    threshold = calibrate()
    history, awake_until = [], 0.0
    name = config.ASSISTANT_NAME
    print(f"{name} is listening on {config.BACKEND}/{agent.MODEL}. "
          f"Voice lock: {'ON' if LOCK_ON else 'OFF'}. Say '{name}' to wake her.")
    speak(f"Hi {config.OWNER_NAME}, {name} is ready.")

    while True:
        audio = record_utterance(threshold)
        if audio is None:
            continue

        if LOCK_ON:                                   # voice lock runs BEFORE anything else
            ok, s = voice_lock.is_owner(audio)
            if not ok:
                print(f"  [ignored: voice not recognized, score={'n/a' if s is None else f'{s:.2f}'}]")
                continue

        text = transcribe(audio)
        if not text:
            continue
        now = time.time()
        word = find_name(text)
        if word:
            text, awake_until = strip_name(text, word), now + AWAKE_SECONDS
        elif now > awake_until:
            continue                                  # not addressed to her
        else:
            awake_until = now + AWAKE_SECONDS

        if not text:
            speak("Yes? I'm listening.")
            continue
        print(f"\nYou: {text}")
        low = re.sub(r"\s+", " ", text.lower().strip(" .!?,।"))
        if low in QUIT_PHRASES:
            speak("Goodbye!")
            break
        if low in SLEEP_PHRASES:
            awake_until = 0
            speak(f"Okay, just say {name} when you need me.")
            continue

        reply = agent.run_agent(text, history)
        print(f"{name}: {reply}")
        speak(reply)
        awake_until = time.time() + AWAKE_SECONDS


if __name__ == "__main__":
    main()