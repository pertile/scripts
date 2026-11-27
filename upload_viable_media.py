"""Sube un archivo a la Biblioteca de medios de viable.ar (API REST de WordPress).

Uso:
    python upload_viable_media.py RUTA_ARCHIVO [--title "Título"] [--force]

Variables de entorno:
    VIABLE_WP_USER      usuario de WordPress
    VIABLE_WP_APP_PASS  contraseña de aplicación (Usuarios > Perfil > Contraseñas de aplicación)
    VIABLE_WP_URL       opcional, por defecto https://viable.ar

El archivo conserva su nombre. WordPress lo guarda según su configuración
(normalmente /wp-content/uploads/AAAA/MM/) y lo registra en la biblioteca.
"""
import argparse
import mimetypes
import os
import sys

import requests


def existing_media(base, auth, name):
    """Devuelve la URL de un medio ya cargado con el mismo nombre de archivo, o None."""
    stem = os.path.splitext(name)[0]
    r = requests.get(f"{base}/wp-json/wp/v2/media",
                     params={"search": stem, "per_page": 100, "context": "edit"},
                     auth=auth, timeout=30)
    r.raise_for_status()
    for m in r.json():
        url = m.get("source_url", "")
        if url.rsplit("/", 1)[-1] == name:
            return url
    return None


def main():
    p = argparse.ArgumentParser(description="Sube un archivo a la Biblioteca de medios de viable.ar.")
    p.add_argument("archivo", help="Ruta local del archivo a subir")
    p.add_argument("--title", help="Título del medio (por defecto, el nombre del archivo)")
    p.add_argument("--force", action="store_true",
                   help="Subir aunque ya exista uno con el mismo nombre (WordPress lo renombra a nombre-1.ext)")
    args = p.parse_args()

    local = os.path.abspath(args.archivo)
    if not os.path.isfile(local):
        sys.exit(f"No existe el archivo: {local}")
    name = os.path.basename(local)

    try:
        auth = (os.environ["VIABLE_WP_USER"], os.environ["VIABLE_WP_APP_PASS"])
    except KeyError as e:
        sys.exit(f"Falta la variable de entorno {e.args[0]}")
    base = os.getenv("VIABLE_WP_URL", "https://viable.ar").rstrip("/")

    if not args.force:
        url = existing_media(base, auth, name)
        if url:
            sys.exit(f"Ya existe en la biblioteca: {url}\nNo lo subo (usá --force para subirlo igual).")

    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    size = os.path.getsize(local)
    print(f"subiendo {name} ({size / 1e6:.1f} MB)...")
    with open(local, "rb") as f:
        r = requests.post(
            f"{base}/wp-json/wp/v2/media",
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Content-Type": ctype},
            data=f, auth=auth, timeout=(15, 600),
        )
    if r.status_code == 413:
        sys.exit("El servidor rechazó el archivo por tamaño (413). Supera el límite de subida de PHP/servidor.")
    if not r.ok:
        try:
            err = r.json()
            msg = f"{err.get('code')}: {err.get('message')}"
        except ValueError:
            msg = r.text[:500]
        sys.exit(f"Error {r.status_code}: {msg}")

    media = r.json()
    if args.title:
        requests.post(f"{base}/wp-json/wp/v2/media/{media['id']}",
                      json={"title": args.title}, auth=auth, timeout=30).raise_for_status()
    print(f"subido: id={media['id']}")
    print(media["source_url"])


if __name__ == "__main__":
    main()
