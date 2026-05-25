import threading
import os
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image
import time
import requests

from printer_api import PrinterAPI
from camera_handler import CameraHandler

class MicroscopeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Smart Microscope V2")
        self.root.geometry("1280x720")
        self.root.minsize(1100, 650)

        # Inisialisasi Modul
        self.printer = PrinterAPI()
        self.camera  = CameraHandler()

        # Variabel Tkinter
        self.step_size  = tk.DoubleVar(value=10.0)
        self.status_var = tk.StringVar(value="Status: Belum Terhubung 🔴")

        # Variabel posisi koordinat
        self.pos_x = tk.StringVar(value="--")
        self.pos_y = tk.StringVar(value="--")
        self.pos_z = tk.StringVar(value="--")
        self._pos_editing = {"X": False, "Y": False, "Z": False}
        self._pos_labels  = {}   # axis -> CTkLabel
        self._pos_entries = {}   # axis -> CTkEntry
        self._pos_frames  = {}   # axis -> CTkFrame (container)

        # Layout — kolom 0 (video) elastic, kolom 1 (sidebar) fixed
        self.root.grid_columnconfigure(0, weight=1, minsize=700)
        self.root.grid_columnconfigure(1, weight=0, minsize=320)
        self.root.grid_rowconfigure(0, weight=1)

        self.create_video_panel()
        self.create_control_panel()

        # Mulai Kamera & Cek Koneksi
        self.start_camera_feed()
        self.verify_connection()

        # Mulai polling posisi koordinat
        self._start_position_polling()

    # ------------------------------------------------------------------ #
    #  PANEL VIDEO                                                         #
    # ------------------------------------------------------------------ #

    def create_video_panel(self):
        self.video_container = ctk.CTkFrame(self.root, fg_color="#011F2F")
        self.video_container.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        self.video_container.grid_rowconfigure(1, weight=1)
        self.video_container.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.video_container, text="LIVE CAMERA VIEW",
                 font=("Montserrat", 16, "bold")).grid(row=0, column=0, pady=5)

    # Frame khusus video — overlay diletakkan di sini
        self.video_frame = ctk.CTkFrame(self.video_container, fg_color="black")
        self.video_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        self.video_label = ctk.CTkLabel(self.video_frame, text="Mencari Kamera...",
                                    width=0, height=0)
        self.video_label.place(relx=0, rely=0, relwidth=1, relheight=1)

    # Label skor mengambang di pojok kiri atas video_frame
        self.lbl_skor = ctk.CTkLabel(self.video_frame, text="Fokus: --",
                                  font=("Courier", 14, "bold"),
                                  text_color="#00FF00", fg_color="#011F2F",
                                  corner_radius=4)
        self.lbl_skor.place(x=10, y=10)

        self.btn_foto = ctk.CTkButton(self.video_container, text="📸 AMBIL FOTO",
                                  command=self.handle_snapshot,
                                  fg_color="#27AE60", hover_color="#1E8449",
                                  height=40)
        self.btn_foto.grid(row=2, column=0, pady=10)
    # ------------------------------------------------------------------ #
    #  PANEL KONTROL (SIDEBAR)                                             #
    # ------------------------------------------------------------------ #

    def create_control_panel(self):
        self.sidebar = ctk.CTkFrame(self.root, width=320, corner_radius=0, fg_color="#011F2F")
        self.sidebar.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
        self.sidebar.grid_propagate(False)   # sidebar tidak ikut konten

        self.add_supergraphic(target_frame=self.sidebar)

        ctk.CTkLabel(self.sidebar, text="Kontrol", font=("Montserrat", 18, "bold")).pack(pady=(20, 10))

        # --- IP & Connect ---
        frame_ip = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        frame_ip.pack(pady=5, padx=15, fill="x")
        ctk.CTkLabel(frame_ip, text="IP Address Printer:").pack(anchor="w", padx=5)

        ip_container = ctk.CTkFrame(frame_ip, fg_color="transparent")
        ip_container.pack(fill="x", pady=5)

        self.entry_ip = ctk.CTkEntry(ip_container)
        self.entry_ip.insert(0, "192.168.99.1")
        self.entry_ip.pack(side="left", fill="x", expand=True, padx=(5, 5))

        self.btn_connect = ctk.CTkButton(ip_container, text="Hubungkan", width=80,
                                         fg_color="#27AE60", hover_color="#1E8449",
                                         command=self.verify_connection)
        self.btn_connect.pack(side="right", padx=(0, 5))

        # --- Home All ---
        ctk.CTkButton(self.sidebar, text="Home All (Wajib)",
                      fg_color="#FDD300", hover_color="#AA8E04", text_color="#000000",
                      height=35,
                      command=self.handle_home).pack(pady=10, fill="x", padx=20)

        # --- TOMBOL AUTO FOKUS ---
        self.btn_af = ctk.CTkButton(self.sidebar, text="🎯 AUTO FOKUS",
                                    fg_color="#FDD300", hover_color="#AA8E04",
                                    text_color="#000000", font=("Montserrat", 12, "bold"),
                                    height=40,
                                    command=self.start_autofocus)
        self.btn_af.pack(pady=(10, 2), fill="x", padx=20)

    

        # --- KONTROL LAMPU LED ---
        frame_led = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        frame_led.pack(pady=10, padx=15, fill="x")

        self.lbl_led = ctk.CTkLabel(frame_led, text="Kecerahan Lampu: 0%",
                                    font=("Montserrat", 12, "bold"))
        self.lbl_led.pack(pady=(0, 5))

        self.slider_led = ctk.CTkSlider(frame_led, from_=0, to=100,
                                        command=self.handle_led_change,
                                        button_color="#27AE60",
                                        button_hover_color="#1E8449")
        self.slider_led.set(0)
        self.slider_led.pack(fill="x")

        # --- Koordinat Posisi (Inline Edit) ---
        frame_coords = ctk.CTkFrame(self.sidebar, fg_color="#012030", corner_radius=8)
        frame_coords.pack(pady=(10, 5), padx=15, fill="x")

        ctk.CTkLabel(frame_coords, text="POSISI SAAT INI",
                     font=("Montserrat", 10, "bold"), text_color="#7FB3CC").pack(pady=(8, 4))

        frame_coords_inner = ctk.CTkFrame(frame_coords, fg_color="transparent")
        frame_coords_inner.pack(fill="x", padx=10, pady=(0, 8))

        for col, (axis, color, var) in enumerate([
            ("X", "#FDD300", self.pos_x),
            ("Y", "#FDD300", self.pos_y),
            ("Z", "#FDD300", self.pos_z),
        ]):
            frame_coords_inner.columnconfigure(col, weight=1, uniform="coord_col")
            cell = ctk.CTkFrame(frame_coords_inner, fg_color="#011525", corner_radius=6,
                                width=82)
            cell.grid(row=0, column=col, padx=3, sticky="ew")
            cell.grid_propagate(False)
            self._pos_frames[axis] = cell

            ctk.CTkLabel(cell, text=axis, font=("Montserrat", 11, "bold"),
                         text_color=color).pack(pady=(5, 0))

            # Label koordinat (mode display)
            lbl = ctk.CTkLabel(cell, textvariable=var,
                               font=("Courier", 12, "bold"), text_color="white",
                               cursor="hand2", width=74)
            lbl.pack(pady=(0, 5), padx=4)
            lbl.bind("<Button-1>", lambda e, ax=axis: self._start_inline_edit(ax))
            self._pos_labels[axis] = lbl

            # Entry koordinat (mode edit, tersembunyi)
            ent = ctk.CTkEntry(cell, width=74, justify="center",
                               font=("Courier", 11, "bold"),
                               border_color=color, border_width=2)
            self._pos_entries[axis] = ent
            ent.bind("<Return>",   lambda e, ax=axis: self._commit_inline_edit(ax))
            ent.bind("<Escape>",   lambda e, ax=axis: self._cancel_inline_edit(ax))
            ent.bind("<FocusOut>", lambda e, ax=axis: self._cancel_inline_edit(ax))

        ctk.CTkLabel(frame_coords, text="💡 Klik nilai untuk pindah ke koordinat",
                     font=("Montserrat", 8), text_color="#4A7A8A").pack(pady=(0, 6))

        # --- Step Size ---
        frame_step = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        frame_step.pack(pady=5, padx=15, fill="x")
        ctk.CTkLabel(frame_step, text="Jarak Gerak (mm):").pack(pady=(5, 0))

        self.step_segmented = ctk.CTkSegmentedButton(
            frame_step, values=["0.1", "1.0", "10.0", "50.0"],
            command=lambda v: self.step_size.set(float(v))
        )
        self.step_segmented.pack(pady=5)
        self.step_segmented.set("10.0")

        # --- Navigasi Joypad ---
        frame_nav = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        frame_nav.pack(pady=15, padx=5)

        ctk.CTkLabel(frame_nav, text="XY Axis", font=("Montserrat", 11, "bold")).grid(row=0, column=1, pady=(0, 5))
        ctk.CTkLabel(frame_nav, text="Z Axis",  font=("Montserrat", 11, "bold")).grid(row=0, column=4, pady=(0, 5))

        ctk.CTkButton(frame_nav, text="▲", width=30, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("Y",  1)).grid(row=1, column=1, pady=3)
        ctk.CTkButton(frame_nav, text="◀", width=30, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("X",  1)).grid(row=2, column=0, padx=3)
        ctk.CTkButton(frame_nav, text="▶", width=30, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("X", -1)).grid(row=2, column=2, padx=3)
        ctk.CTkButton(frame_nav, text="▼", width=30, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("Y", -1)).grid(row=3, column=1, pady=3)

        ctk.CTkLabel(frame_nav, text="   ").grid(row=2, column=3)

        ctk.CTkButton(frame_nav, text="Naik ▲",  width=70, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("Z", -1)).grid(row=1, column=4, pady=3)
        ctk.CTkButton(frame_nav, text="Turun ▼", width=70, height=30, fg_color="#004A72",
                      command=lambda: self.handle_move("Z",  1)).grid(row=3, column=4, pady=3)

        # --- Status Bar ---
        self.lbl_status = ctk.CTkLabel(self.sidebar, textvariable=self.status_var,
                                       wraplength=280, font=("Montserrat", 12))
        self.lbl_status.pack(side="bottom", pady=20)

        # --- TOMBOL FIRMWARE RESTART ---
        self.btn_restart = ctk.CTkButton(self.sidebar, text="🔄 FIRMWARE RESTART",
                                         fg_color="#FDD300", hover_color="#AA8E04", text_color="#000000",
                                         font=("Montserrat", 11),
                                         height=35,
                                         command=self.handle_firmware_restart)
        self.btn_restart.pack(side="bottom", pady=(5, 10), fill="x", padx=20)

        # --- TOMBOL EMERGENCY STOP ---
        self.btn_estop = ctk.CTkButton(self.sidebar, text="🚨 EMERGENCY STOP 🚨",
                                       fg_color="#C0392B", hover_color="#922B21",
                                       text_color="white", font=("Montserrat", 14, "bold"),
                                       height=45,
                                       command=self.handle_estop)
        self.btn_estop.pack(side="bottom", pady=(10, 20), fill="x", padx=20)

    def add_supergraphic(self, target_frame):
        try:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            image_path = os.path.join(script_dir, "LogoUGM.png")

            if os.path.exists(image_path):
                pil_img = Image.open(image_path).convert("RGBA")
                alpha   = pil_img.split()[3]
                alpha   = alpha.point(lambda p: int(p * 0.18))
                pil_img.putalpha(alpha)

                self.super_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(300, 300))
                self.lbl_super = ctk.CTkLabel(target_frame, text="", image=self.super_img, fg_color="transparent")
                self.lbl_super.place(relx=1.0, rely=1.0, anchor="se", x=100, y=100)
        except Exception as e:
            print(f"[ERROR] Gagal load supergraphic: {e}")

    # ------------------------------------------------------------------ #
    #  KAMERA                                                              #
    # ------------------------------------------------------------------ #

    def start_camera_feed(self):
        if not self.camera.start():
            self.status_var.set("Error: Kamera tidak ditemukan!")
            return
        self.update_video_loop()

    def update_video_loop(self):
        success, frame_rgb, skor = self.camera.get_frame_data()

        if success:
          w = self.video_frame.winfo_width()   # ← ganti dari video_label
          h = self.video_frame.winfo_height()  # ← ganti dari video_label
          self.lbl_skor.configure(text=f"Fokus: {skor:.2f}")

        if w > 1 and h > 1:
            img = Image.fromarray(frame_rgb)
            img_ratio   = img.width / img.height
            label_ratio = w / h
            if img_ratio > label_ratio:
                new_w = w
                new_h = int(w / img_ratio)
            else:
                new_h = h
                new_w = int(h * img_ratio)
            img   = img.resize((new_w, new_h), Image.LANCZOS)
            imgtk = ctk.CTkImage(light_image=img, dark_image=img, size=(new_w, new_h))
            self.video_label.configure(image=imgtk, text="")
            self.video_label.image = imgtk

        self.root.after(10, self.update_video_loop)
        
    def handle_snapshot(self):
        filename = self.camera.take_snapshot()
        if filename:
            messagebox.showinfo("Snapshot", f"Foto berhasil disimpan:\n{filename}")

    
    # ------------------------------------------------------------------ #
    #  KONEKSI & GCODE                                                     #
    # ------------------------------------------------------------------ #

    def verify_connection(self):
        ip = self.entry_ip.get().strip()
        self.status_var.set("Mencoba menghubungkan... 🟡")
        self.lbl_status.configure(text_color="yellow")
        self.root.update_idletasks()

        def update_ui(success, msg, code, ip_addr):
            if success:
                self.status_var.set(f"Status: Siap ({ip_addr}) 🟢")
                self.lbl_status.configure(text_color="#2ECC71")
            else:
                self.status_var.set(f"Status: {msg} {'('+str(code)+')' if code else ''} 🔴")
                self.lbl_status.configure(text_color="#E74C3C")

        def check_thread():
            success, msg, code = self.printer.check_connection(ip)
            self.root.after(0, update_ui, success, msg, code, ip)

        threading.Thread(target=check_thread).start()

    def _execute_gcode_thread(self, gcode):
        def set_status(teks):
            self.status_var.set(teks)

        def show_warning(judul, pesan):
            messagebox.showwarning(judul, pesan)

        def set_disconnected():
            self.status_var.set("Gagal mengirim perintah!")
            self.printer.is_connected = False

        def gcode_thread_worker():
            try:
                self.printer.send_gcode(gcode)
                pesan_sukses = f"Dikirim: {gcode.replace(chr(10), ' ')}"
                self.root.after(0, set_status, pesan_sukses)
            except ConnectionError as e:
                self.root.after(0, show_warning, "Koneksi", str(e))
            except Exception:
                self.root.after(0, set_disconnected)

        threading.Thread(target=gcode_thread_worker).start()

    def handle_home(self):
        self._execute_gcode_thread("G28")

    def handle_move(self, axis, direction):
        step  = self.step_size.get()
        gcode = self.printer.get_move_gcode(axis, direction, step)
        self._execute_gcode_thread(gcode)

    def handle_estop(self):
        self.status_var.set("🚨 MENGHENTIKAN MESIN... 🚨")
        self.lbl_status.configure(text_color="#C0392B")
        self.root.update_idletasks()

        def show_estop_warning():
            messagebox.showwarning(
                "Emergency Stop Ditekan!",
                "Restart firmware (FIRMWARE_RESTART) sebelum mesin bisa digerakkan kembali."
            )
            self.status_var.set("Status: Mesin Shutdown 🔴")

        def estop_thread():
            try:
                self.printer.emergency_stop()
                self.printer.is_connected = False
                self.root.after(0, show_estop_warning)
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda err=error_msg:
                    messagebox.showerror("Error", f"Gagal mengirim E-Stop!\n{err}"))

        threading.Thread(target=estop_thread).start()

    def handle_firmware_restart(self):
        confirm = messagebox.askyesno(
            "Konfirmasi Restart",
            "Koneksi akan terputus dan mesin butuh beberapa detik untuk menyala kembali."
        )
        if not confirm:
            return

        self.status_var.set("🔄 Me-restart Firmware... 🟡")
        self.lbl_status.configure(text_color="yellow")
        self.root.update_idletasks()

        def show_restart_info():
            self.status_var.set("Status: Terputus (Restarting) 🔴")
            self.lbl_status.configure(text_color="#E74C3C")
            messagebox.showinfo(
                "Firmware Restart",
                "Perintah restart telah dikirim.\n\nTunggu sekitar 5-10 detik sampai Klipper menyala penuh, lalu klik tombol 'Hubungkan' kembali."
            )

        def restart_thread():
            try:
                self.printer.firmware_restart()
                self.root.after(0, show_restart_info)
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda err=error_msg:
                    messagebox.showerror("Error", f"Gagal merestart firmware!\n{err}"))

        threading.Thread(target=restart_thread).start()

    def handle_led_change(self, value):
        percent     = int(value)
        self.lbl_led.configure(text=f"Kecerahan Lampu: {percent}%")
        klipper_val = percent / 100.0

        def update_led_thread():
            try:
                self.printer.set_led_brightness(klipper_val)
            except Exception as e:
                print(f"[Error] Gagal mengatur lampu: {e}")

        threading.Thread(target=update_led_thread).start()

    # ------------------------------------------------------------------ #
    #  POSISI KOORDINAT — POLLING & INLINE EDIT                           #
    # ------------------------------------------------------------------ #

    def _fetch_position(self):
        """Ambil posisi XYZ dari Moonraker. Return (x, y, z) float atau None."""
        try:
            url = f"http://{self.printer.ip}/printer/objects/query?toolhead"
            r   = requests.get(url, timeout=2)
            pos = r.json()["result"]["status"]["toolhead"]["position"]
            return float(pos[0]), float(pos[1]), float(pos[2])
        except Exception:
            return None

    def _start_position_polling(self):
        """Poll posisi setiap 500ms, update label jika tidak sedang diedit."""
        def poll():
            if self.printer.is_connected:
                result = self._fetch_position()
                if result:
                    x, y, z = result
                    if not self._pos_editing["X"]: self.pos_x.set(f"{x:.2f}")
                    if not self._pos_editing["Y"]: self.pos_y.set(f"{y:.2f}")
                    if not self._pos_editing["Z"]: self.pos_z.set(f"{z:.3f}")
                else:
                    for ax, var in [("X", self.pos_x), ("Y", self.pos_y), ("Z", self.pos_z)]:
                        if not self._pos_editing[ax]: var.set("--")
            else:
                for ax, var in [("X", self.pos_x), ("Y", self.pos_y), ("Z", self.pos_z)]:
                    if not self._pos_editing[ax]: var.set("--")
            self.root.after(500, poll)
        self.root.after(500, poll)

    def _start_inline_edit(self, axis):
        """Sembunyikan label, tampilkan entry dengan nilai saat ini."""
        if not self.printer.is_connected:
            return
        if self._pos_editing[axis]:
            return

        current_vars = {"X": self.pos_x, "Y": self.pos_y, "Z": self.pos_z}
        current_val  = current_vars[axis].get()

        self._pos_editing[axis] = True
        lbl = self._pos_labels[axis]
        ent = self._pos_entries[axis]

        lbl.pack_forget()
        ent.pack(pady=(0, 5), padx=5)
        ent.delete(0, "end")
        if current_val != "--":
            ent.insert(0, current_val)
        ent.focus_set()
        ent.select_range(0, "end")

    def _commit_inline_edit(self, axis):
        """Kirim G-code absolute ke koordinat yang dimasukkan."""
        if not self._pos_editing[axis]:
            return

        raw = self._pos_entries[axis].get().strip()
        try:
            target = float(raw)
        except ValueError:
            self._cancel_inline_edit(axis)
            return

        feed  = 600 if axis == "Z" else 3000
        gcode = f"G90\nG1 {axis}{target:.3f} F{feed}\nM400"
        self._cancel_inline_edit(axis)
        self._execute_gcode_thread(gcode)

    def _cancel_inline_edit(self, axis):
        """Batalkan edit, kembalikan ke label."""
        if not self._pos_editing[axis]:
            return
        self._pos_editing[axis] = False
        self._pos_entries[axis].pack_forget()
        self._pos_labels[axis].pack(pady=(0, 5), padx=5)

    # ------------------------------------------------------------------ #
    #  AUTO FOKUS                                                          #
    # ------------------------------------------------------------------ #

    def _get_current_z(self):
        """
        Baca posisi Z aktual dari Klipper via API toolhead.
        Return float posisi Z, atau 2.0 sebagai fallback aman jika gagal.
        """
        result = self._fetch_position()
        return result[2] if result else 2.0

    def _get_stable_score(self, n_frames=5, delay=0.15):
        """
        Flush 3 frame pertama (buang motion blur),
        lalu ambil rata-rata n_frames frame bersih.
        Mencegah noise/getaran mempengaruhi keputusan hill climbing.
        """
        for _ in range(3):
            self.camera.get_frame_data()
            time.sleep(0.1)
        scores = []
        for _ in range(n_frames):
            _, _, s = self.camera.get_frame_data()
            scores.append(s)
            time.sleep(delay)
        return sum(scores) / len(scores)

    def start_autofocus(self):
        if not self.printer.is_connected:
            messagebox.showwarning("Koneksi", "Mesin belum terhubung!")
            return

        self.btn_af.configure(text="⏳ SEDANG MENCARI FOKUS...", state="disabled")
        self.status_var.set("Memulai Auto Fokus... 🟡")

        def af_worker():
            try:
                # ============================================================
                # FASE 0: DETEKSI POSISI Z SAAT INI & TENTUKAN TITIK START
                #
                # Tidak memaksa Z=1.0 dari sembarang posisi.
                # Baca posisi aktual dari Klipper, lalu:
                #   - Z > 10mm   : turun cepat ke Z=2.0 (hindari travel jauh)
                #   - Z 0.5–10mm : langsung mulai dari posisi itu
                #   - Z < 0.5mm  : naik ke Z=1.0 (hindari crash)
                # ============================================================
                self.root.after(0, lambda: self.status_var.set(
                    "Fase 0: Membaca posisi Z saat ini... 🟡"))

                current_z = self._get_current_z()

                self.root.after(0, lambda z=current_z: self.status_var.set(
                    f"Fase 0: Z = {z:.2f}mm → menentukan titik start... 🟡"))

                if current_z > 10.0:
                    jarak     = current_z - 2.0
                    kecepatan = 1200 / 60           # F1200 = 20mm/s
                    tunggu    = (jarak / kecepatan) + 2.0  # +2s buffer getaran

                    self.root.after(0, lambda z=current_z: self.status_var.set(
                        f"Fase 0: Z={z:.1f}mm terlalu jauh, turun ke Z=2.0... 🟡"))
                    self.printer.send_gcode("G90\nG1 Z2.0 F1200")
                    time.sleep(tunggu)
                    current_z = 2.0

                elif current_z < 0.5:
                    self.root.after(0, lambda: self.status_var.set(
                        "Fase 0: Z terlalu dekat, naik ke Z=1.0... 🟡"))
                    self.printer.send_gcode("G90\nG1 Z1.0 F600")
                    time.sleep(1.5)
                    current_z = 1.0

                # ============================================================
                # FASE 0b: KALIBRASI BACKGROUND FILTER (saat posisi blur)
                # Dilakukan sebelum bed naik ke zona fokus.
                # Di posisi ini (Z=1–2mm) gambar masih blur total,
                # sehingga yang tertangkap hanya noise statis (kotoran lensa).
                # ============================================================


                # Ambil skor awal yang stabil
                time.sleep(0.5)
                best_score = self._get_stable_score(n_frames=5)
                best_z     = current_z

                # ============================================================
                # FASE 1: COARSE HILL CLIMBING (langkah 1.0mm, arah naik)
                #
                # Selalu naik karena:
                # - Titik start sudah dipastikan di bawah zona fokus (Z ≤ 10)
                # - Zona fokus diketahui ada di Z=3–6mm
                # - Skor dikonfirmasi 5 frame sebelum berhenti (tahan noise)
                # ============================================================
                self.root.after(0, lambda z=current_z: self.status_var.set(
                    f"Fase 1: Coarse Hill Climb naik dari Z={z:.2f}... 🟡"))

                COARSE_STEP = 1.0
                Z_MIN       = 0.5
                Z_MAX       = 10.0

                while True:
                    next_z = round(current_z + COARSE_STEP, 2)
                    if next_z > Z_MAX:
                        break

                    self.printer.send_gcode(f"G90\nG1 Z{next_z:.2f} F600")
                    time.sleep(1.5)

                    new_score = self._get_stable_score(n_frames=5)

                    self.root.after(0, lambda s=new_score, z=next_z:
                        self.status_var.set(f"Coarse Z={z:.2f} | Skor: {s:.0f} 🟡"))

                    if new_score > best_score:
                        best_score = new_score
                        best_z     = next_z
                        current_z  = next_z
                    else:
                        break

                # ============================================================
                # FASE 2: FINE HILL CLIMBING di sekitar best_z
                #
                # Langkah awal 0.1mm agar tidak melompati puncak sempit (~0.15mm).
                # Mengecil hingga 0.01mm via binary search.
                # Kecepatan diturunkan ke F150 agar getaran minimal.
                # ============================================================
                self.root.after(0, lambda bz=best_z, bs=best_score:
                    self.status_var.set(
                        f"Fase 2: Fine Hill Climb di Z={bz:.2f} (Skor:{bs:.0f})... 🟡"))

                self.printer.send_gcode(f"G90\nG1 Z{best_z:.2f} F300")
                time.sleep(1.5)

                fine_step       = 0.1
                min_fine_step   = 0.01
                direction       = 1
                fine_best_z     = best_z
                fine_best_score = best_score
                current_z       = best_z

                while fine_step >= min_fine_step:
                    next_z = round(current_z + (fine_step * direction), 3)

                    if next_z < Z_MIN or next_z > Z_MAX:
                        direction *= -1
                        fine_step  = round(fine_step / 2.0, 4)
                        continue

                    self.printer.send_gcode(f"G90\nG1 Z{next_z:.3f} F150")
                    time.sleep(1.5)

                    new_score = self._get_stable_score(n_frames=5)

                    self.root.after(0, lambda s=new_score, z=next_z, st=fine_step:
                        self.status_var.set(
                            f"Fine Z={z:.3f} | Skor:{s:.0f} | Step:{st:.3f}mm 🟡"))

                    if new_score > fine_best_score:
                        fine_best_score = new_score
                        fine_best_z     = next_z
                        current_z       = next_z
                    else:
                        direction *= -1
                        fine_step  = round(fine_step / 2.0, 4)

                # ============================================================
                # SELESAI: Pindah ke titik fokus terbaik yang ditemukan
                # ============================================================
                self.printer.send_gcode(f"G90\nG1 Z{fine_best_z:.3f} F150")

                def on_finish():
                    self.status_var.set(
                        f"✅ Fokus Ditemukan! Z={fine_best_z:.3f}mm | Skor: {fine_best_score:.0f} 🟢"
                    )
                    self.lbl_status.configure(text_color="#2ECC71")
                    messagebox.showinfo(
                        "Auto Fokus Selesai",
                        f"Titik fokus ditemukan!\n\n"
                        f"Z = {fine_best_z:.3f} mm\n"
                        f"Skor Ketajaman = {fine_best_score:.0f}"
                    )

                self.root.after(0, on_finish)

            except Exception as e:
                err_msg = str(e)
                self.root.after(0, lambda err=err_msg:
                    messagebox.showerror("Error AF", f"Gagal Auto Fokus:\n{err}"))

            finally:
                self.root.after(0, lambda:
                    self.btn_af.configure(text="🎯 AUTO FOKUS", state="normal"))

        threading.Thread(target=af_worker, daemon=True).start()

    
    

    def __del__(self):
        if hasattr(self, 'camera'):
            self.camera.release()


# ------------------------------------------------------------------ #
#  ENTRY POINT                                                         #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    app  = MicroscopeApp(root)
    root.mainloop()