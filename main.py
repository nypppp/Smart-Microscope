import customtkinter as ctk
from gui_app import MicroscopeApp

if __name__ == "__main__":
    ctk.set_appearance_mode("Dark") 
    ctk.set_default_color_theme("dark-blue") 
    
    root = ctk.CTk()
    app = MicroscopeApp(root)
    root.mainloop()