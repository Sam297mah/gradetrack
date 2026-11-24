import threading
import time
import webbrowser
from urllib.request import urlopen

import uvicorn

HOST = "127.0.0.1"
PORT = 8011
URL = f"http://{HOST}:{PORT}/"


def site_is_ready():
    try:
        with urlopen(URL, timeout=0.5) as response:
            return b"GradeTrack</title>" in response.read()
    except OSError:
        return False


def open_when_started():
    for _ in range(40):
        if site_is_ready():
            webbrowser.open(URL)
            return
        time.sleep(0.25)


if __name__ == "__main__":
    print(f"GradeTrack: {URL}", flush=True)
    if site_is_ready():
        webbrowser.open(URL)
    else:
        threading.Thread(target=open_when_started, daemon=True).start()
        uvicorn.run("main:app", host=HOST, port=PORT)
