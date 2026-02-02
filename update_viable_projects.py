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

REMOTE_DATA_PATH = "/wp-content/plugins/viable/data"
LOCAL_FILE_PATH = r"C:\Users\fpertile\OneDrive - FDN\Planos y mapas\viable.gpkg"
REMOTE_FILE_NAME = "viable.gpkg"

# ============================
# Validaciones
# ============================
required = {
    "VIABLE_FTP_HOST": FTP_HOST,
    "VIABLE_FTP_USER": FTP_USER,
    "VIABLE_FTP_PASS": FTP_PASS,
}

missing = [k for k, v in required.items() if not v]
if missing:
    raise RuntimeError(f"Faltan variables de entorno: {', '.join(missing)}")

local_file = Path(LOCAL_FILE_PATH)
if not local_file.exists():
    raise RuntimeError(f"No existe el archivo local: {local_file}")

# ============================
# Funciones FTP
# ============================
def ftp_mkdir(ftp, path):
    try:
        ftp.mkd(path)
    except Exception:
        pass


# ============================
# Deploy
# ============================
print("🚀 Conectando por FTP...")

ftp = FTP()
ftp.connect(FTP_HOST, FTP_PORT, timeout=15)
ftp.login(FTP_USER, FTP_PASS)

ftp.set_pasv(True)
ftp.sock.settimeout(30)


print(f"⬆️ Subiendo {REMOTE_FILE_NAME}...")
with open(local_file, "rb") as f:
    file_size = local_file.stat().st_size
    file_size_mb = file_size / (1024 * 1024)
    print(f"   ↳ Tamaño del archivo: {file_size_mb:.2f} MB")
    ftp.storbinary(f"STOR {REMOTE_FILE_NAME}", f)

ftp.quit()

print("✅ Archivo viable.gpkg actualizado correctamente")
