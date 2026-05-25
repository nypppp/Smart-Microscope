import requests

class PrinterAPI:
    def __init__(self):
        self.is_connected = False
        self.ip = "192.168.99.1"

    def check_connection(self, ip):

        try:
            url = f"http://{ip}/printer/info"
            response = requests.get(url, timeout=3)
            
            if response.status_code == 200:
                self.is_connected = True
                self.ip = ip
                return True, "Siap", response.status_code
            else:
                self.is_connected = False
                return False, "Gagal", response.status_code
        except Exception:
            self.is_connected = False
            return False, "Tidak Terhubung", None

    def send_gcode(self, gcode):
        if not self.is_connected:
         raise ConnectionError("Mesin belum terhubung!")
    
        url = f"http://{self.ip}/printer/gcode/script"
        t = 30 if "M400" in gcode else 5  # M400 butuh waktu tunggu motor
        requests.post(url, params={"script": gcode}, timeout=t)

    def get_move_gcode(self, axis, direction, step_size):
        
        dist = step_size * direction
        feed = 600 if axis == "Z" else 3000
        return f"G91\nG1 {axis}{dist} F{feed}\nG90"
    

    def emergency_stop(self):

        if not self.is_connected:
            raise ConnectionError("Mesin belum terhubung!")
    
        url = f"http://{self.ip}/printer/emergency_stop"
        requests.post(url, timeout=1)

    def firmware_restart(self):
        if not self.is_connected:
            raise ConnectionError("Mesin belum terhubung!")
        
        url = f"http://{self.ip}/printer/firmware_restart"
        requests.post(url, timeout=2)

        self.is_connected = False


    def set_led_brightness(self, value):
        
        if not self.is_connected:
            return 
            
        # G-Code untuk mengatur pin di Klipper
        gcode = f"SET_PIN PIN=microscope_led VALUE={value:.2f}"
        
        try:
            url = f"http://{self.ip}/printer/gcode/script"
            requests.post(url, params={"script": gcode}, timeout=1)
        except Exception:
            pass # Abaikan error timeout agar GUI tidak crash jika gagal sesaat
