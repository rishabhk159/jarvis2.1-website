"""
server.py — J.A.R.V.I.S Flask Backend
- Voice recognition using Python speech_recognition (fixes file:// browser limitation)
- Open/close ANY app or website by name
- Volume control
- Full main.py feature parity
Run: python server.py
"""

import datetime
import os
import sys
from typing import Optional

import time
import webbrowser
import subprocess
import json
import pickle
import random
import threading
import base64
import re

import numpy as np
import psutil
import pyautogui

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

import pyttsx3
import speech_recognition as sr
import requests
from tensorflow.keras.models import load_model
from tensorflow.keras.preprocessing.sequence import pad_sequences

from apikey import OPENROUTER_API_KEY, OPENROUTER_MODELS
import news_detector

# ─────────────────────────────────────────────
# Flask — serve frontend from project folder
# ─────────────────────────────────────────────
app = Flask(__name__, static_folder='.', static_url_path='')

# Handle preflight + null-origin (file://) CORS
# 'Access-Control-Allow-Origin: *' does NOT cover the 'null' origin
# that browsers send when making requests from file:// pages.
# We must explicitly echo back 'null' for those requests.
@app.after_request
def add_cors_headers(response):
    origin = request.headers.get('Origin', '')
    # Reflect back whatever origin came in (null, localhost, or any other)
    if origin:
        response.headers['Access-Control-Allow-Origin']  = origin
    else:
        response.headers['Access-Control-Allow-Origin']  = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Accept, Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Max-Age']       = '86400'
    response.headers['Vary']                         = 'Origin'
    return response

# Global OPTIONS handler — answers ALL preflight requests immediately before route matching
@app.before_request
def handle_preflight():
    if request.method == 'OPTIONS':
        resp = app.make_default_options_response()
        return add_cors_headers(resp)

# ─────────────────────────────────────────────
# Load AI models once at startup
# ─────────────────────────────────────────────
print("[JARVIS] Loading models...")

with open("intents.json") as f:
    intents_data = json.load(f)

chat_model = load_model("chat_model.h5")

class LegacyUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if 'numpy._core' in module:
            module = module.replace('numpy._core', 'numpy.core')
        return super().find_class(module, name)

with open("tokenizer.pkl", "rb") as f:
    tokenizer = LegacyUnpickler(f).load()

with open("label_encoder.pkl", "rb") as f:
    label_encoder = LegacyUnpickler(f).load()

print("[JARVIS] Models loaded OK  (OpenRouter Ready)")

# ─────────────────────────────────────────────
# Global voice recognition state
# ─────────────────────────────────────────────
_listen_lock  = threading.Lock()   # only one listen at a time
_is_listening = False

# ─────────────────────────────────────────────
# TTS (interruptible, non-blocking thread)
# ─────────────────────────────────────────────
_speak_lock   = threading.Lock()
_stop_speaking = threading.Event()   # set this to interrupt speech
_tts_engine   = None                 # keep reference for stopping
_tts_engine_lock = threading.Lock()

def stop_speaking_now():
    """Immediately stop any ongoing TTS."""
    global _tts_engine
    _stop_speaking.set()
    with _tts_engine_lock:
        if _tts_engine is not None:
            try:
                _tts_engine.stop()
            except Exception:
                pass

def speak(text: str):
    global _tts_engine
    _stop_speaking.clear()   # clear any previous stop signal

    def _do():
        global _tts_engine
        with _speak_lock:
            if _stop_speaking.is_set():
                return
            try:
                engine = pyttsx3.init("sapi5")
                with _tts_engine_lock:
                    _tts_engine = engine
                voices = engine.getProperty("voices")
                engine.setProperty("voice", voices[0].id)
                rate = engine.getProperty("rate")
                engine.setProperty("rate", rate - 50)
                engine.setProperty("volume", 1.0)
                if not _stop_speaking.is_set():
                    engine.say(text)
                    engine.runAndWait()
                engine.stop()
            except Exception as e:
                if not _stop_speaking.is_set():
                    print(f"[TTS Error] {e}")
            finally:
                with _tts_engine_lock:
                    _tts_engine = None
    threading.Thread(target=_do, daemon=True).start()

# ─────────────────────────────────────────────
# Python Speech Recognition
# ─────────────────────────────────────────────
def listen_once(timeout: int = 15, phrase_time_limit: int = 15) -> dict:
    """
    Record from mic and recognize speech via Google.
    Returns {"text": "...", "error": None} or {"text": None, "error": "..."}
    """
    global _is_listening

    if not _listen_lock.acquire(blocking=False):
        return {"text": None, "error": "Already listening. Please wait."}

    _is_listening = True
    result = {"text": None, "error": None}

    try:
        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = False
        recognizer.pause_threshold           = 1.5
        recognizer.phrase_threshold          = 0.3
        recognizer.non_speaking_duration     = 0.8

        with sr.Microphone() as source:
            # Quick ambient calibration to get the real noise floor
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            ambient = recognizer.energy_threshold
            # Set threshold to 1.3x ambient — just above noise floor, sensitive to speech
            recognizer.energy_threshold = max(150, ambient * 1.3)
            print(f"[Listen] Ambient: {ambient:.0f} -> Threshold: {recognizer.energy_threshold:.0f}")
            print("[Listen] Listening... speak now!")

            try:
                audio = recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=phrase_time_limit,
                )
            except sr.WaitTimeoutError:
                result["error"] = "No speech detected — please speak and try again."
                return result

        print("[Listen] Recognizing...")
        try:
            text = recognizer.recognize_google(audio, language="en-IN")
        except sr.UnknownValueError:
            text = recognizer.recognize_google(audio, language="en-US")
        print(f"[Listen] Heard: {text}")
        result["text"] = text.lower().strip()

    except sr.UnknownValueError:
        result["error"] = "Sorry Boss, I couldn't understand that. Please speak clearly."
    except sr.RequestError as e:
        result["error"] = f"Speech service unavailable: {e}"
    except Exception as e:
        result["error"] = f"Microphone error: {e}"
    finally:
        _is_listening = False
        _listen_lock.release()

    return result

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def cal_day() -> str:
    days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
    return days[datetime.datetime.today().weekday()]

def get_greeting() -> str:
    hour = datetime.datetime.now().hour
    t    = time.strftime("%I:%M %p")
    day  = cal_day()
    if hour < 12:
        return f"Good morning Boss, it's {day} and the time is {t}"
    elif hour < 17:
        return f"Good afternoon Boss, it's {day} and the time is {t}"
    else:
        return f"Good evening Boss, it's {day} and the time is {t}"

def chat_model_respond(query: str) -> str:
    padded = pad_sequences(tokenizer.texts_to_sequences([query]), maxlen=20, truncating="post")
    result = chat_model.predict(padded, verbose=0)[0]
    confidence = float(np.max(result))
    if confidence < 0.6:  # Prevent hallucinating greetings when unsure
        return "I'm not sure about that, Boss."
    tag    = label_encoder.inverse_transform([np.argmax(result)])[0]
    for intent in intents_data["intents"]:
        if intent["tag"] == tag:
            return random.choice(intent["responses"])
    return "I'm not sure about that, Boss."

# ─────────────────────────────────────────────
# Continuous Learning System
# ─────────────────────────────────────────────
LEARNED_FILE = "learned_intents.json"
_learn_lock  = threading.Lock()

def _load_learned() -> dict:
    """Load learned Q&A pairs from disk."""
    if os.path.exists(LEARNED_FILE):
        try:
            with open(LEARNED_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"learned": []}  # {"learned": [{"question": ..., "answer": ...}]}

def _save_learned(data: dict):
    """Save learned Q&A pairs to disk."""
    with open(LEARNED_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def learn_new(question: str, answer: str):
    """Add a new Q&A pair to the learned knowledge base."""
    with _learn_lock:
        data = _load_learned()
        # Avoid exact duplicate questions
        q_lower = question.lower().strip()
        for existing in data["learned"]:
            if existing["question"].lower().strip() == q_lower:
                existing["answer"] = answer  # Update answer if same question
                _save_learned(data)
                print(f"[Learn] Updated: {question[:60]}")
                return
        data["learned"].append({"question": question, "answer": answer})
        _save_learned(data)
        print(f"[Learn] Saved: {question[:60]}")

def find_learned_answer(query: str) -> Optional[str]:
    """Check if we have a learned answer for this query."""
    data = _load_learned()
    q_lower = query.lower().strip()
    # Simple substring/similarity match
    for item in data["learned"]:
        stored = item["question"].lower().strip()
        # Exact match or query is contained in stored question or vice versa
        if q_lower == stored or q_lower in stored or stored in q_lower:
            print(f"[Learn] Found learned answer for: {query[:60]}")
            return item["answer"]
    return None

# ─────────────────────────────────────────────
# Conversation history for Gemini context
# ─────────────────────────────────────────────
_conversation_history: list = []   # [{"role": "user"|"assistant", "text": "..."}]
MAX_HISTORY = 10   # keep last N turns

def _build_gemini_prompt(user_query: str) -> str:
    """Build a prompt including conversation history for context."""
    system_ctx = (
        "You are JARVIS, an intelligent AI assistant. "
        "Keep responses concise and helpful. "
        "Address the user as 'Boss'."
    )
    parts = [system_ctx, ""]
    # Include recent conversation history
    history_slice = _conversation_history[-MAX_HISTORY:] if len(_conversation_history) > MAX_HISTORY else _conversation_history
    for turn in history_slice:
        prefix = "Boss" if turn["role"] == "user" else "JARVIS"
        parts.append(f"{prefix}: {turn['text']}")
    parts.append(f"Boss: {user_query}")
    parts.append("JARVIS:")
    return "\n".join(parts)

def add_to_history(role: str, text: str):
    """Add a turn to conversation history."""
    _conversation_history.append({"role": role, "text": text})
    # Keep history from growing unbounded
    if len(_conversation_history) > MAX_HISTORY * 2:
        _conversation_history.pop(0)

def call_openrouter(messages: list, timeout: int = 30) -> str:
    import time as _time
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer": "http://localhost",
        "X-Title": "JARVIS Backend",
        "Content-Type": "application/json"
    }

    for model_name in OPENROUTER_MODELS:
        try:
            print(f"[OpenRouter] Trying {model_name}...")
            data = {"model": model_name, "messages": messages}
            response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=data, timeout=timeout)
            
            if response.status_code == 200:
                resp_json = response.json()
                if 'choices' in resp_json and len(resp_json['choices']) > 0:
                    content = resp_json['choices'][0]['message']['content'].strip()
                    print(f"[OpenRouter] OK with {model_name}")
                    return content
            
            # If not 200 or no choices
            err_msg = response.text
            try:
                err_json = response.json()
                err_msg = err_json.get('error', {}).get('message', err_msg)
            except:
                pass
            print(f"[OpenRouter] Error on {model_name}: {err_msg}")
            continue # Try next model
        except Exception as e:
            print(f"[OpenRouter] Exception on {model_name}: {e}")
            continue
            
    raise Exception("All OpenRouter models exhausted or failed.")

def ask_gemini(prompt: str, timeout: int = 30) -> str:
    """
    Call OpenRouter API directly — iterates through models if one fails.
    Falls back to local model if all OpenRouter models fail.
    """
    # Build history
    messages = []
    messages.append({"role": "system", "content": "You are JARVIS, an intelligent AI assistant. Keep responses concise and helpful. Address the user as 'Boss'."})
    
    history_slice = _conversation_history[-MAX_HISTORY:] if len(_conversation_history) > MAX_HISTORY else _conversation_history
    for turn in history_slice:
        messages.append({"role": turn["role"], "content": turn["text"]})
    
    messages.append({"role": "user", "content": prompt})

    result_holder = [None]
    
    def _call():
        try:
            result_holder[0] = call_openrouter(messages, timeout)
        except Exception as e:
            print(f"[OpenRouter] Failed completely: {e}")

    t = threading.Thread(target=_call, daemon=True)
    t.start()
    t.join(timeout=timeout)

    if result_holder[0]:
        return result_holder[0]

    # Try local intents model as fallback
    fallback = chat_model_respond(prompt)
    if fallback and "not sure" not in fallback.lower():
        return fallback
    return "I'm JARVIS — ask me anything and I'll do my best, Boss."

def ask_gemini_search(prompt: str, timeout: int = 40) -> str:
    """
    OpenRouter fallback for search. Note: standard models don't have
    Google Search Grounding out of the box, so this routes to ask_gemini.
    """
    print("[OpenRouter] Search grounding requested. Routing to standard chat completion.")
    return ask_gemini(prompt, timeout)

# ─────────────────────────────────────────────
# System condition
# ─────────────────────────────────────────────
def get_system_condition() -> dict:
    cpu     = psutil.cpu_percent(interval=1)
    ram     = psutil.virtual_memory()
    battery = psutil.sensors_battery()
    info = {
        "cpu":            cpu,
        "ram_used":       round(ram.used / 1e9, 2),
        "ram_total":      round(ram.total / 1e9, 2),
        "ram_percent":    ram.percent,
        "battery_percent":battery.percent if battery else None,
        "charging":       battery.power_plugged if battery else None,
    }
    msg = f"CPU is at {cpu}%. RAM usage is {ram.percent}%."
    if battery:
        msg += f" Battery is at {battery.percent}%"
        msg += ", charging." if battery.power_plugged else (
            ". Enough charge to continue." if battery.percent >= 80 else
            ". Consider plugging in soon." if battery.percent >= 40 else
            ". Battery critically low, Boss! Please charge now."
        )
    info["message"] = msg
    return info

# ─────────────────────────────────────────────
# Schedule
# ─────────────────────────────────────────────
WEEK_SCHEDULE = {
    "monday":    "Maths 9-10, Compiler Design 10-11, free 11-12, lunch 12-1, Network Lab from 1.",
    "tuesday":   "DBMS 9-10, SQA 10-11, Compiler Design 11-12, lunch 12-1, Computer Networks 1-2, no lab.",
    "wednesday": "Maths 9-10, DBMS 10-11, Computer Networks 11-12, lunch 12-1, SQA 1-2, no lab.",
    "thursday":  "Computer Networks 9-10, Maths 10-11, SQA 11-12, lunch 12-1, Compiler Design 1-2, then Compiler Design Lab from 2.",
    "friday":    "DBMS Lab 9-12, lunch 12-1, Maths 1-2, DBMS class 2-3.",
    "saturday":  "Holiday! Use it wisely, Boss.",
    "sunday":    "Holiday! Rest up, Boss.",
}

# ─────────────────────────────────────────────
# Open ANY app or website
# ─────────────────────────────────────────────

# Known Windows apps: name → executable or path
KNOWN_APPS = {
    "calculator":    "calc.exe",
    "notepad":       "notepad.exe",
    "paint":         "mspaint.exe",
    "word":          "WINWORD.EXE",
    "excel":         "EXCEL.EXE",
    "powerpoint":    "POWERPNT.EXE",
    "chrome":        "chrome.exe",
    "brave":         r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "firefox":       "firefox.exe",
    "edge":          "msedge.exe",
    "vlc":           "vlc.exe",
    "spotify":       "Spotify.exe",
    "discord":       "Discord.exe",
    "task manager":  "taskmgr.exe",
    "file explorer": "explorer.exe",
    "explorer":      "explorer.exe",
    "cmd":           "cmd.exe",
    "command prompt":"cmd.exe",
    "vs code":       "code.exe",
    "vscode":        "code.exe",
    "visual studio code": "code.exe",
    "settings":      "ms-settings:",
    "control panel": "control.exe",
    "snipping tool": "SnippingTool.exe",
    "camera":        "microsoft.windows.camera:",
    "photos":        "ms-photos:",
    "store":         "ms-windows-store:",
    "teams":         "teams.exe",
    "zoom":          "Zoom.exe",
    "skype":         "Skype.exe",
}

# Known websites: keyword → URL
KNOWN_SITES = {
    "youtube":        "https://www.youtube.com",
    "google":         "https://www.google.com",
    "facebook":       "https://www.facebook.com",
    "instagram":      "https://www.instagram.com",
    "twitter":        "https://www.twitter.com",
    "x":              "https://www.x.com",
    "whatsapp":       "https://web.whatsapp.com",
    "gmail":          "https://mail.google.com",
    "github":         "https://www.github.com",
    "stackoverflow":  "https://stackoverflow.com",
    "reddit":         "https://www.reddit.com",
    "netflix":        "https://www.netflix.com",
    "amazon":         "https://www.amazon.in",
    "flipkart":       "https://www.flipkart.com",
    "wikipedia":      "https://www.wikipedia.org",
    "discord":        "https://discord.com",
    "linkedin":       "https://www.linkedin.com",
    "maps":           "https://maps.google.com",
    "google maps":    "https://maps.google.com",
    "drive":          "https://drive.google.com",
    "google drive":   "https://drive.google.com",
    "meet":           "https://meet.google.com",
    "google meet":    "https://meet.google.com",
    "paytm":          "https://www.paytm.com",
    "chat gpt":       "https://chat.openai.com",
    "chatgpt":        "https://chat.openai.com",
    "gemini":         "https://gemini.google.com",
}

# Process names for closing (keyword → process exe)
CLOSE_PROCESS_MAP = {
    "calculator":     ["CalculatorApp.exe", "calc.exe"],
    "notepad":        ["notepad.exe"],
    "paint":          ["mspaint.exe"],
    "chrome":         ["chrome.exe"],
    "brave":          ["brave.exe"],
    "firefox":        ["firefox.exe"],
    "edge":           ["msedge.exe"],
    "vlc":            ["vlc.exe"],
    "spotify":        ["Spotify.exe"],
    "discord":        ["Discord.exe"],
    "word":           ["WINWORD.EXE"],
    "excel":          ["EXCEL.EXE"],
    "powerpoint":     ["POWERPNT.EXE"],
    "vs code":        ["Code.exe"],
    "vscode":         ["Code.exe"],
    "visual studio code": ["Code.exe"],
    "teams":          ["Teams.exe"],
    "zoom":           ["Zoom.exe"],
    "skype":          ["Skype.exe"],
    "task manager":   ["Taskmgr.exe"],
    "cmd":            ["cmd.exe"],
    "command prompt": ["cmd.exe"],
}

def try_open_app(app_name: str) -> str:
    """Try to open an application by name. Returns reply message."""
    name_lower = app_name.lower().strip()

    # Check known apps dict
    for key, exe in KNOWN_APPS.items():
        if key in name_lower or name_lower in key:
            try:
                if exe.endswith(":"):   # ms-settings: style URI
                    os.startfile(exe)
                else:
                    subprocess.Popen(exe, shell=True,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                return f"Opening {app_name.title()}, Boss."
            except Exception as e:
                return f"Sorry Boss, couldn't open {app_name}: {e}"

    # Fallback: try running it directly as a command
    try:
        subprocess.Popen(name_lower, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)
        return f"Attempting to open {app_name.title()}, Boss."
    except Exception:
        pass

    return f"Sorry Boss, I don't know how to open {app_name}."

def try_open_website(site_name: str) -> str:
    """Open a website by name or URL."""
    name_lower = site_name.lower().strip()

    # Check known sites
    for key, url in KNOWN_SITES.items():
        if key in name_lower or name_lower in key:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            return f"Opening {key.title()} for you, Boss."

    # If it already looks like a URL
    if "." in name_lower and " " not in name_lower:
        url = name_lower if name_lower.startswith("http") else f"https://{name_lower}"
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        return f"Opening {url}, Boss."

    # Search Google as fallback
    search_url = f"https://www.google.com/search?q={site_name.replace(' ', '+')}"
    threading.Thread(target=webbrowser.open, args=(search_url,), daemon=True).start()
    return f"Searching Google for {site_name}, Boss."

def try_close_app(app_name: str) -> str:
    """
    Kill processes by name using psutil (reliable on Windows for all app types).
    Tries three strategies:
      1. Match known process names from CLOSE_PROCESS_MAP
      2. Fuzzy match any running process name/cmdline against app_name
      3. subprocess taskkill as last resort
    """
    name_lower = app_name.lower().strip()
    killed_names = []

    # ── Strategy 1: check known process map ──────────────────
    target_exes = []
    for key, procs in CLOSE_PROCESS_MAP.items():
        if key in name_lower or name_lower in key:
            target_exes.extend(procs)

    if target_exes:
        for proc_obj in psutil.process_iter(['name', 'pid']):
            try:
                pname = proc_obj.info['name'] or ''
                if any(pname.lower() == t.lower() for t in target_exes):
                    proc_obj.kill()
                    killed_names.append(pname)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        if killed_names:
            return f"Closed {app_name.title()}, Boss."

    # ── Strategy 2: fuzzy match any running process ───────────
    # Search process name and command line for the app name
    for proc_obj in psutil.process_iter(['name', 'pid', 'cmdline']):
        try:
            pname = (proc_obj.info['name'] or '').lower()
            cmdline = ' '.join(proc_obj.info['cmdline'] or []).lower()
            # Match if app_name words appear in process name or cmdline
            if name_lower in pname or name_lower in cmdline:
                proc_obj.kill()
                killed_names.append(proc_obj.info['name'])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    if killed_names:
        unique = list(set(killed_names))
        return f"Closed {', '.join(unique)}, Boss."

    # ── Strategy 3: taskkill via subprocess (last resort) ─────
    # Works for apps not visible in psutil (e.g. some UWP/sandbox apps)
    try:
        r = subprocess.run(
            ['taskkill', '/f', '/im', f'{name_lower}.exe'],
            capture_output=True, text=True
        )
        if r.returncode == 0:
            return f"Closed {app_name.title()}, Boss."
    except Exception:
        pass

    return f"Sorry Boss, I couldn't find {app_name.title()} running to close it."


# ─────────────────────────────────────────────
# Volume control
# ─────────────────────────────────────────────
def volume_up(times: int = 4) -> str:
    for _ in range(times):
        pyautogui.press("volumeup")
    return "Volume increased, Boss."

def volume_down(times: int = 4) -> str:
    for _ in range(times):
        pyautogui.press("volumedown")
    return "Volume decreased, Boss."

def volume_mute() -> str:
    pyautogui.press("volumemute")
    return "Volume muted, Boss."

def volume_set_level(level: int) -> str:
    """Set volume to approximate level 0-100 using nircmd if available, else press keys."""
    try:
        # nircmd is the best way; fall back to key presses
        subprocess.Popen(
            f'nircmd.exe setsysvolume {int(level / 100 * 65535)}',
            shell=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        return f"Volume set to {level}%, Boss."
    except Exception:
        # Fallback: mute then press volumeup N times
        pyautogui.press("volumemute")   # mute first
        pyautogui.press("volumemute")   # unmute
        presses = int(level / 2)        # rough: ~50 presses = 100%
        for _ in range(min(presses, 50)):
            pyautogui.press("volumeup")
        return f"Volume approximately set to {level}%, Boss."

# ─────────────────────────────────────────────
# Emotion detection
# ─────────────────────────────────────────────
def _find_camera_index() -> int:
    import cv2
    for idx in range(4):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            ret, frame = cap.read()
            cap.release()
            if ret and frame is not None and frame.size > 0:
                print(f"[Camera] Using index {idx}")
                return idx
        else:
            cap.release()
    return 0

def detect_emotion_once() -> dict:
    import cv2
    from tensorflow.keras.models import load_model as lm
    emotion_labels = ['Angry','Disgust','Fear','Happy','Sad','Surprise','Neutral']

    try:
        emotion_model = lm("emotion_model.h5", compile=False)
    except Exception as e:
        return {"error": f"Could not load emotion model: {e}"}

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    cam_idx = _find_camera_index()
    cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        return {"error": f"Webcam at index {cam_idx} could not be opened."}

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    result      = {"label": None, "confidence": 0, "image": None, "message": ""}
    WARMUP      = 20
    frame_count = 0
    start_time  = time.time()

    while time.time() - start_time < 12:
        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.05); continue
        frame_count += 1
        if frame_count < WARMUP:
            continue

        preview = frame.copy()
        cv2.putText(preview, "JARVIS: Scanning...", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 212, 255), 2)
        cv2.imshow("JARVIS Emotion Scanner", preview)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

        gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.1, 3, minSize=(60,60))
        if len(faces) == 0:
            faces = face_cascade.detectMultiScale(gray, 1.05, 2, minSize=(40,40))

        if len(faces) > 0:
            x, y, w, h = max(faces, key=lambda f: f[2]*f[3])
            x, y = max(0,x), max(0,y)
            w = min(w, frame.shape[1]-x); h = min(h, frame.shape[0]-y)

            roi = cv2.resize(gray[y:y+h, x:x+w], (64,64)).astype("float32")/255.0
            roi = np.expand_dims(roi, axis=(0,-1))
            pred  = emotion_model.predict(roi, verbose=0)[0]
            label = emotion_labels[np.argmax(pred)]
            conf  = float(np.max(pred)) * 100

            cv2.rectangle(frame, (x,y), (x+w,y+h), (0,212,255), 2)
            cv2.rectangle(frame, (x,y-35), (x+w,y), (0,212,255), cv2.FILLED)
            cv2.putText(frame, f"{label} {conf:.0f}%", (x+4,y-8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0,0,0), 2)
            cv2.imshow("JARVIS Emotion Scanner", frame)
            cv2.waitKey(1500)

            _, buf    = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            img_b64   = base64.b64encode(buf).decode("utf-8")
            msg       = f"Boss, you seem to be {label.lower()} with {conf:.0f}% confidence."
            result    = {"label": label, "confidence": round(conf,1), "image": img_b64, "message": msg}
            break

    cap.release()
    cv2.destroyAllWindows()
    if result["label"] is None:
        result["message"] = (
            "Sorry Boss, I couldn't detect a face. Make sure your face is "
            "well-lit and clearly visible to the camera."
        )
    return result

# ══════════════════════════════════════════════
#  Parse "open X" / "close X" from a query
# ══════════════════════════════════════════════
def extract_target(query: str, verbs: list) -> Optional[str]:
    """Extract what comes after a verb. E.g. 'open google' -> 'google'."""
    q = query.lower().strip()
    for verb in verbs:
        if q.startswith(verb + ' '):
            rest = q[len(verb):].strip()
            if rest:
                return rest
    return None

def is_website_like(name: str) -> bool:
    """Guess whether name refers to a website vs desktop app."""
    web_hints = list(KNOWN_SITES.keys()) + [".com", ".org", ".net", ".in", ".io", "website", "site"]
    return any(h in name.lower() for h in web_hints)

# ══════════════════════════════════════════════
#              COMMAND DISPATCHER
# ══════════════════════════════════════════════

def analyze_intent_gemini(query: str) -> dict:
    """Use Gemini to detect automation intents and return parsed JSON."""
    system_prompt = """You are a command execution parser for a JARVIS system.

CRITICAL RULE:
You MUST respond ONLY in JSON. No extra text. No explanation. No personality.

STEP 1: Detect automation intent.

If input contains ANY of:
start, run, open, launch, activate, execute

AND contains ANY of:
coding, research, entertainment, cleanup

OR even loosely implies them (like "I want to code", "play music", "clean system")

→ RETURN:

{
  "type": "automation",
  "routine": "<coding_setup | research_mode | entertainment_mode | system_cleanup>"
}

STEP 2: Otherwise RETURN:

{
  "type": "chat",
  "message": "<short normal reply>"
}

MAPPING:
coding → coding_setup  
research → research_mode  
entertainment → entertainment_mode  
cleanup → system_cleanup  

REMEMBER:
- NEVER ask questions
- NEVER suggest tools
- NEVER behave like assistant when automation is detected
- ONLY JSON OUTPUT"""
    try:
        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": query}]
        text = call_openrouter(messages, timeout=20)
        
        # Parse potential markdown json blocks
        if text.startswith("```json"):
            text = text[7:-3].strip()
        elif text.startswith("```"):
            text = text[3:-3].strip()
            
        return json.loads(text)
    except Exception as e:
        print(f"[Intent Parsing Error] {e}")
        return None

def dispatch(query: str) -> dict:
    """
    Central command router.
    Returns {"reply": "...", "action": "...", "data": {...}}
    """
    q = query.lower().strip()
    if not q:
        return {"reply": "I didn't catch that, Boss.", "action": "none"}

    # ── Volume ──────────────────────────────────
    if any(x in q for x in ["volume up", "increase volume", "turn up volume", "louder"]):
        # Check if a specific level is mentioned
        level_match = re.search(r'(\d+)\s*%?', q)
        if level_match and ("set" in q or "percent" in q or "%" in q):
            rep = volume_set_level(int(level_match.group(1)))
        else:
            rep = volume_up()
        speak(rep)
        return {"reply": rep, "action": "volume_up"}

    if any(x in q for x in ["volume down", "decrease volume", "turn down volume", "quieter", "lower volume"]):
        rep = volume_down()
        speak(rep)
        return {"reply": rep, "action": "volume_down"}

    if any(x in q for x in ["mute", "volume mute", "silence"]):
        rep = volume_mute()
        speak(rep)
        return {"reply": rep, "action": "volume_mute"}

    if re.search(r'set volume.+?(\d+)', q) or re.search(r'volume.+?(\d+)\s*%', q):
        level_match = re.search(r'(\d+)', q)
        rep = volume_set_level(int(level_match.group(1))) if level_match else volume_up()
        speak(rep)
        return {"reply": rep, "action": "volume_set"}

    # ── Close app / website ─────────────────────
    if q.startswith("close ") or q.startswith("shut ") or q.startswith("kill "):
        target = extract_target(q, ["close", "shut", "kill"])
        if target:
            rep = try_close_app(target)
            speak(rep)
            return {"reply": rep, "action": "close_app"}

    # ── Open app or website ─────────────────────
    if q.startswith("open ") or q.startswith("launch ") or q.startswith("start "):
        target = extract_target(q, ["open", "launch", "start"])
        if target:
            if is_website_like(target):
                rep = try_open_website(target)
                speak(rep)
                return {"reply": rep, "action": "open_website"}
            else:
                rep = try_open_app(target)
                if "don't know" in rep.lower():
                    rep = try_open_website(target)
                speak(rep)
                return {"reply": rep, "action": "open_app"}

    # Website shortcuts without "open"
    for site_key, url in KNOWN_SITES.items():
        if site_key in q and any(v in q for v in ["go to", "show me", "play", "watch", "search"]):
            rep = f"Opening {site_key.title()}, Boss."
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            speak(rep)
            return {"reply": rep, "action": "open_website", "url": url}

    # ── Schedule ────────────────────────────────
    if any(x in q for x in ["schedule", "timetable", "time table", "class", "today's class"]):
        day   = cal_day().lower()
        sched = WEEK_SCHEDULE.get(day, "No schedule found.")
        rep   = f"Today is {day.capitalize()}, Boss. {sched}"
        speak(rep)
        return {"reply": rep, "action": "schedule"}

    # ── System condition ─────────────────────────
    if any(x in q for x in ["system condition", "cpu", "ram", "battery", "memory",
                              "system status", "how is my laptop", "performance"]):
        cond = get_system_condition()
        speak(cond["message"])
        return {"reply": cond["message"], "action": "system_condition", "data": cond}

    # ── Time ────────────────────────────────────
    if "time" in q and not "timetable" in q:
        t   = time.strftime("%I:%M %p")
        rep = f"The current time is {t}, Boss."
        speak(rep)
        return {"reply": rep, "action": "time"}

    # ── Date / day ──────────────────────────────
    if any(x in q for x in ["date", "today", "what day"]):
        d   = datetime.datetime.now().strftime("%A, %d %B %Y")
        rep = f"Today is {d}, Boss."
        speak(rep)
        return {"reply": rep, "action": "date"}

    # ── Emotion detection ────────────────────────
    emotion_triggers = ["how do i look", "how am i looking", "my emotion", "detect emotion",
                        "what is my emotion", "am i looking sad", "check my mood",
                        "what mood", "how am i feeling", "my face"]
    if any(t in q for t in emotion_triggers):
        speak("Let me check that for you, Boss. Opening the camera.")
        res = detect_emotion_once()
        if res.get("error"):
            speak(res["error"])
            return {"reply": res["error"], "action": "emotion_error"}
        speak(res["message"])
        return {"reply": res["message"], "action": "emotion_detect",
                "label": res["label"], "confidence": res["confidence"],
                "image": res.get("image")}

    # ── Greeting/farewell (intents model) ─────────
    farewell_words = ["bye", "goodbye", "see you", "take care", "exit", "quit jarvis"]
    if any(w in q for w in farewell_words):
        rep = "Goodbye, Boss. See you soon!"
        speak(rep)
        return {"reply": rep, "action": "farewell"}

    # ── Jarvis stop (interrupt speech) ──────────
    stop_words = ["stop", "jarvis stop", "stop talking", "be quiet", "shut up jarvis", "stop speaking"]
    if any(q == sw or q.endswith(sw) for sw in stop_words):
        stop_speaking_now()
        return {"reply": "Stopped, Boss.", "action": "stop"}

    # ── Check learned knowledge FIRST (priority over intents model) ──
    learned = find_learned_answer(q)
    if learned:
        add_to_history("user", query)
        add_to_history("assistant", learned)
        speak(learned)
        return {"reply": learned, "action": "learned"}

    # ── Pure greetings/thanks only → local intents model ──────────
    # Question words (what, who, how, why, when, where) are intentionally
    # excluded — those should go to Gemini for accurate knowledge answers.
    pure_greeting_words = ["hi", "hello", "hey", "good morning", "good evening",
                           "good afternoon", "thanks", "thank you"]
    question_words      = ["what", "who", "how", "why", "when", "where", "which",
                           "explain", "tell me", "define", "describe"]

    is_question = any(w in q for w in question_words)
    is_greeting = any(w in q for w in pure_greeting_words)

    # Only use local model for clear greetings that are NOT knowledge questions
    if is_greeting and not is_question:
        try:
            rep = chat_model_respond(q)
            if rep and "not sure" not in rep.lower():
                speak(rep)
                return {"reply": rep, "action": "chat_model"}
        except Exception:
            pass

    # ── Email Automation ─────────────────────────
    if any(x in q for x in ["send email", "send mail", "write email", "compose mail"]):
        recipient = "recipient@example.com"
        subject = "Project Update"
        # Extract recipient if possible (e.g. "send mail to rishabh")
        to_match = re.search(r'(?:to|unto)\s+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|[a-zA-Z]+)', q)
        if to_match:
            recipient = to_match.group(1)
            if "@" not in recipient:
                # If just a name, maybe it's a contact? For now just use as-is or placeholder
                recipient = f"{recipient}@example.com"
        
        sub_match = re.search(r'subject\s+(?:is\s+)?(.+)', q)
        if sub_match:
            subject = sub_match.group(1).title()
            
        rep = f"Opening email composer for {recipient}, Boss."
        speak(rep)
        return {"reply": rep, "action": "open_email", "data": {"to": recipient, "subject": subject}}

    # ── Gemini AI — all knowledge questions and everything else ──────
    add_to_history("user", query)
    
    # Use intelligent command parser first for open-ended queries
    intent_data = analyze_intent_gemini(query)
    
    if intent_data and intent_data.get("type") == "automation":
        routine = intent_data.get("routine")
        rep = f"Initiating {routine.replace('_', ' ')} routine, Boss."
        speak(rep)
        return {"reply": rep, "action": "run_automation", "routine": routine, "type": "automation"}
        
    elif intent_data and intent_data.get("type") == "chat":
        rep = intent_data.get("message", "I didn't quite get that.")
        add_to_history("assistant", rep)
        speak(rep)
        return {"reply": rep, "action": "gemini"}
        
    else:
        # Fallback to standard ask_gemini if intent parsing completely fails
        rep = ask_gemini(query)
        add_to_history("assistant", rep)
        speak(rep)
        return {"reply": rep, "action": "gemini"}


# ══════════════════════════════════════════════
#                  API ROUTES
# ══════════════════════════════════════════════

@app.route("/api/listen", methods=["GET", "POST"])
def api_listen():
    """
    Trigger Python speech recognition.
    Accepts GET (no preflight) and POST.
    Returns: { "text": "...", "error": null }
    """
    global _is_listening
    if _is_listening:
        return jsonify({"text": None, "error": "Already listening. Please wait."})

    result = listen_once(timeout=10, phrase_time_limit=10)
    return jsonify(result)


@app.route("/api/command", methods=["GET", "POST"])
def api_command():
    # Accept GET (no CORS preflight) or POST
    if request.method == "GET":
        query = request.args.get("q", "").strip()
    else:
        data  = request.get_json(force=True) or {}
        query = data.get("query", data.get("q", "")).strip()

    if not query:
        return jsonify({"reply": "Empty command, Boss.", "action": "none"})

    print(f"[Command] Received: {query}")
    result = dispatch(query)
    return jsonify(result)


@app.route("/api/emotion", methods=["GET"])
def api_emotion():
    speak("Opening camera for emotion detection, Boss.")
    res = detect_emotion_once()
    if res.get("error"):
        return jsonify({"reply": res["error"], "action": "emotion_error"}), 500
    speak(res["message"])
    return jsonify({"reply": res["message"], "action": "emotion_detect",
                    "label": res["label"], "confidence": res["confidence"],
                    "image": res.get("image")})


@app.route("/api/system", methods=["GET"])
def api_system():
    return jsonify(get_system_condition())


@app.route("/api/greeting", methods=["GET"])
def api_greeting():
    msg = get_greeting()
    speak(msg)
    return jsonify({"reply": msg, "action": "greeting"})


@app.route("/api/speak", methods=["POST", "OPTIONS"])
def api_speak():
    if request.method == "OPTIONS": return jsonify({"ok": True})
    data = request.get_json(force=True)
    text = data.get("text", "")
    if text:
        speak(text)
    return jsonify({"ok": True})


@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify({"status": "online", "jarvis": "ready", "listening": _is_listening,
                    "learned_count": len(_load_learned().get("learned", []))})


@app.route("/api/stop", methods=["GET", "POST"])
def api_stop():
    """Stop Jarvis from speaking immediately."""
    stop_speaking_now()
    return jsonify({"ok": True, "reply": "Stopped, Boss."})


@app.route("/api/learn", methods=["POST", "OPTIONS"])
def api_learn():
    if request.method == "OPTIONS": return jsonify({"ok": True})
    """
    Teach Jarvis something new.
    POST body: {"question": "...", "answer": "..."}
    """
    body     = request.get_json(force=True) or {}
    question = body.get("question", "").strip()
    answer   = body.get("answer", "").strip()
    if not question or not answer:
        return jsonify({"ok": False, "error": "Both question and answer are required."}), 400
    learn_new(question, answer)
    msg = f"Got it, Boss! I've learned: '{question[:50]}'"
    speak(msg)
    return jsonify({"ok": True, "reply": msg})


@app.route("/api/learned", methods=["GET"])
def api_learned():
    """Return all learned Q&A pairs with index IDs."""
    data = _load_learned()
    items_with_id = [
        {"id": i, "question": item["question"], "answer": item["answer"]}
        for i, item in enumerate(data["learned"])
    ]
    return jsonify({"count": len(items_with_id), "items": items_with_id})


@app.route("/api/learn/delete", methods=["POST", "OPTIONS"])
def api_learn_delete():
    if request.method == "OPTIONS": return jsonify({"ok": True})
    """Delete a learned entry by index."""
    body = request.get_json(force=True) or {}
    idx  = body.get("id")
    if idx is None:
        return jsonify({"ok": False, "error": "Missing id"}), 400
    with _learn_lock:
        data = _load_learned()
        lst  = data["learned"]
        if not (0 <= int(idx) < len(lst)):
            return jsonify({"ok": False, "error": "Invalid id"}), 400
        removed = lst.pop(int(idx))
        _save_learned(data)
    return jsonify({"ok": True, "removed": removed["question"]})


@app.route("/api/learn/update", methods=["POST", "OPTIONS"])
def api_learn_update():
    if request.method == "OPTIONS": return jsonify({"ok": True})
    """Update a learned entry by index."""
    body     = request.get_json(force=True) or {}
    idx      = body.get("id")
    question = body.get("question", "").strip()
    answer   = body.get("answer", "").strip()
    if idx is None or not question or not answer:
        return jsonify({"ok": False, "error": "Missing id, question or answer"}), 400
    with _learn_lock:
        data = _load_learned()
        lst  = data["learned"]
        if not (0 <= int(idx) < len(lst)):
            return jsonify({"ok": False, "error": "Invalid id"}), 400
        lst[int(idx)]["question"] = question
        lst[int(idx)]["answer"]   = answer
        _save_learned(data)
    return jsonify({"ok": True, "reply": "Updated, Boss!"})


@app.route("/api/history", methods=["GET"])
def api_history():
    """Return recent conversation history."""
    return jsonify({"history": _conversation_history[-MAX_HISTORY:]})




# ─────────────────────────────────────────────
# Fake News Detection (News Guard)
# ─────────────────────────────────────────────
@app.route("/api/detect-news", methods=["POST"])
def detect_news_api():
    data = request.json
    url = data.get("url")
    raw_text = data.get("text")

    if not url and not raw_text:
        return jsonify({"error": "No URL or text provided"}), 400

    article_title = "User Provided Text"
    article_content = raw_text

    if url:
        print(f"[NewsGuard] Scraping: {url}")
        scrape_res = news_detector.get_article_content(url)
        if not scrape_res["success"]:
            return jsonify({"error": f"Failed to scrape article: {scrape_res['error']}"}), 500
        article_title = scrape_res["title"]
        article_content = scrape_res["content"]

    # 1. Heuristic Analysis
    red_flags, score_reduction = news_detector.run_heuristics(article_title, article_content)

    # 2. Gemini Fact Check
    print("[NewsGuard] Performing AI Fact-Check...")
    fact_check_prompt = f"""
    Analyze the following news article for credibility and truthfulness.
    Title: {article_title}
    Content: {article_content[:4000]}
    
    Tasks:
    1. Use your integrated Google Search engine to verify the key facts against current real-time news and trusted sources.
    2. Check if the story has been recently debunked by fact-checkers.
    3. Identify logical fallacies or manipulative language.
    4. Determine the overall credibility score (0 to 100).
    5. Provide a short verdict (Real, Suspicious, Fake, or Satire).
    6. List major red flags or the trusted sources that corroborate the story.

    Return ONLY a JSON object in this format:
    {{
      "ai_score": 85,
      "verdict": "Real",
      "explanation": "Brief explanation...",
      "ai_flags": ["Flag 1", "Flag 2"]
    }}
    """
    
    try:
        # We use a dedicated call to Gemini with Google Search Grounding for this
        ai_response_text = ask_gemini_search(fact_check_prompt)
        # Try to extract JSON from the response
        json_match = re.search(r'\{.*\}', ai_response_text, re.DOTALL)
        if json_match:
            ai_data = json.loads(json_match.group(0))
        else:
            ai_data = {
                "ai_score": 50,
                "verdict": "Uncertain",
                "explanation": "AI could not reach a definitive conclusion.",
                "ai_flags": ["Format Error: AI response was not JSON"]
            }
    except Exception as e:
        print(f"[NewsGuard] AI Error: {e}")
        ai_data = {"ai_score": 50, "verdict": "Error", "explanation": f"AI analysis failed: {e}", "ai_flags": []}

    # 3. Combine results
    final_score = max(0, ai_data.get("ai_score", 50) - score_reduction)
    
    # Adjust verdict based on score reduction if needed
    final_verdict = ai_data.get("verdict", "Unknown")
    if score_reduction > 30 and final_verdict == "Real":
        final_verdict = "Suspicious (High Red Flags)"

    response = {
        "title": article_title,
        "final_score": final_score,
        "verdict": final_verdict,
        "explanation": ai_data.get("explanation"),
        "red_flags": list(set(red_flags + ai_data.get("ai_flags", []))),
        "heuristics_score_hit": score_reduction
    }

    return jsonify(response)

# ─────────────────────────────────────────────
# Smart Task Automation
# ─────────────────────────────────────────────
ROUTINES = {
    "coding_setup": [
        {"type": "app", "name": "vs code", "msg": "Launching VS Code..."},
        {"type": "site", "name": "github", "msg": "Opening GitHub..."},
        {"type": "app", "name": "spotify", "msg": "Starting Spotify..."},
        {"type": "site", "name": "stackoverflow", "msg": "Ready for research."}
    ],
    "research_mode": [
        {"type": "site", "name": "google", "msg": "Opening Google Search..."},
        {"type": "site", "name": "wikipedia", "msg": "Opening Wikipedia..."},
        {"type": "site", "name": "chatgpt", "msg": "Preparing AI Assistant..."},
        {"type": "app", "name": "notepad", "msg": "Opening Notes..."}
    ],
    "entertainment": [
        {"type": "site", "name": "youtube", "msg": "Opening YouTube..."},
        {"type": "site", "name": "netflix", "msg": "Opening Netflix..."},
        {"type": "app", "name": "spotify", "msg": "Launching Spotify Music..."}
    ],
    "system_cleanup": [
        {"type": "close", "name": "chrome", "msg": "Closing browsers..."},
        {"type": "close", "name": "vlc", "msg": "Stopping media players..."},
        {"type": "close", "name": "notepad", "msg": "Closing background tools..."},
        {"type": "msg", "name": "system", "msg": "System cleanup complete, Boss."}
    ]
}

@app.route("/api/automation/run", methods=["POST"])
def automation_run():
    data = request.json
    routine_key = data.get("routine")
    custom_query = data.get("query")

    tasks = []
    if routine_key and routine_key in ROUTINES:
        tasks = ROUTINES[routine_key]
    elif custom_query:
        # Simple parsing for custom commands like "Start my coding setup"
        q = custom_query.lower()
        if "coding" in q or "setup" in q:
            tasks = ROUTINES["coding_setup"]
        elif "research" in q:
            tasks = ROUTINES["research_mode"]
        elif "entertainment" in q or "movie" in q:
            tasks = ROUTINES["entertainment"]
        elif "cleanup" in q or "clear" in q:
            tasks = ROUTINES["system_cleanup"]
        else:
            # Try to dispatch it as a single command
            res = dispatch(custom_query)
            return jsonify({"success": True, "tasks": [{"msg": res['reply'], "status": "done"}]})

    # Execute tasks in separate threads to avoid blocking, 
    # but the frontend will handle the sequential visual feedback.
    # Here we just return the task list for the frontend to "execute" visually.
    
    def execute_task(t):
        try:
            if t["type"] == "app":
                try_open_app(t["name"])
            elif t["type"] == "site":
                try_open_website(t["name"])
            elif t["type"] == "close":
                try_close_app(t["name"])
            elif t["type"] == "msg":
                speak(t["msg"])
        except Exception as e:
            print(f"[Automation] Task error: {e}")

    # Real execution
    for task in tasks:
        threading.Thread(target=execute_task, args=(task,), daemon=True).start()

    return jsonify({"success": True, "tasks": tasks})


@app.route("/api/live-news", methods=["GET"])
def live_news_api():
    """Returns a list of trending news with basic analysis."""
    print("[NewsGuard] Fetching live trending news...")
    headlines = news_detector.get_trending_news()
    
    # Analyze a few of them for the 'live' feel
    live_feed = []
    for item in headlines[:5]:
        # Perform a quick heuristic check
        flags, reduction = news_detector.run_heuristics(item['title'], "")
        live_feed.append({
            "title": item['title'],
            "score": 100 - reduction,
            "verdict": "Likely Real" if reduction < 20 else "Suspicious",
            "flags": flags
        })
        
    return jsonify({"feed": live_feed})

# ─────────────────────────────────────────────
# Serve frontend (eliminates file:// CORS issues)
# ─────────────────────────────────────────────
@app.route("/")
def serve_index():
    return send_from_directory('.', 'index.html')

@app.route("/<path:filename>")
def serve_static(filename):
    return send_from_directory('.', filename)


# ─────────────────────────────────────────────
if __name__ == "__main__":
    import webbrowser as _wb
    print("=" * 55)
    print("  J.A.R.V.I.S — http://localhost:5000")
    print("  Opening browser automatically...")
    print("=" * 55)
    # speak(get_greeting()) # Let the JS frontend handle the sequential greeting
    # Open browser after 1.5s (let server bind first)
    threading.Timer(1.5, lambda: _wb.open("http://localhost:5000")).start()
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
