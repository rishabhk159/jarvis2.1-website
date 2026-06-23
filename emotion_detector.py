import cv2
import numpy as np
from keras.models import load_model
from speaker import speak
 # Make sure your 'speak' function from main.py is working

# Load emotion detection model
model = load_model("emotion_model.h5", compile=False)
emotion_labels = ['Angry', 'Disgust', 'Fear', 'Happy', 'Sad', 'Surprise', 'Neutral']

# Load Haar Cascade face detector
face_classifier = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

def detect_emotion():
    print("[INFO] Starting emotion detection...")
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("[ERROR] Webcam could not be opened.")
        speak("Sorry Boss, I couldn't access the webcam.")
        return

    speak("Boss, I have opened the camera and will now scan your face to detect your emotion.")

    emotion_detected = False

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Failed to read frame.")
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_classifier.detectMultiScale(gray, scaleFactor=1.3, minNeighbors=5)

        print(f"[INFO] Number of faces detected: {len(faces)}")

        for (x, y, w, h) in faces:
            roi_gray = gray[y:y+h, x:x+w]
            roi_gray = cv2.resize(roi_gray, (64, 64))
            roi = roi_gray.astype("float32") / 255.0
            roi = np.expand_dims(roi, axis=0)
            roi = np.expand_dims(roi, axis=-1)

            prediction = model.predict(roi)[0]
            label = emotion_labels[np.argmax(prediction)]
            confidence = np.max(prediction)

            print(f"[RESULT] Emotion: {label} ({confidence * 100:.1f}%)")
            speak(f"Boss, you seem to be {label.lower()} with {confidence * 100:.1f} percent confidence.")

            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
            cv2.putText(frame, label, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)

            emotion_detected = True
            break  # Stop after detecting one face

        cv2.imshow("Emotion Detector - Press Q to quit", frame)

        if emotion_detected:
            print("[INFO] Emotion detected and spoken. Closing camera.")
            cv2.waitKey(3000)
            break

        if cv2.waitKey(1) & 0xFF == ord('q'):
            speak("Okay Boss, I am closing the camera now.")
            break

    cap.release()
    cv2.destroyAllWindows()

# Start detection
if __name__ == "__main__":
    detect_emotion()
    

