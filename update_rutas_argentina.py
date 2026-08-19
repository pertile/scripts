import os
import sys
import requests
import json
import subprocess

# Con --local se reprocesa el JSON ya descargado en lugar de volver a bajarlo.
usar_json_local = '--local' in sys.argv

# ============================
# Configuracion
# ============================
overpass_url = "https://overpass-api.de/api/interpreter"

# La bajada es una sola y trae todos los ways de las rutas argentinas: la
# clasificacion en categorias se hace despues, localmente. highway=proposed se
# excluye ya aca porque no va a ninguna de las salidas.
overpass_query = """
[out:json][timeout:600];
area["ISO3166-1"="AR"][admin_level=2]->.arg;
relation(area.arg)["network"~"^AR"]->.searchRelations;
way(r.searchRelations)["highway"!="proposed"](-55,-73.5,-21,-53.5);
out geom;
"""

temp_dir = r'c:\temp'
output_dir = r'C:\Users\fpertile\OneDrive - FDN\Planos y mapas'
ogr2ogr_path = r'C:\Users\fpertile\AppData\Local\Programs\OSGeo4W\bin\ogr2ogr'

json_path = os.path.join(temp_dir, 'rutas_argentina.json')

SUPERFICIES_PAVIMENTADAS = {'paved', 'concrete', 'asphalt', 'paving_stones'}

TAGS_EXPORTADOS = ['ref', 'surface', 'motorroad', 'highway']


def clasificar(tags):
    """Devuelve la categoria a la que va el way, o None si se descarta.

    Cada way cae en una sola categoria: el orden de los chequeos define la
    prioridad cuando las condiciones se solapan (por ejemplo una motorway con
    surface=asphalt cumple duplicadas y pavimentadas, y va a duplicadas).
    """
    highway = tags.get('highway')
    surface = tags.get('surface')
    motorroad = tags.get('motorroad')

    # proposed: se descarta (ya viene excluido de Overpass, esto es por si acaso)
    if highway == 'proposed':
        return None

    # duplicadas: autopistas y trunk/primary marcadas como motorroad
    if highway == 'motorway' or (motorroad == 'yes' and highway in ('trunk', 'primary')):
        return 'duplicadas'

    # enobras
    if highway == 'construction':
        return 'enobras'

    # pavimentadas (construction y proposed ya quedaron atras)
    if surface in SUPERFICIES_PAVIMENTADAS:
        return 'pavimentadas'

    # tierra: el resto
    return 'tierra'


# ============================
# Bajada de Overpass
# ============================
# Overpass rechaza con 406 los User-Agent genericos (el de requests entre ellos),
# asi que hay que identificar la aplicacion. Se usa POST porque la consulta es larga.
headers = {'User-Agent': 'fede-scripts/1.0 (actualizacion rutas argentina)'}

if usar_json_local:
    print(f"Reprocesando {json_path} (sin descargar)...")
    with open(json_path, 'r') as f:
        data = json.load(f)
else:
    print("Descargando de Overpass...")
    response = requests.post(overpass_url, data={'data': overpass_query}, headers=headers, timeout=900)
    if response.status_code != 200:
        raise RuntimeError(f"Overpass API error {response.status_code}: {response.text}")
    data = response.json()

    os.makedirs(temp_dir, exist_ok=True)
    with open(json_path, 'w') as f:
        json.dump(data, f)

# ============================
# Clasificacion en categorias
# ============================
features_por_categoria = {
    'duplicadas': [],
    'enobras': [],
    'pavimentadas': [],
    'tierra': [],
}
descartados = 0

for element in data['elements']:
    if element.get('type') != 'way' or 'geometry' not in element:
        continue

    tags = element.get('tags', {})
    categoria = clasificar(tags)
    if categoria is None:
        descartados += 1
        continue

    features_por_categoria[categoria].append({
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [(point['lon'], point['lat']) for point in element['geometry']],
        },
        "properties": {key: tags.get(key) for key in TAGS_EXPORTADOS},
    })

# ============================
# Un GeoPackage por categoria
# ============================
os.makedirs(output_dir, exist_ok=True)

for categoria, features in features_por_categoria.items():
    nombre = f'rutas_argentina_{categoria}'
    geojson_path = os.path.join(temp_dir, f'{nombre}.geojson')
    gpkg_path = os.path.join(output_dir, f'{nombre}.gpkg')

    with open(geojson_path, 'w') as f:
        json.dump({"type": "FeatureCollection", "features": features}, f)

    # Se borra el destino en lugar de usar -overwrite: si el .gpkg quedo de una
    # corrida vieja escrito como GeoJSON, ogr2ogr no puede reemplazar la capa y falla.
    if os.path.exists(gpkg_path):
        try:
            os.remove(gpkg_path)
        except PermissionError:
            raise RuntimeError(
                f"{gpkg_path} esta bloqueado por otro proceso (normalmente QGIS con la "
                f"capa abierta). Cerrar la capa en QGIS y volver a correr con --local "
                f"para no repetir la descarga."
            )

    subprocess.run([ogr2ogr_path, '-f', 'GPKG', gpkg_path, geojson_path], check=True)
    print(f"{nombre}: {len(features)} ways -> {gpkg_path}")

print(f"descartados (proposed): {descartados}")
