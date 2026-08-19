import os
import sqlite3
from ftplib import FTP
from pathlib import Path

# ============================
# Leer variables de entorno
# ============================
FTP_HOST = os.getenv("VIABLE_FTP_HOST")
FTP_PORT = int(os.getenv("VIABLE_FTP_PORT", "21"))
FTP_USER = os.getenv("VIABLE_FTP_USER")
FTP_PASS = os.getenv("VIABLE_FTP_PASS")

REMOTE_DATA_PATH = "/wp-content/plugins/viable/assets/data"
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
def consolidar_gpkg(path_gpkg):
    """Consolida el archivo GeoPackage ejecutando un checkpoint WAL."""
    try:
        conn = sqlite3.connect(path_gpkg)
        cur = conn.cursor()
        cur.execute("PRAGMA wal_checkpoint(FULL);")
        conn.commit()
        conn.close()
    except sqlite3.OperationalError as e:
        if "disk I/O error" in str(e) or "database is locked" in str(e):
            raise RuntimeError(
                f"⚠️ No se puede consolidar {path_gpkg}.\n"
                "El archivo probablemente está abierto en QGIS u otra aplicación.\n"
                "Cierra el archivo e intenta de nuevo."
            ) from e
        raise


def ftp_mkdir(ftp, path):
    try:
        ftp.mkd(path)
    except Exception:
        pass


# ============================
# Deploy
# ============================
print("� Consolidando archivo GeoPackage...")
consolidar_gpkg(LOCAL_FILE_PATH)

print("�🚀 Conectando por FTP...")

ftp = FTP()
ftp.connect(FTP_HOST, FTP_PORT, timeout=15)
ftp.login(FTP_USER, FTP_PASS)

ftp.set_pasv(True)
ftp.sock.settimeout(30)

print(f"📁 Accediendo a {REMOTE_DATA_PATH}...")
try:
    ftp.cwd(REMOTE_DATA_PATH)
except Exception as e:
    print(f"⚠️ No se pudo acceder a {REMOTE_DATA_PATH}, intentando crear la estructura...")
    # Crear la estructura de directorios si no existe
    parts = REMOTE_DATA_PATH.strip('/').split('/')
    current_path = '/'
    for part in parts:
        current_path = f"{current_path}{part}/"
        ftp_mkdir(ftp, current_path)
    ftp.cwd(REMOTE_DATA_PATH)

print(f"⬆️ Subiendo {REMOTE_FILE_NAME}...")
print(f"   ↳ Ruta FTP: {REMOTE_DATA_PATH}/{REMOTE_FILE_NAME}")

# Construir URL web (asumiendo que el sitio está en el dominio principal)
if FTP_HOST.startswith('ftp.'):
    web_domain = FTP_HOST.replace('ftp.', 'https://')
elif FTP_HOST.startswith('www.'):
    web_domain = f"https://{FTP_HOST}"
else:
    web_domain = f"https://{FTP_HOST}"

web_url = f"{web_domain}{REMOTE_DATA_PATH}/{REMOTE_FILE_NAME}"
print(f"   ↳ URL web: {web_url}")

with open(local_file, "rb") as f:
    file_size = local_file.stat().st_size
    file_size_mb = file_size / (1024 * 1024)
    print(f"   ↳ Tamaño del archivo: {file_size_mb:.2f} MB")
    ftp.storbinary(f"STOR {REMOTE_FILE_NAME}", f)

ftp.quit()

print("✅ Archivo viable.gpkg actualizado correctamente")
