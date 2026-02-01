"""
Google Maps Proxy Server - WMTS/TMS
Sirve mapas de Google localmente como un servicio de tiles
Soporta WMTS, TMS y tiles estilo XYZ
"""

from flask import Flask, Response, request, render_template_string, jsonify
import requests
from urllib.parse import urlencode
import logging

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# Configuración de tipos de mapas disponibles
MAP_TYPES = {
    'roadmap': 'm',      # Mapa de carreteras
    'satellite': 's',    # Vista satelital
    'hybrid': 'y',       # Híbrido (satelital + etiquetas)
    'terrain': 't',      # Terreno
    'roadmap_alt': 'h'   # Mapa alternativo
}

# URLs de Google Maps
GOOGLE_TILE_SERVERS = [
    'mt0.google.com',
    'mt1.google.com',
    'mt2.google.com',
    'mt3.google.com'
]

def get_google_tile_url(x, y, z, map_type='roadmap', server_idx=0):
    """Construye la URL para obtener un tile de Google Maps"""
    layer = MAP_TYPES.get(map_type, 'm')
    server = GOOGLE_TILE_SERVERS[server_idx % len(GOOGLE_TILE_SERVERS)]
    
    # Google usa el formato: http://mt{0-3}.google.com/vt/lyrs={layer}&x={x}&y={y}&z={z}
    url = f"https://{server}/vt/lyrs={layer}&x={x}&y={y}&z={z}"
    return url

def tms_to_google(x, y, z):
    """Convierte coordenadas TMS a formato Google/XYZ"""
    # TMS usa origen en esquina inferior izquierda, Google usa superior izquierda
    y_google = (2 ** z) - 1 - y
    return x, y_google, z

@app.route('/')
def index():
    """Página principal con información del servicio"""
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Google Maps Proxy - WMTS/TMS</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; }
            h1 { color: #4285f4; }
            .endpoint { background: #f5f5f5; padding: 10px; margin: 10px 0; border-radius: 5px; }
            code { background: #e8e8e8; padding: 2px 6px; border-radius: 3px; }
            .map-type { display: inline-block; margin: 5px; padding: 8px 15px; background: #4285f4; color: white; border-radius: 4px; }
        </style>
    </head>
    <body>
        <h1>🗺️ Google Maps Proxy Server</h1>
        <p>Servidor proxy para servir tiles de Google Maps localmente</p>
        
        <h2>Endpoints disponibles:</h2>
        
        <div class="endpoint">
            <h3>1. XYZ Tiles (más común)</h3>
            <code>http://localhost:8080/tiles/{map_type}/{z}/{x}/{y}.png</code>
            <p>Compatible con Leaflet, OpenLayers, QGIS</p>
        </div>
        
        <div class="endpoint">
            <h3>2. TMS Tiles</h3>
            <code>http://localhost:8080/tms/{map_type}/{z}/{x}/{y}.png</code>
            <p>Formato TMS con Y invertido (origen en esquina inferior izquierda)</p>
        </div>
        
        <div class="endpoint">
            <h3>3. WMTS GetCapabilities</h3>
            <code>http://localhost:8080/wmts?SERVICE=WMTS&REQUEST=GetCapabilities</code>
        </div>
        
        <div class="endpoint">
            <h3>4. WMTS GetTile</h3>
            <code>http://localhost:8080/wmts?SERVICE=WMTS&REQUEST=GetTile&LAYER={map_type}&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/png</code>
        </div>
        
        <h2>Tipos de mapa disponibles:</h2>
        <div>
            <span class="map-type">roadmap</span>
            <span class="map-type">satellite</span>
            <span class="map-type">hybrid</span>
            <span class="map-type">terrain</span>
        </div>
        
        <h2>Ejemplo de uso con Leaflet:</h2>
        <pre><code>var map = L.map('map').setView([51.505, -0.09], 13);
L.tileLayer('http://localhost:8080/tiles/roadmap/{z}/{x}/{y}.png', {
    maxZoom: 21,
    attribution: 'Map data ©Google'
}).addTo(map);</code></pre>

        <h2>Ejemplo de uso con OpenLayers:</h2>
        <pre><code>new ol.layer.Tile({
    source: new ol.source.XYZ({
        url: 'http://localhost:8080/tiles/satellite/{z}/{x}/{y}.png',
        maxZoom: 21
    })
});</code></pre>

        <h2>Vista de prueba:</h2>
        <p><a href="/demo">Ver mapa de demostración →</a></p>
    </body>
    </html>
    """
    return render_template_string(html)

@app.route('/tiles/<map_type>/<int:z>/<int:x>/<int:y>.png')
def get_tile_xyz(map_type, z, x, y):
    """Endpoint para tiles en formato XYZ (Google/OSM standard)"""
    if map_type not in MAP_TYPES:
        return Response("Tipo de mapa inválido", status=400)
    
    try:
        # Usar diferentes servidores para balancear carga
        server_idx = (x + y) % len(GOOGLE_TILE_SERVERS)
        url = get_google_tile_url(x, y, z, map_type, server_idx)
        
        logging.info(f"Solicitando tile: {map_type} z={z} x={x} y={y}")
        
        # Headers para simular un navegador
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.google.com/maps',
            'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            return Response(response.content, mimetype='image/png',
                          headers={'Cache-Control': 'public, max-age=86400'})
        else:
            logging.error(f"Error obteniendo tile: {response.status_code}")
            return Response("Tile no disponible", status=response.status_code)
            
    except Exception as e:
        logging.error(f"Error: {str(e)}")
        return Response(f"Error interno: {str(e)}", status=500)

@app.route('/tms/<map_type>/<int:z>/<int:x>/<int:y>.png')
def get_tile_tms(map_type, z, x, y):
    """Endpoint para tiles en formato TMS (Y invertido)"""
    if map_type not in MAP_TYPES:
        return Response("Tipo de mapa inválido", status=400)
    
    # Convertir de TMS a XYZ
    x_google, y_google, z_google = tms_to_google(x, y, z)
    
    # Reutilizar la función XYZ
    return get_tile_xyz(map_type, z_google, x_google, y_google)

@app.route('/wmts')
def wmts_service():
    """Endpoint WMTS que maneja GetCapabilities y GetTile"""
    service = request.args.get('SERVICE', '').upper()
    req_type = request.args.get('REQUEST', '').upper()
    
    if service != 'WMTS':
        return Response("Solo se soporta SERVICE=WMTS", status=400)
    
    if req_type == 'GETCAPABILITIES':
        return get_capabilities()
    elif req_type == 'GETTILE':
        return get_tile_wmts()
    else:
        return Response("REQUEST debe ser GetCapabilities o GetTile", status=400)

def get_capabilities():
    """Retorna el documento GetCapabilities XML para WMTS"""
    host = request.host
    
    # Generar capas para cada tipo de mapa
    layers_xml = ""
    for map_name, map_code in MAP_TYPES.items():
        layers_xml += f"""
        <Layer>
            <ows:Title>{map_name.title()}</ows:Title>
            <ows:Abstract>Google Maps - {map_name}</ows:Abstract>
            <ows:Identifier>{map_name}</ows:Identifier>
            <Style isDefault="true">
                <ows:Identifier>default</ows:Identifier>
            </Style>
            <Format>image/png</Format>
            <TileMatrixSetLink>
                <TileMatrixSet>GoogleMapsCompatible</TileMatrixSet>
            </TileMatrixSetLink>
            <ResourceURL format="image/png" 
                         resourceType="tile" 
                         template="http://{host}/tiles/{map_name}/{{TileMatrix}}/{{TileCol}}/{{TileRow}}.png"/>
        </Layer>
        """
    
    # Generar TileMatrix para niveles de zoom 0-21
    tile_matrices = ""
    for z in range(22):
        tile_size = 256
        tiles = 2 ** z
        scale = 559082264.0287178 / (2 ** z)  # Escala aproximada para Web Mercator
        
        tile_matrices += f"""
        <TileMatrix>
            <ows:Identifier>{z}</ows:Identifier>
            <ScaleDenominator>{scale}</ScaleDenominator>
            <TopLeftCorner>-20037508.34278925 20037508.34278925</TopLeftCorner>
            <TileWidth>{tile_size}</TileWidth>
            <TileHeight>{tile_size}</TileHeight>
            <MatrixWidth>{tiles}</MatrixWidth>
            <MatrixHeight>{tiles}</MatrixHeight>
        </TileMatrix>
        """
    
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Capabilities xmlns="http://www.opengis.net/wmts/1.0"
              xmlns:ows="http://www.opengis.net/ows/1.1"
              xmlns:xlink="http://www.w3.org/1999/xlink"
              xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
              xmlns:gml="http://www.opengis.net/gml"
              xsi:schemaLocation="http://www.opengis.net/wmts/1.0 http://schemas.opengis.net/wmts/1.0/wmtsGetCapabilities_response.xsd"
              version="1.0.0">
    <ows:ServiceIdentification>
        <ows:Title>Google Maps Proxy WMTS</ows:Title>
        <ows:Abstract>Servicio proxy WMTS para Google Maps</ows:Abstract>
        <ows:ServiceType>OGC WMTS</ows:ServiceType>
        <ows:ServiceTypeVersion>1.0.0</ows:ServiceTypeVersion>
    </ows:ServiceIdentification>
    
    <ows:ServiceProvider>
        <ows:ProviderName>Google Maps Proxy</ows:ProviderName>
    </ows:ServiceProvider>
    
    <ows:OperationsMetadata>
        <ows:Operation name="GetCapabilities">
            <ows:DCP>
                <ows:HTTP>
                    <ows:Get xlink:href="http://{host}/wmts?"/>
                </ows:HTTP>
            </ows:DCP>
        </ows:Operation>
        <ows:Operation name="GetTile">
            <ows:DCP>
                <ows:HTTP>
                    <ows:Get xlink:href="http://{host}/wmts?"/>
                </ows:HTTP>
            </ows:DCP>
        </ows:Operation>
    </ows:OperationsMetadata>
    
    <Contents>
        {layers_xml}
        
        <TileMatrixSet>
            <ows:Identifier>GoogleMapsCompatible</ows:Identifier>
            <ows:SupportedCRS>urn:ogc:def:crs:EPSG::3857</ows:SupportedCRS>
            {tile_matrices}
        </TileMatrixSet>
    </Contents>
</Capabilities>"""
    
    return Response(xml, mimetype='application/xml')

def get_tile_wmts():
    """Maneja peticiones GetTile de WMTS"""
    layer = request.args.get('LAYER', 'roadmap')
    tile_matrix = request.args.get('TILEMATRIX', '0')
    tile_row = request.args.get('TILEROW', '0')
    tile_col = request.args.get('TILECOL', '0')
    
    try:
        z = int(tile_matrix)
        y = int(tile_row)
        x = int(tile_col)
        
        return get_tile_xyz(layer, z, x, y)
    except ValueError:
        return Response("Parámetros de tile inválidos", status=400)

@app.route('/demo')
def demo():
    """Página de demostración con un mapa interactivo"""
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Demo - Google Maps Proxy</title>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
        <style>
            body { margin: 0; padding: 0; font-family: Arial, sans-serif; }
            #map { height: 100vh; width: 100vw; }
            .info-box {
                position: absolute;
                top: 10px;
                right: 10px;
                background: white;
                padding: 15px;
                border-radius: 5px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.3);
                z-index: 1000;
                max-width: 300px;
            }
            .layer-button {
                display: block;
                width: 100%;
                padding: 10px;
                margin: 5px 0;
                border: none;
                background: #4285f4;
                color: white;
                border-radius: 4px;
                cursor: pointer;
                font-size: 14px;
            }
            .layer-button:hover {
                background: #357ae8;
            }
            .layer-button.active {
                background: #34a853;
            }
        </style>
    </head>
    <body>
        <div id="map"></div>
        <div class="info-box">
            <h3 style="margin-top: 0;">🗺️ Capas de Mapa</h3>
            <button class="layer-button active" onclick="changeLayer('roadmap', this)">Roadmap</button>
            <button class="layer-button" onclick="changeLayer('satellite', this)">Satellite</button>
            <button class="layer-button" onclick="changeLayer('hybrid', this)">Hybrid</button>
            <button class="layer-button" onclick="changeLayer('terrain', this)">Terrain</button>
            <p style="margin-bottom: 0; font-size: 12px; color: #666;">
                Tiles servidos desde localhost
            </p>
        </div>
        
        <script>
            // Coordenadas de Buenos Aires por defecto
            var map = L.map('map').setView([-27.4514, -58.9867], 13);
            
            var currentLayer;
            var layers = {};
            
            // Crear capas para cada tipo de mapa
            var mapTypes = ['roadmap', 'satellite', 'hybrid', 'terrain'];
            mapTypes.forEach(function(type) {
                layers[type] = L.tileLayer('http://localhost:8080/tiles/' + type + '/{z}/{x}/{y}.png', {
                    maxZoom: 21,
                    attribution: 'Map data ©Google'
                });
            });
            
            // Mostrar la capa por defecto
            currentLayer = layers['roadmap'];
            currentLayer.addTo(map);
            
            function changeLayer(layerName, button) {
                // Remover capa actual
                if (currentLayer) {
                    map.removeLayer(currentLayer);
                }
                
                // Agregar nueva capa
                currentLayer = layers[layerName];
                currentLayer.addTo(map);
                
                // Actualizar botones
                document.querySelectorAll('.layer-button').forEach(function(btn) {
                    btn.classList.remove('active');
                });
                button.classList.add('active');
            }
            
            // Agregar control de escala
            L.control.scale().addTo(map);
            
            // Mostrar coordenadas al hacer clic
            map.on('click', function(e) {
                console.log('Lat, Lng:', e.latlng.lat, e.latlng.lng);
            });
        </script>
    </body>
    </html>
    """
    return render_template_string(html)

@app.route('/health')
def health():
    """Endpoint para verificar el estado del servidor"""
    return jsonify({
        'status': 'ok',
        'service': 'Google Maps Proxy',
        'endpoints': ['tiles', 'tms', 'wmts'],
        'map_types': list(MAP_TYPES.keys())
    })

if __name__ == '__main__':
    print("=" * 60)
    print("🗺️  Google Maps Proxy Server")
    print("=" * 60)
    print("\nServidor iniciado en: http://localhost:8080")
    print("\nEndpoints disponibles:")
    print("  • http://localhost:8080/ - Página de información")
    print("  • http://localhost:8080/demo - Mapa de demostración")
    print("  • http://localhost:8080/tiles/{type}/{z}/{x}/{y}.png - Tiles XYZ")
    print("  • http://localhost:8080/tms/{type}/{z}/{x}/{y}.png - Tiles TMS")
    print("  • http://localhost:8080/wmts - Servicio WMTS")
    print("\nTipos de mapa: roadmap, satellite, hybrid, terrain")
    print("\nPresiona Ctrl+C para detener el servidor")
    print("=" * 60)
    
    app.run(host='0.0.0.0', port=8080, debug=True, threaded=True)
