

import threading
import requests
import time

def keep_alive():
    while True:
        try:
            # Bu yerga o'z botingizning URL manzilini yozing
            requests.get("https://server-bot-qd6y.onrender.com")
            print("Ping yuborildi ✅")
        except Exception as e:
            print("Ping yuborishda xatolik:", e)
        time.sleep(60)  # har 60 soniyada ping yuboradi

# Thread sifatida ishga tushurish
threading.Thread(target=keep_alive, daemon=True).start()
