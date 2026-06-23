# 🦾 J.A.R.V.I.S. 2.1 — Website HUD & Co-Processing Server

Welcome to the **J.A.R.V.I.S. (Just A Rather Very Intelligent System)** website and backend repository. This repository contains the complete implementation of the web-based J.A.R.V.I.S. sci-fi holographic HUD interface along with its Python co-processing Flask backend. 

The system runs locally to provide hardware access, system automations, local machine learning inference, and cognitive AI capabilities via OpenRouter and Gemini.

---

## 📂 Project Structure

```text
Jarvis 2.0 (Website & Server Repository)
├── index.html                 # Main HUD Web Interface
├── style.css                  # Sci-Fi animations and visual system styling
├── main.js                    # Web App controller logic
├── script.js                  # Speech & UI interaction scripts
├── controller.js              # HUD Canvas/three.js animations controller
│
├── server.py                  # Core Flask server orchestrator and routing APIs
├── apikey.py                  # AI endpoints model rotation config (ignored by git)
├── apikey.py.example          # Template configuration for API credentials
├── emotion_detector.py        # Local computer vision camera classification
├── news_detector.py           # Fact-checking & RSS parsing integration
├── speaker.py                 # TTS voice synthesis helper
├── model_train.py             # Keras NLP model training script
├── model_test.py              # NLP model local validation helper
│
├── intents.json               # Local NLP intent database (Base dictionary)
├── learned_intents.json       # Live memory learning records (persistence data)
├── chat_model.h5              # Pre-trained Keras model for local chat classifications
├── emotion_model.h5           # Pre-trained CNN model for facial expression scanning
├── tokenizer.pkl              # Pickled NLP tokenizer
└── label_encoder.pkl          # Target encoder matrix matching models
```

---

## 🚀 Key Features

* **Sci-Fi Interactive Web HUD**: A high-fidelity, responsive browser control panel featuring glowing panels, audio waves, and dynamic sci-fi themes.
* **Hybrid Natural Language Processing (NLP)**:
  * **Edge AI Orchestration**: Leverages **OpenRouter** to query state-of-the-art models (Gemini, Claude, GPT) with automatic rotation/redundancy mapping.
  * **Local Neural Fallback**: Runs a local Keras neural network trained on `intents.json` to handle queries offline or if the edge API is unavailable.
* **Computer Vision Facial Scan**: Detects faces using **OpenCV Haar-Cascades** and processes expressions through a custom **Convolutional Neural Network (CNN)** (`emotion_model.h5`) via webcam.
* **Continuous Q&A Learning**: Automatically logs new questions/answers into `learned_intents.json` to adapt to user interaction dynamically.
* **OS-Level Automations**: Opens/closes desktop applications, manages system volume, and fetches CPU/RAM/Battery metrics.
* **Microphone-based Voice Recognition**: Direct browser-to-desktop speech recognition using Python's `speech_recognition` package (bypassing HTTPS restrictions for local file sites).

---

## 🛠️ Tech Stack

* **Frontend**: HTML5, Vanilla CSS3 (Glassmorphism, animations), Javascript (ES6)
* **Backend**: Python 3.9+, Flask, Flask-CORS
* **Machine Learning**: TensorFlow / Keras, OpenCV, NumPy, Scikit-learn
* **System Operations**: psutil, PyAutoGUI, pyttsx3, SpeechRecognition, requests

---

## ⚙️ Installation & Setup Guide

### 📋 Prerequisites
* **Python** (Version `3.9` to `3.11` recommended)
* A physical webcam and microphone connected to your machine

### 🔧 Installation

1. Clone or download this repository.
2. Open your terminal in the project directory:
   ```bash
   cd "Jarvis 2.0"
   ```
3. Install the required Python packages:
   ```bash
   pip install flask flask-cors numpy tensorflow opencv-python pillow psutil pyautogui speechrecognition pyttsx3 requests
   ```

### 🔑 Configuration

1. Locate the file [apikey.py.example](file:///d:/Jarvis%202.0/apikey.py.example) in the root directory.
2. Duplicate or rename it to `apikey.py`:
   ```bash
   copy apikey.py.example apikey.py
   ```
3. Open `apikey.py` and replace `"YOUR_OPENROUTER_API_KEY_HERE"` with your actual OpenRouter API key.

---

## 🎮 Running J.A.R.V.I.S.

1. Launch the co-processing Flask server:
   ```bash
   python server.py
   ```
2. The server will initialize, load the Keras classifiers (`chat_model.h5` and `emotion_model.h5`), and listen on:
   `http://127.0.0.1:5000`
3. Open the web HUD interface in your browser:
   * Double-click `index.html` to open it in your browser, or
   * Access it directly via the Flask server at `http://127.0.0.1:5000/index.html`.

---

## 🔌 API Endpoints Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/chat` | `POST` | Process text prompt through OpenRouter or local Keras fallback. |
| `/api/listen` | `POST`/`GET` | Record from desktop mic and perform Speech-to-Text. |
| `/api/speak` | `POST` | Speak the given text via Python Text-To-Speech. |
| `/api/emotion` | `POST`/`GET` | Boot webcam, capture image, and classify emotion. |
| `/api/condition` | `GET` | Get CPU, RAM, and Battery percentages. |
| `/api/action` | `POST` | Open or close a desktop application/website by name. |
| `/api/volume` | `POST` | Increase, decrease, mute, or set exact volume level. |
| `/api/learn` | `POST` | Teach J.A.R.V.I.S. a new custom Q&A pair. |
| `/api/news` | `POST` | Run live credibility check ("News Guard") on an article. |

---

*"Welcome back, Boss."* 🦾
