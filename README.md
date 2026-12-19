# Cosmos: a private voice assistant for your laptop

Cosmos is a hands-free voice assistant that runs on your own Windows laptop. It helps with coding, core computer science and studying, chats about whatever you bring up, understands **English, Hindi and Hinglish**, and can open apps, search in Chrome and check your email, always after asking your permission. It only listens to **your** voice.

You can run the language model **locally** with [Ollama](https://ollama.com) (private, free) or through NVIDIA's free hosted **Nemotron 3 Ultra** API (stronger, but your prompts leave your laptop).

> Built as a learning project. The name "Cosmos" is just the default, so you can call her anything.

## Features

- **Custom name and persona**: a polite, light-hearted female assistant. She wakes when she hears her name.
- **Coding and study help**: explains code, debugs, teaches OS, DBMS, networks, DSA and more.
- **Natural chat**: talks about any topic and stays on it.
- **Hinglish support**: understands Hindi/English mixes and replies in the same style, in English letters.
- **Voice lock**: ignores everyone except the enrolled speaker (speaker verification with Resemblyzer).
- **Laptop actions with permission**: open allowed apps, open sites or search in Chrome, read-only email, read files in one folder. Every action needs a keyboard `y/N` confirmation.
- **Two backends**: local Ollama model or NVIDIA Nemotron via API, switched by one setting.

## How it works

```
Microphone
   |
   v
Voice activity detection --> Voice lock (is this the owner?) --no--> ignored
   |
   yes
   v
Speech-to-text (faster-whisper, English or Hindi/Hinglish)
   |
   v
Wake-name check ("Cosmos ...")
   |
   v
Agent loop (Ollama or NVIDIA API) <--> Tools (apps, Chrome, email, files)
   |                                      each asks for your permission
   v
Text-to-speech (female Windows voice) --> Speaker
```

## Requirements

- Windows 10/11 (app launching and voices are Windows-specific)
- **Python 3.10, 3.11 or 3.12.** Newer versions (for example 3.15) often have no prebuilt packages and installs fail
- [Ollama](https://ollama.com) for the local backend
- A microphone and speakers (headphones recommended so she doesn't hear herself)
- Optional: a free NVIDIA API key from [build.nvidia.com](https://build.nvidia.com) for Nemotron Ultra
- Optional: a Gmail account with 2-step verification and an App password, for the email tool

## Installation

```powershell
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

pip install openai python-dotenv faster-whisper sounddevice numpy pyttsx3 webrtcvad-wheels librosa scipy torch
pip install resemblyzer --no-deps

ollama pull qwen3:4b
```

Why `--no-deps` for Resemblyzer? It depends on the plain `webrtcvad` package, which usually fails to compile on Windows. `webrtcvad-wheels` provides the same module as a prebuilt wheel.

If PowerShell blocks the activate script, run this once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Check everything installed:

```powershell
python -c "import openai, dotenv, faster_whisper, sounddevice, pyttsx3, numpy, librosa, scipy, torch, webrtcvad, resemblyzer; print('All good')"
```

## Configuration

Copy `.env.example` to `.env` and edit it. **Never commit `.env`.**

| Setting | Default | Meaning |
|---|---|---|
| `ASSISTANT_NAME` | `Cosmos` | Her name and wake word |
| `OWNER_NAME` | `Ayush` | What she calls you |
| `BACKEND` | `ollama` | `ollama` (local) or `nvidia` (API) |
| `OLLAMA_MODEL` | `qwen3:4b` | Local model. Try `qwen3:8b` with 16 GB RAM |
| `NVIDIA_API_KEY` | | Key from build.nvidia.com (starts with `nvapi-`) |
| `NVIDIA_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b` | Copy the exact name from the model page if it changes |
| `WHISPER_MODEL` | `small` | `base` is faster, `small` or bigger is needed for Hindi |
| `WHISPER_LANG` | `en_hi` | `en_hi` auto-picks per sentence, `en` English only, `hi` always Hindi/Hinglish |
| `HINDI_THRESHOLD` | `0.3` | Lower = more sentences treated as Hinglish |
| `WAKE_ALIASES` | | Extra spellings of her name, comma separated (for example Devanagari) |
| `VOICE_LOCK` | `1` | `0` turns the voice lock off |
| `VOICE_THRESHOLD` | `0.75` | Higher = stricter voice match |
| `VOICE_NAME` | | Force a Windows voice by name fragment |
| `EMAIL_ADDRESS` | | Gmail address |
| `EMAIL_APP_PASSWORD` | | Gmail App password (not your normal password) |
| `WORKSPACE` | `~/Documents` | The only folder she may read files from |

Apps she may open are listed in `APPS` in `config.py`. Add your own there.

## Usage

**1. Test the brain in text mode**

```powershell
python agent.py
```

**2. Enroll your voice (once).** Read the sentences aloud in a quiet room. You can change them in `enroll_lines.txt`, one sentence per line.

```powershell
python voice_lock.py enroll
```

**3. Tune the voice lock.** Speak in your own voice, then have someone else speak, and set `VOICE_THRESHOLD` between the two scores.

```powershell
python voice_lock.py test
```

**4. Start the assistant**

```powershell
python voice_agent.py
```

Say "Cosmos, open Chrome", "Cosmos, deadlock samjhao" or "Cosmos, check my emails". After you say her name she keeps listening for 45 seconds.

| Say | Effect |
|---|---|
| "go to sleep", "that's all", "bas itna hi", "so jao" | She stops responding until you say her name again |
| "quit assistant", "assistant band karo" | Closes the program |

To use Nemotron instead of the local model, set `BACKEND=nvidia` in `.env`.

## Tools and permissions

| Tool | What it does |
|---|---|
| `open_app` | Opens an app from the allowlist in `config.py` |
| `open_website` | Opens an http/https link in Chrome |
| `search_web` | Opens Google results in Chrome (she cannot read the page) |
| `check_email` | Lists sender, subject and date of recent emails (read-only, mail is not marked as read) |
| `list_files` / `read_file` | Browse and read files, only inside `WORKSPACE` |

Every tool asks `Allow? [y/N]` in the terminal before it runs. Add a tool name to `ALWAYS_ALLOW` in `config.py` only if you accept the risk.

## Security and privacy notes

- **The voice lock is a convenience filter, not strong security.** A recording or cloned voice of you can pass it. That is why actions need a keyboard confirmation, which a voice cannot give.
- **With `BACKEND=nvidia`, anything she reads (email headers, file contents, your questions) is sent to NVIDIA's servers.** Use the local Ollama backend for private material.
- She has **no shell access**, can only launch apps from the allowlist, and can only read inside `WORKSPACE`.
- `voiceprint.npy` is a biometric fingerprint of your voice and `.env` holds your keys. Keep both private and out of git (the included `.gitignore` already excludes them).

## Project structure

```
agent.py          persona (system prompt), tools, permission prompts, agent loop
voice_agent.py    microphone loop, wake name, speech-to-text, text-to-speech
voice_lock.py     voice enrollment and speaker verification
config.py         names, backend, app allowlist, workspace
enroll_lines.txt  sentences you read during enrollment
.env.example      template for your private settings
```

## Customizing

- **Change her personality or skills**: edit `SYSTEM_PROMPT` in `agent.py`.
- **Add a tool**: write a Python function in `agent.py` that calls `confirm(...)` before acting, add it to `TOOLS`, and add its schema to `TOOL_SCHEMAS`.
- **Change the local model's built-in behavior**: create an Ollama `Modelfile` (`FROM qwen3:4b`, `SYSTEM "..."`, `PARAMETER temperature 0.3`), run `ollama create my-agent -f Modelfile`, and set `OLLAMA_MODEL=my-agent`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Failed to build 'av'` or similar compile errors | Use Python 3.12, not a very new version |
| `Cannot use weights_only=True ...` | Already handled in `voice_lock.py`. If you still see it, run `pip install "torch<2.6"` |
| She ignores you | Run `python voice_lock.py test` and lower `VOICE_THRESHOLD`, or re-enroll in your normal speaking position |
| She mishears her name | Use `WHISPER_MODEL=small` or bigger, or add spellings to `WAKE_ALIASES` |
| Hindi comes out wrong | Use `small` or `medium`, and adjust `HINDI_THRESHOLD` |
| Hinglish sounds robotic | Install the Microsoft Heera (English, India) voice in Windows speech settings |
| Poor answers or broken tool use | The 4B local model is limited. Try `qwen3:8b` or `BACKEND=nvidia` |
| `429` from NVIDIA | Free-tier rate limit. Wait a bit or switch to the local backend |

## Known limitations

- Windows only in its current form.
- Small local models are noticeably weaker at tool calling and Hinglish than Nemotron Ultra.
- Speaker verification is tuned for English and may score Hindi speech lower, so tune the threshold with your own speech.
- Speech recognition and text-to-speech run on CPU, so there is a short delay between speaking and her answer.

## License

Add a license of your choice (for example MIT) before publishing.

## Acknowledgements

[Ollama](https://ollama.com), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Resemblyzer](https://github.com/resemble-ai/Resemblyzer), [NVIDIA Nemotron](https://build.nvidia.com), [pyttsx3](https://github.com/nateshmbhat/pyttsx3).
