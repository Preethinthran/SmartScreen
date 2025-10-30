import cv2
import mediapipe as mp
import numpy as np

class EyeClosureDetector:
    def __init__(self, closed_eye_threshold=30):
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        self.closed_eye_frames = 0
        self.CLOSED_EYE_THRESHOLD = closed_eye_threshold
        
        # Add smoothing for better accuracy
        self.ear_history = []
        self.history_size = 5
        self.stable_frames_needed = 3

    def process_frame(self, frame):
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb_frame)
        eyes_open = True
        person_present = False

        if results.multi_face_landmarks:
            person_present = True
            for landmarks in results.multi_face_landmarks:
                current_ear = self._calculate_ear(landmarks)
                
                # Add to history for smoothing
                self.ear_history.append(current_ear)
                if len(self.ear_history) > self.history_size:
                    self.ear_history.pop(0)
                
                # Use smoothed EAR for more stable detection
                smoothed_ear = np.mean(self.ear_history)
                eyes_open = smoothed_ear > 0.25
                
                if not eyes_open:
                    self.closed_eye_frames += 1
                else:
                    self.closed_eye_frames = 0
        else:
            # No face detected → treat as closed eyes
            eyes_open = False
            self.closed_eye_frames += 1

        return eyes_open, self.closed_eye_frames > self.CLOSED_EYE_THRESHOLD, person_present

    def _calculate_ear(self, landmarks):
        # Indices for left and right eye landmarks
        LEFT = [33, 160, 158, 133, 153, 144]
        RIGHT = [362, 385, 387, 263, 373, 380]

        def get_landmark_coords(indices):
            coords = []
            for idx in indices:
                pt = landmarks.landmark[idx]
                coords.append(np.array([pt.x, pt.y]))
            return coords

        left = get_landmark_coords(LEFT)
        right = get_landmark_coords(RIGHT)

        def ear(eye):
            A = np.linalg.norm(eye[1] - eye[5])
            B = np.linalg.norm(eye[2] - eye[4])
            C = np.linalg.norm(eye[0] - eye[3])
            return (A + B) / (2.0 * C)

        left_ear = ear(left)
        right_ear = ear(right)
        avg_ear = (left_ear + right_ear) / 2.0

        return avg_ear
