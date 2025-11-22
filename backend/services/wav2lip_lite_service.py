"""
Wav2Lip Lite Service - Lightweight real-time lip-sync using Web technologies
This is a simplified version that doesn't require ML models
"""

import os
import base64
import cv2
import numpy as np
from PIL import Image
import io
from typing import Dict, Optional

class Wav2LipLiteService:
    """
    Lightweight lip-sync service using simple avatar animation
    No ML models needed - uses sprite-based mouth animation
    """
    
    def __init__(self):
        self.enabled = os.getenv('ENABLE_LIPSYNC', 'false').lower() == 'true'
        self.initialized = False
        self.avatar_base = None
        
        if self.enabled:
            self._initialize()
    
    def is_initialized(self) -> bool:
        """Check if service is initialized"""
        return self.initialized
    
    def _initialize(self):
        """Initialize the service"""
        try:
            print('🎬 Initializing Lightweight Lip-Sync Service...')
            print('📦 Using sprite-based animation (no ML models needed)')
            
            # Create default avatar base
            self.avatar_base = self._create_default_avatar()
            
            self.initialized = True
            print('✅ Lip-sync service initialized!')
            
        except Exception as e:
            print(f'❌ Error initializing lip-sync: {e}')
            self.initialized = False
    
    def _create_default_avatar(self) -> np.ndarray:
        """Create a simple default avatar image"""
        # Create a 512x512 avatar placeholder
        img = np.ones((512, 512, 3), dtype=np.uint8) * 240  # Light gray background
        
        # Draw a simple face
        # Head circle
        cv2.circle(img, (256, 256), 180, (255, 220, 200), -1)
        
        # Eyes
        cv2.circle(img, (206, 220), 25, (50, 50, 50), -1)  # Left eye
        cv2.circle(img, (306, 220), 25, (50, 50, 50), -1)  # Right eye
        cv2.circle(img, (206, 220), 15, (255, 255, 255), -1)  # Left highlight
        cv2.circle(img, (306, 220), 15, (255, 255, 255), -1)  # Right highlight
        
        # Nose
        cv2.ellipse(img, (256, 270), (15, 25), 0, 0, 180, (200, 160, 140), -1)
        
        # Smile (will be animated)
        cv2.ellipse(img, (256, 310), (60, 40), 0, 0, 180, (200, 100, 100), 3) 
    
        return img
    
    def _create_talking_frame(self, base_img: np.ndarray, mouth_open_amount: float) -> np.ndarray:
        """
        Create a frame with mouth animation
        
        Args:
            base_img: Base avatar image
            mouth_open_amount: 0.0 to 1.0, how open the mouth should be
        """
        img = base_img.copy()
        
        # Animate mouth based on audio intensity
        mouth_height = int(40 * mouth_open_amount)
        
        if mouth_open_amount > 0.3:
            # Open mouth
            cv2.ellipse(img, (256, 320), (50, mouth_height), 0, 0, 360, (100, 50, 50), -1)
        else:
            # Closed/slight smile
            cv2.ellipse(img, (256, 310), (60, 40), 0, 0, 180, (200, 100, 100), 3)
        
        return img
    
    def generate_lipsync_video(self, session_id: str, text: str, audio_data: Dict) -> Optional[str]:
        """
        Generate animated avatar video synchronized with speech
        
        Returns:
            Base64 encoded video or None if disabled/error
        """
        if not self.initialized:
            return None
        
        try:
            print(f'🎬 Generating animated avatar for: "{text[:50]}..."')
            
            # Estimate speech duration from text length (rough approximation)
            # Average speaking rate: ~150 words per minute = 2.5 words per second
            words = len(text.split())
            duration_seconds = max(2.0, words / 2.5)  # Minimum 2 seconds
            
            fps = 15  # 15 fps for smooth animation, low bandwidth
            total_frames = int(duration_seconds * fps)
            
            # Generate frames with mouth animation
            frames = []
            for i in range(total_frames):
                # Create periodic mouth movement (sine wave)
                # This simulates speech rhythm
                time_ratio = i / fps
                mouth_open = abs(np.sin(time_ratio * 3)) * 0.7  # Oscillate 3 times per second
                
                # Add some randomness for natural look
                mouth_open += np.random.random() * 0.3
                mouth_open = min(1.0, mouth_open)
                
                frame = self._create_talking_frame(self.avatar_base, mouth_open)
                frames.append(frame)
            
            # Convert frames to video
            video_base64 = self._frames_to_video(frames, fps)
            
            print(f'✅ Generated {total_frames} frames @ {fps}fps ({duration_seconds:.1f}s)')
            return video_base64
            
        except Exception as e:
            print(f'Error generating lip-sync: {e}')
            return None
    
    def _frames_to_video(self, frames: list, fps: int) -> str:
        """
        Convert frames to base64 encoded video
        
        Args:
            frames: List of numpy arrays (BGR images)
            fps: Frames per second
            
        Returns:
            Base64 encoded MP4 video
        """
        import tempfile
        
        # Create temporary video file
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp_file:
            temp_path = tmp_file.name
        
        try:
            # Video writer with H.264 codec for browser compatibility
            height, width = frames[0].shape[:2]
            
            # Try different codecs in order of preference
            codecs_to_try = [
                ('avc1', 'H.264'),  # H.264 - best browser support
                ('H264', 'H.264 alt'),
                ('X264', 'X264'),
                ('mp4v', 'MPEG-4'),  # Fallback
            ]
            
            out = None
            for codec_str, codec_name in codecs_to_try:
                try:
                    fourcc = cv2.VideoWriter_fourcc(*codec_str)
                    test_out = cv2.VideoWriter(temp_path, fourcc, fps, (width, height))
                    if test_out.isOpened():
                        out = test_out
                        print(f'Using codec: {codec_name} ({codec_str})')
                        break
                    test_out.release()
                except:
                    continue
            
            if out is None:
                raise Exception("No compatible video codec found")
            
            for frame in frames:
                out.write(frame)
            
            out.release()
            
            # Read video and encode to base64
            with open(temp_path, 'rb') as f:
                video_bytes = f.read()
                video_base64 = base64.b64encode(video_bytes).decode('utf-8')
            
            return video_base64
            
        finally:
            # Clean up temp file
            if os.path.exists(temp_path):
                os.unlink(temp_path)
    
    def set_avatar_image(self, image_path: str) -> bool:
        """
        Set custom avatar image
        
        Args:
            image_path: Path to avatar image file
            
        Returns:
            Success status
        """
        try:
            img = cv2.imread(image_path)
            if img is None:
                return False
            
            # Resize to standard size
            self.avatar_base = cv2.resize(img, (512, 512))
            print(f'✅ Custom avatar loaded from: {image_path}')
            return True
            
        except Exception as e:
            print(f'Error loading avatar image: {e}')
            return False
