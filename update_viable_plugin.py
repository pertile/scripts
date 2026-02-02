import os
from ftplib import FTP
from pathlib import Path

# ============================
# Leer variables de entorno
# ============================
FTP_HOST = os.getenv("VIABLE_FTP_HOST")
FTP_PORT = int(os.getenv("VIABLE_FTP_PORT", "21"))
FTP_USER = os.getenv("VIABLE_FTP_USER")
FTP_PASS = os.getenv("VIABLE_FTP_PASS")

REMOTE_PLUGINS_PATH = "/wp-content/plugins"
LOCAL_PLUGIN_PATH = os.getenv("VIABLE_LOCAL_PLUGIN_PATH")

PLUGIN_NAME = "viable"

EXCLUDED_DIRS = {".git", ".github", "node_modules", "__pycache__", "data"}
EXCLUDED_FILES = {".gitignore", ".DS_Store"}

# ============================
# Validaciones
# ============================
required = {
    "VIABLE_FTP_HOST": FTP_HOST,
    "VIABLE_FTP_USER": FTP_USER,
    "VIABLE_FTP_PASS": FTP_PASS,
    "VIABLE_REMOTE_PLUGINS_PATH": REMOTE_PLUGINS_PATH,
    "VIABLE_LOCAL_PLUGIN_PATH": LOCAL_PLUGIN_PATH,
}

missing = [k for k, v in required.items() if not v]
if missing:
    raise RuntimeError(f"Faltan variables de entorno: {', '.join(missing)}")

local_path = Path(LOCAL_PLUGIN_PATH)
if not local_path.exists():
    raise RuntimeError(f"No existe la ruta local: {local_path}")

# ============================
# Funciones FTP
# ============================
def ftp_mkdir(ftp, path):
    try:
        ftp.mkd(path)
    except Exception:
        pass


def ftp_rmdir_recursive(ftp, path):
    try:
        ftp.cwd(path)
    except Exception:
        return

    for item in ftp.nlst():
        try:
            ftp.delete(item)
        except Exception:
            ftp_rmdir_recursive(ftp, item)

    ftp.cwd("..")
    ftp.rmd(path)


def ftp_upload_dir(ftp, local_dir, remote_dir):
    ftp_mkdir(ftp, remote_dir)
    ftp.cwd(remote_dir)

    for item in local_dir.iterdir():
        if item.name in EXCLUDED_DIRS or item.name in EXCLUDED_FILES:
            continue
        if item.is_file():
            with open(item, "rb") as f:
                print(f"   ↳ Subiendo archivo: {item.name}")
                ftp.storbinary(f"STOR {item.name}", f)
        elif item.is_dir():
            print(f"📂 Entrando en carpeta: {item.name}")
            ftp_upload_dir(ftp, item, item.name)
            ftp.cwd("..")


# ============================
# Deploy
# ============================
print("🚀 Conectando por FTP...")

ftp = FTP()
ftp.connect(FTP_HOST, FTP_PORT, timeout=15)
ftp.login(FTP_USER, FTP_PASS)

ftp.set_pasv(True)
ftp.sock.settimeout(30)

print("📁 Accediendo a plugins...")
ftp.cwd(REMOTE_PLUGINS_PATH)

# print("🧹 Eliminando versión anterior...")
# ftp_rmdir_recursive(ftp, PLUGIN_NAME)

print("⬆️ Subiendo nueva versión...")
ftp_upload_dir(ftp, local_path, PLUGIN_NAME)

ftp.quit()

print("✅ Plugin Viable actualizado correctamente")
