import cv2
import mediapipe as mp
import numpy as np
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

class GestureController:
    """
    A controller to handle hand gesture recognition for system volume control.
    """
    def __init__(self, smoothing_factor=0.3):
        # --- MediaPipe Hands Initialization ---
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.7)
        self.mp_draw = mp.solutions.drawing_utils

        # --- System Volume Control Initialization (pycaw) ---
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        self.volume = cast(interface, POINTER(IAudioEndpointVolume))
        
        # Get valid volume range from the system
        self.vol_range = self.volume.GetVolumeRange()
        self.min_vol = self.vol_range[0]
        self.max_vol = self.vol_range[1]

        # --- Gesture Control Parameters ---
        self.min_hand_dist = 30   # Min distance between hands (pixels) for volume control
        self.max_hand_dist = 250  # Max distance
        self.mute_dist = 25       # Distance below which to mute

        # --- Smoothing Parameters for Jitter Reduction ---
        self.smoothing_factor = smoothing_factor
        self.smoothed_vol = 0
        self.last_vol = 0

    def process_frame(self, frame):
        """
        Processes a single camera frame to detect gestures and control volume.
        Returns the processed frame with landmarks drawn on it.
        """
        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(img_rgb)

        if results.multi_hand_landmarks and len(results.multi_hand_landmarks) == 2:
            # --- Two Hands Detected: Proceed with Volume Control ---
            hand1_landmarks = results.multi_hand_landmarks[0]
            hand2_landmarks = results.multi_hand_landmarks[1]

            # Draw landmarks on the frame for visualization
            self.mp_draw.draw_landmarks(frame, hand1_landmarks, self.mp_hands.HAND_CONNECTIONS)
            self.mp_draw.draw_landmarks(frame, hand2_landmarks, self.mp_hands.HAND_CONNECTIONS)

            # --- Calculate Distance Between Hands ---
            # Using the center of the palm (landmark #9) for stable distance calculation
            h1_x, h1_y = hand1_landmarks.landmark[9].x, hand1_landmarks.landmark[9].y
            h2_x, h2_y = hand2_landmarks.landmark[9].x, hand2_landmarks.landmark[9].y
            
            # Convert normalized coordinates to pixel coordinates
            img_h, img_w, _ = frame.shape
            h1_px, h1_py = int(h1_x * img_w), int(h1_y * img_h)
            h2_px, h2_py = int(h2_x * img_w), int(h2_y * img_h)

            distance = np.hypot(h2_px - h1_px, h2_py - h1_py)

            # --- Map Distance to Volume Level ---
            if distance < self.mute_dist:
                # Mute gesture: Hands are very close or touching
                self.volume.SetMute(1, None)
            else:
                # Unmute and set volume
                self.volume.SetMute(0, None)
                
                # Interpolate volume based on hand distance
                vol_level = np.interp(distance, [self.min_hand_dist, self.max_hand_dist], [self.min_vol, self.max_vol])
                
                # --- Apply Smoothing to Prevent Jitter ---
                # This makes the volume change feel gradual and intentional
                self.smoothed_vol = self.last_vol * (1 - self.smoothing_factor) + vol_level * self.smoothing_factor
                
                try:
                    self.volume.SetMasterVolumeLevel(self.smoothed_vol, None)
                except Exception as e:
                    # Catch potential errors if volume change is too rapid
                    pass
                
                self.last_vol = self.smoothed_vol
        
        return frame
