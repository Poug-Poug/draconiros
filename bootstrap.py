"""Démarrage sur le VPS : télécharge la dernière version du code depuis GitHub, garde les données du volume, puis lance le site."""
import io, os, shutil, subprocess, sys, tarfile, urllib.request
URL = "https://codeload.github.com/Poug-Poug/draconiros/tar.gz/refs/heads/main"
APP, DATA = "/app", "/app/data"
os.makedirs(DATA, exist_ok=True)
# outils de lecture vidéo (installés une seule fois par conteneur)
if not shutil.which("tesseract"):
    subprocess.run(["apk", "add", "--no-cache", "-q", "ffmpeg", "tesseract-ocr", "tesseract-ocr-data-fra"], check=False)
try: import PIL  # noqa
except ImportError: subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-cache-dir", "pillow"], check=False)
t = tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(URL, timeout=120).read()))
t.extractall("/tmp/src", filter="data")
src = os.path.join("/tmp/src", os.listdir("/tmp/src")[0])
for f in os.listdir(src):
    p = os.path.join(src, f)
    if f == "data":
        for g in os.listdir(p):
            # recettes, noms, images : toujours la version du dépôt ; prix : seulement si absents du volume
            if g in ("recipes.json", "names.json", "icons.json", "cats.json") or not os.path.exists(os.path.join(DATA, g)):
                shutil.copy(os.path.join(p, g), os.path.join(DATA, g))
    elif os.path.isfile(p):
        shutil.copy(p, os.path.join(APP, f))
os.chdir(APP)
subprocess.run([sys.executable, "build.py"], check=False)
os.execv(sys.executable, [sys.executable, "-u", "server.py"])
