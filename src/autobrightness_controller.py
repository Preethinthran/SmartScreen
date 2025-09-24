import cv2
import numpy as np
import time
import platform
from screen_brightness_control import set_brightness, get_brightness
from PyQt5.QtCore import QTimer, QObject, pyqtSignal


class AutoBrightnessController(QObject):
    """
    Auto-brightness controller that adjusts screen brightness based on ambient light detection.
    Uses camera to detect ambient light levels and automatically adjusts screen brightness.
    """
    
    # Signal emitted when brightness is adjusted
    brightness_adjusted = pyqtSignal(int)
    
    def __init__(self, camera_capture=None, enabled=True):
        super().__init__()
        self.camera_capture = camera_capture
        self.enabled = enabled
        self.is_adjusting = False
        
        # Brightness adjustment parameters
        self.min_brightness = 10  # Minimum brightness level (0-100)
        self.max_brightness = 100  # Maximum brightness level (0-100)
        self.adjustment_sensitivity = 0.3  # How sensitive the adjustment is (0.1-1.0)
        self.adjustment_interval = 2000  # Time between adjustments in milliseconds
        
        # Light level thresholds
        self.dark_threshold = 50    # Below this is considered dark
        self.bright_threshold = 150 # Above this is considered bright
        
        # Smoothing parameters
        self.light_history = []
        self.history_size = 5
        self.current_brightness = self._get_current_brightness()
        
        # Timer for periodic adjustments
        self.adjustment_timer = QTimer()
        self.adjustment_timer.timeout.connect(self._adjust_brightness)
        
        if self.enabled:
            self.start_auto_brightness()
    
    def _get_current_brightness(self):
        """Get current screen brightness level."""
        try:
            brightness = get_brightness()
            if isinstance(brightness, list):
                brightness = brightness[0]  # Take first monitor if multiple
            return max(0, min(100, brightness))
        except Exception as e:
            print(f"Error getting brightness: {e}")
            return 50  # Default brightness
    
    def _detect_ambient_light(self, frame):
        """
        Detect ambient light level from camera frame.
        Returns average brightness value (0-255).
        """
        if frame is None:
            return 128  # Default medium brightness
        
        # Convert to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Calculate average brightness
        avg_brightness = np.mean(gray)
        
        # Add to history for smoothing
        self.light_history.append(avg_brightness)
        if len(self.light_history) > self.history_size:
            self.light_history.pop(0)
        
        # Return smoothed average
        return np.mean(self.light_history)
    
    def _calculate_target_brightness(self, ambient_light):
        """
        Calculate target brightness based on ambient light level.
        Uses a logarithmic curve for natural brightness adjustment.
        """
        # Normalize ambient light to 0-1 range
        normalized_light = ambient_light / 255.0
        
        # Apply logarithmic curve for more natural adjustment
        # This creates a curve where:
        # - Very dark environments (0-0.2) -> low brightness (10-30%)
        # - Medium environments (0.2-0.7) -> medium brightness (30-70%)
        # - Bright environments (0.7-1.0) -> high brightness (70-100%)
        
        if normalized_light < 0.2:
            # Dark environment
            target = self.min_brightness + (normalized_light / 0.2) * 20
        elif normalized_light < 0.7:
            # Medium environment
            target = 30 + ((normalized_light - 0.2) / 0.5) * 40
        else:
            # Bright environment
            target = 70 + ((normalized_light - 0.7) / 0.3) * 30
        
        # Apply sensitivity adjustment
        current = self.current_brightness
        diff = target - current
        adjusted_diff = diff * self.adjustment_sensitivity
        new_brightness = current + adjusted_diff
        
        # Clamp to valid range
        return max(self.min_brightness, min(self.max_brightness, new_brightness))
    
    def _adjust_brightness(self):
        """Main brightness adjustment function."""
        if not self.enabled or self.is_adjusting or not self.camera_capture:
            return
        
        try:
            self.is_adjusting = True
            
            # Get current frame from camera
            ret, frame = self.camera_capture.read()
            if not ret:
                return
            
            # Detect ambient light
            ambient_light = self._detect_ambient_light(frame)
            
            # Calculate target brightness
            target_brightness = self._calculate_target_brightness(ambient_light)
            
            # Only adjust if there's a significant difference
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
        """Start automatic brightness adjustment."""
        if not self.enabled:
            return
        
        self.enabled = True
        self.adjustment_timer.start(self.adjustment_interval)
        print("Auto-brightness started")
    
    def stop_auto_brightness(self):
        """Stop automatic brightness adjustment."""
        self.enabled = False
        self.adjustment_timer.stop()
        print("Auto-brightness stopped")
    
    def toggle_auto_brightness(self):
        """Toggle auto-brightness on/off."""
        if self.enabled:
            self.stop_auto_brightness()
        else:
            self.start_auto_brightness()
        return self.enabled
    
    def set_sensitivity(self, sensitivity):
        """Set adjustment sensitivity (0.1-1.0)."""
        self.adjustment_sensitivity = max(0.1, min(1.0, sensitivity))
        print(f"Auto-brightness sensitivity set to: {self.adjustment_sensitivity}")
    
    def set_brightness_range(self, min_brightness, max_brightness):
        """Set minimum and maximum brightness levels."""
        self.min_brightness = max(0, min(100, min_brightness))
        self.max_brightness = max(0, min(100, max_brightness))
        
        # Ensure min <= max
        if self.min_brightness > self.max_brightness:
            self.min_brightness, self.max_brightness = self.max_brightness, self.min_brightness
        
        print(f"Brightness range set to: {self.min_brightness}%-{self.max_brightness}%")
    
    def set_adjustment_interval(self, interval_ms):
        """Set time interval between brightness adjustments in milliseconds."""
        self.adjustment_interval = max(1000, interval_ms)  # Minimum 1 second
        if self.adjustment_timer.isActive():
            self.adjustment_timer.setInterval(self.adjustment_interval)
        print(f"Adjustment interval set to: {self.adjustment_interval}ms")
    
    def get_status(self):
        """Get current auto-brightness status."""
        return {
            'enabled': self.enabled,
            'current_brightness': self.current_brightness,
            'sensitivity': self.adjustment_sensitivity,
            'brightness_range': (self.min_brightness, self.max_brightness),
            'adjustment_interval': self.adjustment_interval,
            'is_adjusting': self.is_adjusting
        }
    
    def manual_brightness_override(self, brightness_level):
        """Manually set brightness and temporarily disable auto-brightness."""
        self._set_brightness(brightness_level)
        # Auto-brightness will resume on next adjustment cycle
        print(f"Manual brightness override: {brightness_level}%")
