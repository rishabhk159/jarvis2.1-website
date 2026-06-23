
import datetime
import os
import sys
import time
import webbrowser
import pyautogui
import pyttsx3 #!pip install pyttsx3
import speech_recognition as sr
import json
import pickle
from tensorflow.keras.models import load_model
from tensorflow.keras.preprocessing.sequence import pad_sequences
import random
import numpy as np
import psutil
import subprocess
# from elevenlabs import generate, play
# from elevenlabs import set_api_key
# from api_key import api_key_data
import google.generativeai as genai
from apikey import api_key_data, gemini_model_name  # import both API key and model name

# Configure the Gemini client
genai.configure(api_key=api_key_data)

# Load the model using the name from apikey.py
gemini_model = genai.GenerativeModel(gemini_model_name)


genai.configure(api_key=api_key_data)
gemini_model = genai.GenerativeModel("models/gemini-2.5-pro")

# set_api_key(api_key_data)

# def engine_talk(query):
#     audio = generate(
#         text=query, 
#         voice='Grace',
#         model="eleven_monolingual_v1"
#     )
#     play(audio)
from emotion_detector import detect_emotion
from speaker import speak

with open("intents.json") as file:
   data = json.load(file)

model = load_model("chat_model.h5")

with open("tokenizer.pkl", "rb") as f:
    tokenizer=pickle.load(f)

with open("label_encoder.pkl", "rb") as encoder_file:
    label_encoder=pickle.load(encoder_file)

def initialize_engine():
    engine = pyttsx3.init("sapi5")
    voices = engine.getProperty('voices')
    engine.setProperty('voice', voices[0].id)
    rate = engine.getProperty('rate')
    engine.setProperty('rate', rate-50)
    volume = engine.getProperty('volume')
    engine.setProperty('volume', volume+0.25)
    return engine

def speak(text):
    engine = initialize_engine()
    engine.say(text)
    engine.runAndWait()

def command(mic_index=None):
    import speech_recognition as sr
    r = sr.Recognizer()

    if mic_index is not None:
        mic = sr.Microphone(device_index=mic_index)
    else:
        mic = sr.Microphone()  # default

    with mic as source:
        r.adjust_for_ambient_noise(source, duration=0.5)
        print("Listening.......", end="", flush=True)
        r.pause_threshold = 1.0
        r.phrase_threshold = 0.3
        r.sample_rate = 48000
        r.dynamic_energy_threshold = True
        r.operation_timeout = 5
        r.non_speaking_duration = 0.5
        r.dynamic_energy_adjustment = 2
        r.energy_threshold = 4000
        r.phrase_time_limit = 10
        audio = r.listen(source)

    try:
        print("\r", end="", flush=True)
        print("Recognizing......", end="", flush=True)
        query = r.recognize_google(audio, language='en-in')
        print(f"\nYou said: {query}")
        return query.lower()
    except sr.UnknownValueError:
        speak("Sorry Boss, I didn't catch that.")
        return ""
    except sr.RequestError:
        speak("Sorry Boss, my speech service is down.")
        return ""


def cal_day():
    day = datetime.datetime.today().weekday() + 1
    day_dict={
        1:"Monday",
        2:"Tuesday",
        3:"Wednesday",
        4:"Thursday",
        5:"Friday",
        6:"Saturday",
        7:"Sunday"
    }
    if day in day_dict.keys():
        day_of_week = day_dict[day]
        print(day_of_week)
    return day_of_week

def wishMe():
    hour = int(datetime.datetime.now().hour)
    t = time.strftime("%I:%M:%p")
    day = cal_day()

    if(hour>=0) and (hour<=12) and ('AM' in t):
        speak(f"Good morning Rishabh, it's {day} and the time is {t}")
    elif(hour>=12)  and (hour<=16) and ('PM' in t):
        speak(f"Good afternoon Rishabh, it's {day} and the time is {t}")
    else:
        speak(f"Good evening Rishabh, it's {day} and the time is {t}")

def social_media(command):
    if 'facebook' in command:
        speak("opening your facebook")
        webbrowser.open("https://www.facebook.com/")
    elif 'whatsapp' in command:
        speak("opening your whatsapp")
        webbrowser.open("https://web.whatsapp.com/")
    elif 'discord' in command:
        speak("opening your discord server")
        webbrowser.open("https://discord.com/")
    elif 'instagram' in command:
        speak("opening your instagram")
        webbrowser.open("https://www.instagram.com")
    elif 'youtube' in command:
        speak("opening your youtube")
        webbrowser.open("https://www.youtube.com")
    else:
        speak("No result found")

def schedule():
    day = cal_day().lower()
    speak("Boss today's schedule is ")
    week={
    "monday": "Boss, from 9:00 to 9:55 you have Maths class, from 10:00 to 10:55 you have Compiler Design class, from 11:00 to 11:55 you don't have any class , from 12:00 to 1:00 you have a break, and today you have Network  Lab from 1:00 onwards.",
    "tuesday": "Boss, from 9:00 to 9:55 you have Data base management system  class, from 10:00 to 10:55 you have Software Quallity Assurance class , from 11:00 to 11:55 you have Compiler Design  class, from 12:00 to 1:00 you have a break,from 1:00 to 1:55 you have Computer Network class, and today you dont have any lab boss.",
    "wednesday": "Boss, today from 9:00 to 9:55 you have maths class. From 10:00 to 10:55 you have Data base management System  class, from 11:00 to 11:55 you have Computer Network  class, from 12:00 to 1:00 you have a break , from 1:00 to 1:55 you have  Software quallity Assurance class , and today you dont have any lab boss.",
    "thursday": "Boss, today you have a full day of classes. From 9:00 to 10:55 you have Computer Networks class, from 10:00 to 10:55 you have  Maths  class, from 11:00 to 11:55 you have Software Quality Assurance class,from 12:00 to 1:00 you have a break , from 1:00 to 1:55 you have Compiler Design class and today you have Compiler Design lab from 2:00 onwards.",
    "friday": "Boss, today. From 9:00 to 11:55 you have Database Management system lab , from 12:00 to 1:00 you have a break,form 1:00 to 1:55 you have Maths class ,and from 2:00 to 2:55 you have Database management system class.",
    "saturday": "Boss, today you have a holiday,but keep an eye on upcoming deadlines and use this time to catch up on any reading or project work.",
    "sunday": "Boss, today is a holiday, but keep an eye on upcoming deadlines and use this time to catch up on any reading or project work ."
    }
    if day in week.keys():
        speak(week[day])

def openApp(command):
    if "calculator" in command:
        speak("opening calculator")
        os.startfile('C:\\Windows\\System32\\calc.exe')
    elif "notepad" in command:
        speak("opening notepad")
        os.startfile('C:\\Windows\\System32\\notepad.exe')
    elif "paint" in command:
        speak("opening paint")
        os.startfile('C:\\Users\\risha\\Desktop\\Paint - Shortcut.lnk')
    elif "chrome" in command:
        speak("opening chrome")
        os.startfile(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    elif "brave" in command:
        speak("opening brave")
        os.startfile(r'C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe')

# Processes that should NEVER be killed by Jarvis
PROTECTED_PROCESSES = {
    "antigravity.exe",
    "language_server_windows_x64.exe",
    "python.exe",
    "pythonw.exe",
    "jarvis.exe",
    "cmd.exe",
    "powershell.exe",
    "explorer.exe",
    "taskmgr.exe",
    "svchost.exe",
    "system",
}

def safe_kill(process_name):
    """Kill only the exact process by name, skipping protected processes."""
    process_name_lower = process_name.lower()
    if process_name_lower in PROTECTED_PROCESSES:
        speak(f"Boss, I cannot close {process_name} as it is a protected process.")
        return False
    killed = False
    for proc in psutil.process_iter(['name', 'pid']):
        try:
            if proc.info['name'] and proc.info['name'].lower() == process_name_lower:
                proc.terminate()  # Graceful first
                proc.wait(timeout=3)
                killed = True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
            try:
                proc.kill()  # Force kill as fallback
                killed = True
            except Exception:
                pass
    return killed

def closeApp(command):
    if "calculator" in command:
        speak("closing calculator")
        # Try UWP Calculator first
        closed = safe_kill("CalculatorApp.exe")
        if not closed:
            safe_kill("calc.exe")
    elif "notepad" in command:
        speak("closing notepad")
        safe_kill("notepad.exe")
    elif "paint" in command:
        speak("closing paint")
        safe_kill("mspaint.exe")
    elif "chrome" in command:
        speak("closing chrome")
        safe_kill("chrome.exe")
    elif "brave" in command:
        speak("closing brave")
        safe_kill("brave.exe")
#end of thProcesses that should NEVER be killed by Jarvis 
def browsing(query):
    if 'google' in query:
        speak("Boss, what should i search on google..")
        s = command().lower()
        webbrowser.open(f"{s}")
_last_gemini_call = 0.0

def ask_gemini(prompt):
    global _last_gemini_call
    import time

    try:
        # Throttle to 15 RPM (1 request per 4 seconds) to avoid quota errors
        elapsed = time.time() - _last_gemini_call
        if elapsed < 4.2:
            time.sleep(4.2 - elapsed)
        _last_gemini_call = time.time()

        for retry in range(3):
            try:
                response = gemini_model.generate_content(prompt)
                reply = response.text
                print(f"Gemini: {reply}")
                speak(reply)
                return
            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "quota" in err_str.lower() or "RESOURCE_EXHAUSTED" in err_str:
                    if retry < 2:
                        wait = 5 * (retry + 1)
                        print(f"Gemini Rate limit, retrying in {wait}s...")
                        time.sleep(wait)
                        continue
                raise e # escalate if out of retries or not a quota error
                
    except Exception as e:
        print(f"Gemini API Error: {e}")
        # Fall back to local neural network intents
        try:
            padded_sequences = pad_sequences(tokenizer.texts_to_sequences([prompt]), maxlen=20, truncating='post')
            result = model.predict(padded_sequences, verbose=0)[0]
            if float(np.max(result)) >= 0.6:
                tag = label_encoder.inverse_transform([np.argmax(result)])[0]
                for i in data['intents']:
                    if i['tag'] == tag:
                        speak(np.random.choice(i['responses']))
                        return
            speak("Sorry Boss, I am experiencing temporary network congestion.")
        except:
            speak("Sorry Boss, I am experiencing temporary network congestion.")

    # elif 'edge' in query:
    #     speak("opening your microsoft edge")
    #     os.startfile()

def condition():
    usage = str(psutil.cpu_percent())
    speak(f"CPU is at {usage} percentage")
    battery = psutil.sensors_battery() 
    percentage = battery.percent
    speak(f"Boss our system have {percentage} percentage battery")

    if percentage>=80:
        speak("Boss we could have enough charging to continue our work") 
    elif percentage>=40 and percentage<=75:
        speak("Boss we should connect our system to charging point to charge our battery")
    else:
        speak("Boss we have very low power, please connect to charging otherwise your laptop  should be off...")

if __name__ == "__main__":
    wishMe()
    # engine_talk("Allow me to introduce myself I am Jarvis, the virtual artificial intelligence and I'm here to assist you with a variety of tasks as best I can, 24 hours a day seven days a week.")
    while True:
        query = command().lower()
        # query  = input("Enter your command-> ")
        if ('facebook' in query) or ('discord' in query) or ('whatsapp' in query) or ('instagram' in query) or ('youtube' in query):
            social_media(query)
        elif ("university time table" in query) or ("schedule" in query):
            schedule()
        elif ("volume up" in query) or ("increase volume" in query):
            pyautogui.press("volumeup")
            speak("Volume increased")
        elif ("volume down" in query) or ("decrease volume" in query):
            pyautogui.press("volumedown")
            speak("Volume decrease")
        elif ("volume mute" in query) or ("mute the sozssssssund" in query):
            pyautogui.press("volumemute")
            speak("Volume muted")
        elif ("open calculator" in query) or ("open notepad" in query) or ("open paint" in query) or ("open chrome" in query):
            openApp(query)
        elif ("close calculator" in query) or ("close notepad" in query) or ("close paint" in query) or ("close chrome" in query):
            closeApp(query)
        elif ("what" in query) or ("who" in query) or ("how" in query) or ("hi" in query) or ("thanks" in query) or ("hello" in query):
                padded_sequences = pad_sequences(tokenizer.texts_to_sequences([query]), maxlen=20, truncating='post')
                result = model.predict(padded_sequences, verbose=0)[0]
                if float(np.max(result)) >= 0.6:
                    tag = label_encoder.inverse_transform([np.argmax(result)])[0]
                    for i in data['intents']:
                        if i['tag'] == tag:
                            speak(np.random.choice(i['responses']))
        elif ("open google" in query) or ("open edge" in query):
            browsing(query)
        elif ("system condition" in query) or ("condition of the system" in query):
            speak("checking the system condition")
            condition()
        elif "how do i look" in query or "how am i looking" in query or "my emotion" in query or "what is my emotion" in query or "am i looking sad" in query:
         speak("Let me check that for you, Boss.")
         detect_emotion()
        elif "gemini" in query or "ask ai" in query or "ask gemini" in query or "Jarvis" in query or "open ai" in query:
             
             # engine_talk("What would you like to ask, Boss?")
             # user_question = input("Enter your question: ").lower()
             #
           speak("What would you like to ask, Boss?")
           user_question = command().lower()
           ask_gemini(user_question)


        elif "exit" in query:
            sys.exit()
# speak("Hello, I'm JARVIS")