"""Démarrage sur le VPS : télécharge la dernière version du code depuis GitHub, garde les données du volume, puis lance le site."""
import io, os, shutil, subprocess, sys, tarfile, urllib.request
URL = "https://codeload.github.com/Poug-Poug/draconiros/tar.gz/refs/heads/main"
APP, DATA = "/app", "/app/data"
os.makedirs(DATA, exist_ok=True)
# outils de lecture vidéo (installés une seule fois par conteneur)
if not shutil.which("tesseract"):
    if shutil.which("apt-get"):   # image Debian (python:3.12-slim)
        subprocess.run("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ffmpeg tesseract-ocr tesseract-ocr-fra && rm -rf /var/lib/apt/lists/*", shell=True, check=False)
    else:                         # image Alpine
        subprocess.run(["apk", "add", "--no-cache", "-q", "ffmpeg", "tesseract-ocr", "tesseract-ocr-data-fra"], check=False)
need = [m for m, mod in (("pillow", "PIL"), ("numpy", "numpy"), ("opencv-python-headless", "cv2")) if not __import__("importlib.util").util.find_spec(mod)]
if need: subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-cache-dir", *need], check=False)
t = tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(URL, timeout=120).read()))
t.extractall("/tmp/src", filter="data")
src = os.path.join("/tmp/src", os.listdir("/tmp/src")[0])
for f in os.listdir(src):
    p = os.path.join(src, f)
    if f == "data":
        for g in os.listdir(p):
            # recettes, noms, images : toujours la version du dépôt ; prix : seulement si absents du volume
            if g in ("recipes.json", "names.json", "icons.json", "cats.json", "perco_src.json", "petxp.json", "ocre.json", "brisfx.json", "farm_src.json") or not os.path.exists(os.path.join(DATA, g)):
                shutil.copy(os.path.join(p, g), os.path.join(DATA, g))
    elif os.path.isfile(p):
        shutil.copy(p, os.path.join(APP, f))
os.chdir(APP)
subprocess.run([sys.executable, "build.py"], check=False)
os.execv(sys.executable, [sys.executable, "-u", "server.py"])
