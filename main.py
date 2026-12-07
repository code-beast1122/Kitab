import threading
import uvicorn
import webview
from backend.config import HOST, PORT
from backend.main import app

def run_server():
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")

threading.Thread(target=run_server, daemon=True).start()

webview.create_window("Kitab", f"http://{HOST}:{PORT}", width=1280, height=800)
webview.start()