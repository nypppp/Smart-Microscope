import cv2
import numpy as np
import datetime
import time

class CameraHandler:
    def __init__(self, camera_index=0):
        self.camera_index = camera_index
        self.cap          = None
        self.history_fokus = [] 
        self.max_history  = 10 
        self.crop_factor  = 0.60
        self.background   = None
        self.filter_aktif = False

        
    def start(self):
        self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        return self.cap.isOpened()

    def _crop_frame(self, frame):
        """Helper: crop frame ke area tengah sesuai crop_factor."""
        h, w = frame.shape[:2]
        new_w    = int(w * self.crop_factor)
        new_h    = int(h * self.crop_factor)
        start_x  = (w - new_w) // 2
        start_y  = (h - new_h) // 2
        return frame[start_y:start_y+new_h, start_x:start_x+new_w]

    def calibrate_background(self, n_frames=15):
        """
        Ambil frame referensi background saat kondisi BLUR (Z jauh dari fokus).
        Dipanggil di awal Auto Fokus sebelum bed bergerak ke zona fokus.

        Cara kerja:
        - Rata-rata 15 frame digunakan sebagai referensi noise statis
        - Karena kondisi blur, detail preparat tidak masuk ke background
        - Hanya kotoran statis (bintik lensa) yang konsisten di semua frame
        """
        if not self.cap or not self.cap.isOpened():
            return

        frames = []
        for _ in range(n_frames):
            ret, frame = self.cap.read()
            if ret:
                cropped = self._crop_frame(frame)
                gray    = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
                frames.append(gray.astype(np.float32))
            time.sleep(0.05)

        if frames:
            self.background = np.mean(frames, axis=0).astype(np.float32)
            print(f"[CameraHandler] Background kalibrasi selesai ({len(frames)} frame)")

    def clear_background(self):
        """Reset background — matikan background subtraction."""
        self.background = None

    def get_frame_data(self):
        if not self.cap or not self.cap.isOpened():
            return False, None, 0.0

        ret, frame = self.cap.read()
        if not ret:
            return False, None, 0.0

        # --- 1. CROP ---
        frame_cropped = self._crop_frame(frame)

        # --- 2. GRAYSCALE ---
        img_gray = cv2.cvtColor(frame_cropped, cv2.COLOR_BGR2GRAY)

    
        # --- 4. GAUSSIAN BLUR (reduksi noise sebelum Sobel) ---
        img_blur = cv2.GaussianBlur(img_gray, (5, 5), 0)

        # --- 5. HITUNG SKOR FOKUS (Sobel gradient magnitude) ---
        gx        = cv2.Sobel(img_blur, cv2.CV_64F, 1, 0, ksize=3)
        gy        = cv2.Sobel(img_blur, cv2.CV_64F, 0, 1, ksize=3)
        magnitude = cv2.magnitude(gx, gy)
        skor_mentah = np.mean(magnitude ** 2)

        # --- 6. STABILISASI MOVING AVERAGE ---
        self.history_fokus.append(skor_mentah)
        if len(self.history_fokus) > self.max_history:
            self.history_fokus.pop(0)
        skor_fokus_stabil = sum(self.history_fokus) / len(self.history_fokus)

        # --- 7. TAMPILKAN TEKS SKOR & STATUS FILTER KE FRAME ---
       
        

        # --- 8. KONVERSI KE RGB (untuk Tkinter) ---
        frame_rgb = cv2.cvtColor(frame_cropped, cv2.COLOR_BGR2RGB)

        return True, frame_rgb, skor_fokus_stabil

    def take_snapshot(self):
        
        if not self.cap or not self.cap.isOpened():
            return None

        ret, frame = self.cap.read()
        if not ret:
            return None

        frame_cropped = self._crop_frame(frame)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename  = f"capture_{timestamp}.jpg"
        cv2.imwrite(filename, frame_cropped)
        return filename

    def release(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()