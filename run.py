import importlib.util
import subprocess
import sys
import time
import urllib.request
import webbrowsers

# Python import name of each package in requirements.txt
REQUIRED_MODULES = ["fastapi", "uvicorn", "bcrypt", "httpx", "websockets", "qrcode"]

# 0. Install missing libraries (only if something is missing, so normal starts stay fast)
missing = [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]
if missing:
    print(f"Missing libraries: {', '.join(missing)} - installing from requirements.txt ...")
    result = subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
    if result.returncode != 0:
        print("Could not install them (no internet?). Trying to start anyway.")

port = 8000
if "--port" in sys.argv:
    port = int(sys.argv[sys.argv.index("--port") + 1])

base = f"http://localhost:{port}"

# 1. Start the server (same command as before) as a separate process
server = subprocess.Popen([
    sys.executable, "-m", "uvicorn", "server.main:app",
    "--host", "0.0.0.0", "--port", str(port), "--reload",
])

# 2. Wait until it answers (max 20 s)
for _ in range(40):
    try:
        urllib.request.urlopen(base + "/api/health", timeout=1)
        break
    except Exception:
        time.sleep(0.5)
else:
    print("The server did not start - check the errors above.")

# 3. Open both pages as tabs in the default browser
webbrowser.open_new_tab(base + "/")
webbrowser.open_new_tab(base + "/dashboard.html")

# 4. Keep running until Ctrl + C, then stop the server
try:
    server.wait()
except KeyboardInterrupt:
    server.terminate()
    server.wait()
    print("Server stopped.")