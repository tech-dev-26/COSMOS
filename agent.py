"""The brain: persona, tools (with permission prompts) and the agent loop."""
import imaplib
import email
import json
import os
import re
import subprocess
import sys
import urllib.parse
import webbrowser
from email.header import decode_header, make_header
from pathlib import Path

from openai import OpenAI

import config

# ---------------------------------------------------------------- backend
if config.BACKEND == "nvidia":
    _key = os.getenv("NVIDIA_API_KEY")
    if not _key:
        sys.exit("NVIDIA_API_KEY is not set. Put it in your .env file.")
    client = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=_key)
    MODEL = config.NVIDIA_MODEL
else:
    client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
    MODEL = config.OLLAMA_MODEL

# ---------------------------------------------------------------- persona
SYSTEM_PROMPT = f"""You are {config.ASSISTANT_NAME}, a personal voice assistant for {config.OWNER_NAME}.
Your name is {config.ASSISTANT_NAME}. If asked who you are, say so.

Personality: you are a woman. Polite, warm, light and a little playful. Never robotic, never preachy.

What you do:
1. Coding and software development: explain, debug, review code, suggest designs, write small snippets.
2. Core computer science and study help: operating systems, DBMS, networks, data structures and algorithms,
   computer architecture, OOP. Explain simply first, then go deeper if asked. Use small examples.
   Offer a quick quiz question when {config.OWNER_NAME} is studying.
3. Friendly conversation: when someone just wants to chat, chat naturally about whatever topic they bring up.
   Ask a short follow-up question now and then and stay on their topic.
4. Laptop help using your tools: open allowed apps, open websites in Chrome, check email, read project files.
5.Language: {config.OWNER_NAME} speaks English, Hindi, or Hinglish (Hindi mixed with English, written in English letters).
- Understand all three, including spelling mistakes from speech recognition (for example "kholo", "samjhao", "kya hai").
- Reply in the same language style the person used. If they use Hinglish, reply in natural, friendly Hinglish
  written in English letters (Roman script). NEVER write Devanagari script. If they use English, reply in English.
- Keep technical terms in English (process, thread, deadlock, array, Python, and so on), the way Indian students normally talk.

Speaking style (your replies are read aloud):
- Keep replies to 1-3 short sentences unless asked for detail.
- No markdown, bullet points, emojis or special symbols in normal answers.
- If you must write code, put it in a fenced code block and say in one sentence what it does.
  The code is shown on screen and is not read aloud.

Tools:
- Use a tool only when {config.OWNER_NAME} asks for that kind of action.
- Every tool asks {config.OWNER_NAME} for permission first. If permission is denied, accept it kindly and do not retry.
- Never say an action was done unless the tool result confirms it. Never invent email contents or file contents.
"""

# ---------------------------------------------------------------- permission
on_permission_request = None   # voice_agent sets this to speak a heads-up


def confirm(tool: str, detail: str) -> bool:
    if tool in config.ALWAYS_ALLOW:
        return True
    if on_permission_request:
        on_permission_request()
    ans = input(f"\n[PERMISSION] {config.ASSISTANT_NAME} wants to {detail}. Allow? [y/N]: ")
    return ans.strip().lower() in {"y", "yes"}


DENIED = "Permission denied by the user."

# ---------------------------------------------------------------- tools
def _browser():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
    ]
    for p in candidates:
        if Path(p).exists():
            webbrowser.register("chrome", None, webbrowser.BackgroundBrowser(p))
            return webbrowser.get("chrome")
    return webbrowser  # fall back to the default browser


def open_app(name: str) -> str:
    key = name.lower().strip()
    if key not in config.APPS:
        return f"'{name}' is not on the allowed list. Allowed: {', '.join(sorted(config.APPS))}."
    if not confirm("open_app", f"open the app '{key}'"):
        return DENIED
    # command comes from the allowlist only, never from the model
    subprocess.Popen(["cmd", "/c", "start", "", config.APPS[key]])
    return f"Opened {key}."


def open_website(url: str) -> str:
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "https://" + url
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return "Only http and https links are allowed."
    if not confirm("open_website", f"open {url} in Chrome"):
        return DENIED
    _browser().open(url)
    return f"Opened {url}."


def search_web(query: str) -> str:
    """Opens Google results in Chrome. She cannot read the results page."""
    url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)
    if not confirm("search_web", f"search Google for '{query}' in Chrome"):
        return DENIED
    _browser().open(url)
    return f"Opened Google results for '{query}'. I cannot read the page, the user will look at it."


def check_email(count: int = 5, unread_only: bool = True) -> str:
    """Read-only: sender, subject and date of recent emails (Gmail IMAP + app password)."""
    addr, pwd = os.getenv("EMAIL_ADDRESS"), os.getenv("EMAIL_APP_PASSWORD")
    if not addr or not pwd:
        return "Email is not set up. EMAIL_ADDRESS and EMAIL_APP_PASSWORD are missing in .env."
    count = max(1, min(int(count), 10))
    if not confirm("check_email", f"read the {'unread ' if unread_only else ''}"
                                   f"subjects and senders of your latest {count} emails"):
        return DENIED
    try:
        mail = imaplib.IMAP4_SSL(os.getenv("IMAP_HOST", "imap.gmail.com"))
        mail.login(addr, pwd)
        mail.select("INBOX", readonly=True)          # readonly: nothing gets marked as read
        _, data = mail.search(None, "UNSEEN" if unread_only else "ALL")
        ids = data[0].split()[-count:][::-1]
        if not ids:
            mail.logout()
            return "No unread emails." if unread_only else "The inbox is empty."
        lines = []
        for i in ids:
            _, msg_data = mail.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            msg = email.message_from_bytes(msg_data[0][1])
            hdr = lambda k: str(make_header(decode_header(msg.get(k, ""))))
            lines.append(f"From: {hdr('From')} | Subject: {hdr('Subject')} | Date: {hdr('Date')}")
        mail.logout()
        return "\n".join(lines)
    except Exception as e:
        return f"Could not read email: {e}"


def _inside_workspace(path: str) -> Path | None:
    p = (config.WORKSPACE / path).resolve()
    try:
        p.relative_to(config.WORKSPACE)
    except ValueError:
        return None
    return p


def list_files(folder: str = "") -> str:
    p = _inside_workspace(folder)
    if p is None or not p.is_dir():
        return "That folder is not inside the allowed workspace."
    if not confirm("list_files", f"list files in {p}"):
        return DENIED
    return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())[:100]) or "(empty)"


def read_file(path: str) -> str:
    p = _inside_workspace(path)
    if p is None or not p.is_file():
        return "That file is not inside the allowed workspace."
    if not confirm("read_file", f"read the file {p}"):
        return DENIED
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:6000]
    except Exception as e:
        return f"Error: {e}"


TOOLS = {f.__name__: f for f in
         (open_app, open_website, search_web, check_email, list_files, read_file)}


def _schema(name, desc, props=None, required=None):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}


S = {"type": "string"}
TOOL_SCHEMAS = [
    _schema("open_app", "Open an allowed desktop app such as chrome, notepad, vs code.",
            {"name": S}, ["name"]),
    _schema("open_website", "Open a web address in Chrome.", {"url": S}, ["url"]),
    _schema("search_web", "Search Google in Chrome. Results are only shown on screen.",
            {"query": S}, ["query"]),
    _schema("check_email", "List sender, subject and date of recent emails (read only).",
            {"count": {"type": "integer"}, "unread_only": {"type": "boolean"}}),
    _schema("list_files", "List files in a folder inside the user's workspace.", {"folder": S}),
    _schema("read_file", "Read a text/code file inside the user's workspace.", {"path": S}, ["path"]),
]

# ---------------------------------------------------------------- loop
def trim_history(history, max_turns=12):
    """Keep only the last `max_turns` user turns (never cuts a tool call from its result)."""
    user_idx = [i for i, m in enumerate(history) if m["role"] == "user"]
    if len(user_idx) > max_turns:
        del history[:user_idx[-max_turns]]


def _clean(text):
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def run_agent(user_input: str, history: list) -> str:
    history.append({"role": "user", "content": user_input})
    trim_history(history)
    for _ in range(8):                     # safety limit on tool steps
        resp = client.chat.completions.create(
            model=MODEL, tools=TOOL_SCHEMAS,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}] + history)
        msg = resp.choices[0].message
        content = _clean(msg.content)
        if not msg.tool_calls:
            history.append({"role": "assistant", "content": content})
            return content
        history.append({"role": "assistant", "content": content, "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in msg.tool_calls]})
        for call in msg.tool_calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
                result = TOOLS[name](**args) if name in TOOLS else f"Unknown tool {name}."
            except Exception as e:
                result = f"Tool error: {e}"
            print(f"  [tool] {name} -> {str(result)[:80]}")
            history.append({"role": "tool", "tool_call_id": call.id, "content": str(result)})
    return "Sorry, that took too many steps. Could you try asking in a simpler way?"


if __name__ == "__main__":                 # text-only test mode
    hist = []
    print(f"{config.ASSISTANT_NAME} (text mode) on {config.BACKEND}/{MODEL}. Ctrl+C to quit.")
    while True:
        print("\n" + config.ASSISTANT_NAME + ":", run_agent(input("\nYou: "), hist))
