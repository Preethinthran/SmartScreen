import cv2
import numpy as np
import time
import platform
from screen_brightness_control import set_brightness, get_brightness
from PyQt5.QtCore import QTimer, QObject, pyqtSignal


class AutoBrightnessController(QObject):
    """
    Auto-brightness controller that adjusts screen brightness based on ambient light detection.
    """
    
    brightness_adjusted = pyqtSignal(int)
    
    # --- FIX: Removed camera_capture from init ---
    def __init__(self, enabled=True):
        super().__init__()
        self.enabled = enabled
        self.is_adjusting = False
        
        # Brightness adjustment parameters
        self.min_brightness = 10
        self.max_brightness = 100
        self.adjustment_sensitivity = 0.3
        
        # Smoothing parameters
        self.light_history = []
        self.history_size = 5
        self.current_brightness = self._get_current_brightness()
        
        if self.enabled:
            self.start_auto_brightness()
    
    def _get_current_brightness(self):
        """Get current screen brightness level."""
        try:
            brightness = get_brightness()
            if isinstance(brightness, list):
                brightness = brightness[0]
            return max(0, min(100, brightness))
        except Exception as e:
            print(f"Error getting brightness: {e}")
            return 50
    
    def _detect_ambient_light(self, frame):
        """Detect ambient light level from camera frame."""
        if frame is None:
            return 128
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        avg_brightness = np.mean(gray)
        
        self.light_history.append(avg_brightness)
        if len(self.light_history) > self.history_size:
            self.light_history.pop(0)
        
        return np.mean(self.light_history)
    
    def _calculate_target_brightness(self, ambient_light):
        """Calculate target brightness using a gamma curve."""
        gamma = 0.5
        normalized_light = ambient_light / 255.0
        curved_light = normalized_light ** gamma
        target = self.min_brightness + (curved_light * (self.max_brightness - self.min_brightness))
        
        current = self.current_brightness
        diff = target - current
        adjusted_diff = diff * self.adjustment_sensitivity
        new_brightness = current + adjusted_diff
        
        return max(self.min_brightness, min(self.max_brightness, new_brightness))
    
    # --- FIX: New public method that accepts a frame from the main loop ---
    def adjust_brightness_from_frame(self, frame):
        """Public method to trigger brightness adjustment from a provided frame."""
        if not self.enabled or self.is_adjusting or frame is None:
            return
        
        try:
            self.is_adjusting = True
            ambient_light = self._detect_ambient_light(frame)
            target_brightness = self._calculate_target_brightness(ambient_light)
            
            if abs(target_brightness - self.current_brightness) > 2:
                self._set_brightness(int(target_brightness))
                
        except Exception as e:
            print(f"Error in brightness adjustment: {e}")
        finally:
            self.is_adjusting = False
    
    def _set_brightness(self, brightness_level):
        """Set screen brightness level."""
        try:
            set_brightness(brightness_level)
            self.current_brightness = brightness_level
            self.brightness_adjusted.emit(brightness_level)
            print(f"Brightness adjusted to: {brightness_level}%")
        except Exception as e:
            print(f"Error setting brightness: {e}")
    
    def start_auto_brightness(self):
        self.enabled = True
        print("Auto-brightness started")
    
    def stop_auto_brightness(self):
        self.enabled = False
        print("Auto-brightness stopped")

    def toggle_auto_brightness(self):
        self.enabled = not self.enabled
        print(f"Auto-brightness toggled: {'ON' if self.enabled else 'OFF'}")
        return self.enabled

