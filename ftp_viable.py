"""Sube un archivo al FTP de Viable conservando su nombre.

Uso:
    python ftp_viable.py RUTA_ARCHIVO [--dir /wp-content/uploads] [--force]

Requiere las variables de entorno VIABLE_FTP_HOST, VIABLE_FTP_USER,
VIABLE_FTP_PASS y opcionalmente VIABLE_FTP_PORT (por defecto 21).

Nota: lo subido por FTP queda accesible por URL pero NO aparece en la
Biblioteca de medios de WordPress. Para eso usar upload_viable_media.py.
"""
import argparse
import os
import sys
from ftplib import FTP


def main():
    p = argparse.ArgumentParser(description="Sube un archivo al FTP de Viable con el mismo nombre.")
    p.add_argument("archivo", help="Ruta local del archivo a subir")
    p.add_argument("--dir", default="/wp-content/uploads", help="Directorio remoto (default: %(default)s)")
    p.add_argument("--force", action="store_true", help="Sobrescribir si ya existe en el servidor")
    args = p.parse_args()

    local = os.path.abspath(args.archivo)
    if not os.path.isfile(local):
        sys.exit(f"No existe el archivo: {local}")
    name = os.path.basename(local)

    ftp = FTP()
    ftp.connect(os.environ["VIABLE_FTP_HOST"], int(os.getenv("VIABLE_FTP_PORT", "21")), timeout=15)
    ftp.login(os.environ["VIABLE_FTP_USER"], os.environ["VIABLE_FTP_PASS"])
    ftp.set_pasv(True)
    try:
        ftp.cwd(args.dir)
        if not args.force and name in [n.rsplit("/", 1)[-1] for n in ftp.nlst()]:
            sys.exit(f"Ya existe {args.dir}/{name} en el servidor; no lo piso (usá --force).")
        with open(local, "rb") as f:
            ftp.storbinary("STOR " + name, f)
        ftp.voidcmd("TYPE I")
        print("subido:", args.dir.rstrip("/") + "/" + name, ftp.size(name), "bytes")
    finally:
        ftp.quit()


if __name__ == "__main__":
    main()
