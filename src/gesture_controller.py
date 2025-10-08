import cv2
import mediapipe as mp
import numpy as np
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
import pyautogui
import time

class GestureController:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(min_detection_confidence=0.7, min_tracking_confidence=0.7, max_num_hands=2)
        self.mp_draw = mp.solutions.drawing_utils
        
        # Volume Control Setup
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            self.volume = interface.QueryInterface(IAudioEndpointVolume)
            self.vol_range = self.volume.GetVolumeRange()
            self.min_vol, self.max_vol = self.vol_range[0], self.vol_range[1]
        except Exception as e:
            print(f"[GestureController] Could not initialize audio control: {e}")
            self.volume = None

        # Stateful tracking for swipe-to-scroll
        self.scroll_sensitivity = 100 # Increased sensitivity
        self.is_swiping = False
        self.swipe_start_y = None

        # Cooldown for discrete media controls
        self.last_gesture_time = 0
        self.gesture_cooldown = 2 # 2 seconds

    def process_frame(self, frame):
        """Processes a single frame for hand gestures and returns the annotated frame."""
        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(img_rgb)

        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)
            
            num_hands = len(results.multi_hand_landmarks)
            current_time = time.time()
            
            # --- Logic for discrete (single-action) gestures with cooldown ---
            if (current_time - self.last_gesture_time) > self.gesture_cooldown:
                if num_hands == 2:
                    hand1 = results.multi_hand_landmarks[0]
                    hand2 = results.multi_hand_landmarks[1]
                    # T-pose gesture has priority
                    self._handle_timeout_gesture(hand1, hand2)
                elif num_hands == 1:
                    hand = results.multi_hand_landmarks[0]
                    self._handle_thumb_gestures(hand)

            # --- Logic for continuous gestures (no cooldown) ---
            if num_hands == 2:
                 self._handle_volume_control(results.multi_hand_landmarks[0], results.multi_hand_landmarks[1], frame.shape)
            elif num_hands == 1:
                self._handle_scrolling(results.multi_hand_landmarks[0])

        else: # Reset swipe state if no hands are detected
            if self.is_swiping:
                print("[Gesture Debug] No hands detected. Exiting swipe mode.")
                self.is_swiping = False
                self.swipe_start_y = None

        return frame

    def _handle_volume_control(self, hand1, hand2, frame_shape):
        if not self.volume: return
        h, w, _ = frame_shape
        cx1, cy1 = int(hand1.landmark[0].x * w), int(hand1.landmark[0].y * h)
        cx2, cy2 = int(hand2.landmark[0].x * w), int(hand2.landmark[0].y * h)
        length = np.hypot(cx2 - cx1, cy2 - cy1)
        vol_level = np.interp(length, [50, 300], [self.min_vol, self.max_vol])
        self.volume.SetMasterVolumeLevel(vol_level, None)
        self.volume.SetMute(1 if length < 50 else 0, None)

    def _handle_scrolling(self, hand_landmarks):
        landmarks = hand_landmarks.landmark
        
        # --- 1. IMPROVED ACCURACY: Check state of all four fingers ---
        index_open = landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y < landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_PIP].y
        middle_open = landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y < landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_PIP].y
        ring_closed = landmarks[self.mp_hands.HandLandmark.RING_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.RING_FINGER_PIP].y
        pinky_closed = landmarks[self.mp_hands.HandLandmark.PINKY_TIP].y > landmarks[self.mp_hands.HandLandmark.PINKY_PIP].y

        is_scroll_pose = index_open and middle_open and ring_closed and pinky_closed

        if is_scroll_pose:
            current_y = (landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y + landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y) / 2
            
            if not self.is_swiping:
                self.is_swiping = True
                self.swipe_start_y = current_y
                # --- 2. ADDED LOGGING ---
                print("[Gesture Debug] Scroll pose detected. Entering swipe mode.")
            else:
                delta_y = current_y - self.swipe_start_y
                swipe_threshold = 0.03

                if delta_y > swipe_threshold:
                    pyautogui.scroll(-self.scroll_sensitivity)
                    print("[Gesture Action] Scrolling Down")
                    self.swipe_start_y = current_y
                elif delta_y < -swipe_threshold:
                    pyautogui.scroll(self.scroll_sensitivity)
                    print("[Gesture Action] Scrolling Up")
                    self.swipe_start_y = current_y
        else:
            if self.is_swiping:
                # --- 2. ADDED LOGGING ---
                print("[Gesture Debug] Scroll pose released. Exiting swipe mode.")
                self.is_swiping = False
                self.swipe_start_y = None

    def _is_hand_vertical(self, hand_landmarks):
        landmarks = hand_landmarks.landmark
        return abs(landmarks[self.mp_hands.HandLandmark.WRIST].y - landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_MCP].y) > 0.1

    def _is_hand_horizontal(self, hand_landmarks):
        landmarks = hand_landmarks.landmark
        return abs(landmarks[self.mp_hands.HandLandmark.WRIST].x - landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_MCP].x) > 0.1

    def _handle_timeout_gesture(self, hand1, hand2):
        vert_hand, horiz_hand = (None, None)
        if self._is_hand_vertical(hand1) and self._is_hand_horizontal(hand2): vert_hand, horiz_hand = hand1, hand2
        elif self._is_hand_vertical(hand2) and self._is_hand_horizontal(hand1): vert_hand, horiz_hand = hand2, hand1
        
        if vert_hand and horiz_hand:
            if horiz_hand.landmark[self.mp_hands.HandLandmark.WRIST].y < vert_hand.landmark[self.mp_hands.HandLandmark.MIDDLE_FINGER_MCP].y:
                # --- 2. ADDED LOGGING ---
                print("[Gesture Action] Play/Pause gesture detected.")
                pyautogui.press('playpause')
                self.last_gesture_time = time.time()
                return True
        return False

    def _handle_thumb_gestures(self, hand_landmarks):
        landmarks = hand_landmarks.landmark
        
        index_closed = landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_PIP].y
        middle_closed = landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_PIP].y
        ring_closed = landmarks[self.mp_hands.HandLandmark.RING_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.RING_FINGER_PIP].y
        pinky_closed = landmarks[self.mp_hands.HandLandmark.PINKY_TIP].y > landmarks[self.mp_hands.HandLandmark.PINKY_PIP].y
        
        if index_closed and middle_closed and ring_closed and pinky_closed:
            thumb_tip_x = landmarks[self.mp_hands.HandLandmark.THUMB_TIP].x
            thumb_ip_x = landmarks[self.mp_hands.HandLandmark.THUMB_IP].x
            
            if thumb_tip_x > thumb_ip_x + 0.03:
                # --- 2. ADDED LOGGING ---
                print("[Gesture Action] Next Track gesture detected.")
                pyautogui.press('nexttrack')
                self.last_gesture_time = time.time()
                return True
            elif thumb_tip_x < thumb_ip_x - 0.03:
                # --- 2. ADDED LOGGING ---
                print("[Gesture Action] Previous Track gesture detected.")
                pyautogui.press('prevtrack')
                self.last_gesture_time = time.time()
                return True
        return False

