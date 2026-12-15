

import subprocess
import sys
import time
import urllib.request
import webbrowser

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
