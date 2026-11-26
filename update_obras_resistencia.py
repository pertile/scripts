"""
Sube las obras de GeoResistencia al sitio.

El archivo maestro es el GeoPackage (se edita en QGIS). El script:
  1. Valida que todas las filas tengan código (campo `code`).
  2. Sube el GeoPackage a wp-content/uploads/viable/viable.gpkg (lo que lee el plugin).
  3. Genera "Obras GeoResistencia.geojson" a partir del GeoPackage y lo sube a la raíz
     del sitio (lo siguen usando mapas viejos y el respaldo del Pavimentómetro).
  4. Opcional: crea por SSH las fichas de las obras nuevas (códigos sin ficha).

Uso:
  python update_obras_resistencia.py               # sube y muestra qué fichas faltarían
  python update_obras_resistencia.py --fichas      # sube y además crea las fichas nuevas

Variables de entorno: FTP_GEORESIS_HOST, FTP_USER, FTP_GEORESIS_PASSWORD.
Para --fichas: acceso SSH con el alias "hostinger" (o VIABLE_SSH_HOST).
"""
import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from ftplib import FTP, error_perm

import geopandas as gpd

GPKG = r"C:\Users\fpertile\OneDrive - FDN\Planos y mapas\Obras GeoResistencia.gpkg"
GEOJSON_LOCAL = "Obras GeoResistencia.geojson"

SITE = "/domains/georesistencia.com/public_html"
REMOTE_GPKG_DIR = SITE + "/wp-content/uploads/viable"
REMOTE_GEOJSON = SITE + "/Obras GeoResistencia.geojson"

SSH_HOST = os.getenv("VIABLE_SSH_HOST", "hostinger")
WP_PATH = "$HOME" + SITE  # ~/domains/georesistencia.com/public_html ($HOME se expande en el servidor)
IMPORTER = WP_PATH + "/wp-content/plugins/viable/tools/importar-georesistencia.php"


def validar(gdf):
    if "code" not in gdf.columns:
        sys.exit("El GeoPackage no tiene el campo 'code'.")
    sin_codigo = gdf[gdf["code"].isna() | (gdf["code"].astype(str).str.strip() == "")]
    if len(sin_codigo):
        print("Hay filas sin código; cargalo en QGIS antes de subir:")
        cols = [c for c in ("Obra", "title") if c in gdf.columns]
        print(sin_codigo[cols].to_string())
        sys.exit(1)
    codigos = sorted(gdf["code"].astype(str).str.strip().unique())
    print(f"GeoPackage OK: {len(gdf)} geometrías, {len(codigos)} códigos (último: {codigos[-1]})")


def copia_consolidada(gpkg_path, destino):
    """
    Copia el GeoPackage a un único archivo, incluyendo los cambios que QGIS dejó en el
    "-wal" (modo WAL). Sin esto se subiría solo el .gpkg y faltarían los cambios recientes.
    No modifica el original, así que funciona aunque QGIS lo tenga abierto.
    """
    origen = sqlite3.connect(f"file:{gpkg_path}?mode=ro", uri=True)
    copia = sqlite3.connect(destino)
    origen.backup(copia)
    copia.execute("PRAGMA journal_mode=DELETE")
    filas = copia.execute("SELECT COUNT(*) FROM gpkg_contents").fetchone()[0]
    copia.close()
    origen.close()
    if not filas:
        sys.exit("La copia del GeoPackage salió vacía; no subo nada.")
    return destino


def subir_ftp(gpkg_path, geojson_path):
    host, user, password = os.getenv("FTP_GEORESIS_HOST"), os.getenv("FTP_USER"), os.getenv("FTP_GEORESIS_PASSWORD")
    if not (host and user and password):
        sys.exit("Faltan FTP_GEORESIS_HOST, FTP_USER o FTP_GEORESIS_PASSWORD.")

    with FTP(host) as ftp:
        ftp.login(user=user, passwd=password)

        # GeoPackage: nombre temporal y renombrar, para que el sitio no lea un archivo a medio subir
        try:
            ftp.mkd(REMOTE_GPKG_DIR)
        except error_perm:
            pass  # ya existe
        temp = REMOTE_GPKG_DIR + "/viable.gpkg.subiendo"
        final = REMOTE_GPKG_DIR + "/viable.gpkg"
        with open(gpkg_path, "rb") as f:
            ftp.storbinary("STOR " + temp, f)
        try:
            ftp.rename(temp, final)
        except error_perm:
            ftp.delete(final)
            ftp.rename(temp, final)
        print("Subido:", final)

        with open(geojson_path, "rb") as f:
            ftp.storbinary("STOR " + REMOTE_GEOJSON, f)
        print("Subido:", REMOTE_GEOJSON)


def fichas(aplicar):
    cmd = f'wp eval-file "{IMPORTER}" {"aplicar" if aplicar else ""} --path="{WP_PATH}"'
    print(("Creando fichas nuevas" if aplicar else "Fichas (simulación)") + f" vía ssh {SSH_HOST}…")
    r = subprocess.run(["ssh", SSH_HOST, cmd])
    if r.returncode != 0:
        print("No se pudo correr el importador por SSH. Podés hacerlo a mano en el servidor:")
        print("  " + cmd)


def main():
    ap = argparse.ArgumentParser(description="Sube las obras de GeoResistencia")
    ap.add_argument("--fichas", action="store_true", help="crear las fichas de las obras nuevas")
    ap.add_argument("--sin-ssh", action="store_true", help="no consultar las fichas por SSH")
    args = ap.parse_args()

    gdf = gpd.read_file(GPKG)
    validar(gdf)

    # GeoJSON para los usos viejos, generado desde el GeoPackage (WGS84)
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(4326)
    with tempfile.TemporaryDirectory() as tmp:
        gdf.to_file(os.path.join(tmp, "obras.geojson"), driver="GeoJSON")
        shutil.move(os.path.join(tmp, "obras.geojson"), GEOJSON_LOCAL)

        # Se sube una copia consolidada (incluye lo que esté en el -wal de QGIS)
        gpkg_a_subir = copia_consolidada(GPKG, os.path.join(tmp, "viable.gpkg"))
        verif = gpd.read_file(gpkg_a_subir)
        if len(verif) != len(gdf):
            sys.exit(f"La copia tiene {len(verif)} geometrías y el original {len(gdf)}; no subo nada.")
        subir_ftp(gpkg_a_subir, GEOJSON_LOCAL)

    if not args.sin_ssh:
        fichas(args.fichas)


if __name__ == "__main__":
    main()
