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
        self.scroll_sensitivity = 200
        self.is_swiping = False
        self.swipe_start_y = None

        # Cooldown for discrete media controls
        self.last_gesture_time = 0
        self.gesture_cooldown = 2 # 2 seconds

        # --- 1. INDIVIDUAL GESTURE FLAGS ---
        self.volume_control_enabled = True
        self.scroll_control_enabled = True
        self.media_control_enabled = True
        # Navigation removed

        # Some webcams feed mirrored images, causing MediaPipe handedness to be flipped.
        # Enable this to swap 'Left'/'Right' labels so left-hand-only gestures behave correctly.
        self.invert_handedness = True

        # (palm navigation removed)

        # Right-hand swipe-to-scroll state
        self.right_last_scroll_time = 0
        self.right_scroll_interval = 0.03  # seconds between scroll events while holding pose
        self.right_swipe_last_y = None
        self.right_swipe_threshold = 0.015

    def process_frame(self, frame):
        """Processes a single frame for hand gestures and returns the annotated frame."""
        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(img_rgb)

        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)
            
            num_hands = len(results.multi_hand_landmarks)
            current_time = time.time()
            in_cooldown = (current_time - self.last_gesture_time) <= self.gesture_cooldown

            if num_hands == 2:
                hand1 = results.multi_hand_landmarks[0]
                hand2 = results.multi_hand_landmarks[1]
                
                # Check for T-pose if media controls are on and not in cooldown
                timeout_handled = False
                if self.media_control_enabled and not in_cooldown:
                    timeout_handled = self._handle_timeout_gesture(hand1, hand2)
                
                # If not a T-pose, handle volume control if it's enabled
                if not timeout_handled and self.volume_control_enabled:
                    self._handle_volume_control(hand1, hand2, frame.shape)

            elif num_hands == 1:
                hand = results.multi_hand_landmarks[0]
                # Determine handedness for this detected hand using matching index
                handedness_label = None
                try:
                    raw_label = results.multi_handedness[0].classification[0].label  # 'Left' or 'Right'
                    if self.invert_handedness:
                        handed_label = 'Left' if raw_label == 'Right' else 'Right'
                    else:
                        handed_label = raw_label
                except Exception:
                    handed_label = None

                # Branch by hand: left-hand media vs right-hand scroll
                if handed_label == 'Left':
                    # Left hand: Media control only
                    media_handled = False
                    if self.media_control_enabled and not in_cooldown:
                        media_handled = self._handle_left_hand_media_control(hand, handed_label)
                    # Do not perform right-hand features on left hand
                    return frame

                if handed_label == 'Right':
                    # Right hand: swipe-based scroll
                    if self.scroll_control_enabled:
                        self._handle_right_hand_swipe_scroll(hand)
                    return frame

                # Unknown handedness: reset states
                self.right_swipe_last_y = None
                return frame

        else: # Reset swipe state if no hands are detected
            if self.is_swiping:
                print("[Gesture Debug] No hands detected. Exiting swipe mode.")
                self.is_swiping = False
                self.swipe_start_y = None

        return frame
    
    # --- (All gesture handling methods like _handle_volume_control, _handle_scrolling, etc., remain the same) ---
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
                print("[Gesture Debug] Scroll pose detected. Entering swipe mode.")
            else:
                delta_y = current_y - self.swipe_start_y
                if abs(delta_y) > 0.03:
                    pyautogui.scroll(-1 * self.scroll_sensitivity if delta_y > 0 else self.scroll_sensitivity)
                    print(f"[Gesture Action] Scrolling {'Down' if delta_y > 0 else 'Up'}")
                    self.swipe_start_y = current_y
        else:
            if self.is_swiping:
                print("[Gesture Debug] Scroll pose released. Exiting swipe mode.")
                self.is_swiping = False
                self.swipe_start_y = None

    # (palm navigation removed)

    def _handle_right_hand_swipe_scroll(self, hand_landmarks):
        lm = hand_landmarks.landmark
        # Require index+middle open, ring+pinky closed (no thumb requirement for swipe)
        index_open = lm[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y < lm[self.mp_hands.HandLandmark.INDEX_FINGER_PIP].y
        middle_open = lm[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y < lm[self.mp_hands.HandLandmark.MIDDLE_FINGER_PIP].y
        ring_closed = lm[self.mp_hands.HandLandmark.RING_FINGER_TIP].y > lm[self.mp_hands.HandLandmark.RING_FINGER_PIP].y
        pinky_closed = lm[self.mp_hands.HandLandmark.PINKY_TIP].y > lm[self.mp_hands.HandLandmark.PINKY_PIP].y
        
        if not (index_open and middle_open and ring_closed and pinky_closed):
            # Reset swipe tracking when pose not satisfied
            self.right_swipe_last_y = None
            return False

        # Average Y position of index and middle tips
        current_y = (lm[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y + lm[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y) / 2
        if self.right_swipe_last_y is None:
            self.right_swipe_last_y = current_y
            return False

        delta_y = current_y - self.right_swipe_last_y
        now = time.time()
        if delta_y <= -self.right_swipe_threshold:
            if now - self.right_last_scroll_time >= self.right_scroll_interval:
                pyautogui.scroll(self.scroll_sensitivity)
                print("[Gesture Action] Right-hand swipe: Scroll Up")
                self.right_last_scroll_time = now
            self.right_swipe_last_y = current_y
            return True
        elif delta_y >= self.right_swipe_threshold:
            if now - self.right_last_scroll_time >= self.right_scroll_interval:
                pyautogui.scroll(-self.scroll_sensitivity)
                print("[Gesture Action] Right-hand swipe: Scroll Down")
                self.right_last_scroll_time = now
            self.right_swipe_last_y = current_y
            return True

        # Small movement: keep last to smooth noise
        return False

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
                print("[Gesture Action] Play/Pause gesture detected.")
                pyautogui.press('playpause')
                self.last_gesture_time = time.time()
                return True
        return False

    def _handle_left_hand_media_control(self, hand_landmarks, handed_label=None):
        # Only work with left hand
        if handed_label is not None and handed_label != 'Left':
            return False
            
        landmarks = hand_landmarks.landmark
        
        # Check for pinky-open trigger (pinky open, others closed)
        index_closed = landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.INDEX_FINGER_PIP].y
        middle_closed = landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.MIDDLE_FINGER_PIP].y
        ring_closed = landmarks[self.mp_hands.HandLandmark.RING_FINGER_TIP].y > landmarks[self.mp_hands.HandLandmark.RING_FINGER_PIP].y
        pinky_open = landmarks[self.mp_hands.HandLandmark.PINKY_TIP].y < landmarks[self.mp_hands.HandLandmark.PINKY_PIP].y
        
        # Pinky-open trigger: all fingers closed except pinky
        if index_closed and middle_closed and ring_closed and pinky_open:
            # Check thumb direction for track control
            thumb_tip_x = landmarks[self.mp_hands.HandLandmark.THUMB_TIP].x
            thumb_ip_x = landmarks[self.mp_hands.HandLandmark.THUMB_IP].x
            
            # Thumb right (left in laptop view) = next track
            if thumb_tip_x > thumb_ip_x + 0.03:
                print("[Gesture Action] Left Hand - Pinky Open + Thumb Right → Next Track")
                pyautogui.press('nexttrack')
                self.last_gesture_time = time.time()
                return True
            # Thumb left (right in laptop view) = previous track  
            elif thumb_tip_x < thumb_ip_x - 0.03:
                print("[Gesture Action] Left Hand - Pinky Open + Thumb Left → Previous Track")
                pyautogui.press('prevtrack')
                self.last_gesture_time = time.time()
                return True
                
        return False

    def _handle_thumb_gestures(self, hand_landmarks, handedness_label=None):
        # This method is now deprecated - media control moved to _handle_left_hand_media_control
        return False

