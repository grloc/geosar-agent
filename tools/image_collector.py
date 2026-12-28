import os
import re
import json
import time
import base64
import requests
from openai import OpenAI
from dotenv import load_dotenv
from ddgs import DDGS

load_dotenv()

SAVE_DIR = "dataset_or"
META_FILE = os.path.join(SAVE_DIR, "metadata.json")
os.makedirs(SAVE_DIR, exist_ok=True)

DEFAULT_URL = "https://" + "api." + "gmi-serving.com" + "/v1"

def _lire_meta() -> list:
    if not os.path.exists(META_FILE):
        return []
    try:
        with open(META_FILE, "r", encoding="utf-8-sig") as f:
            contenu = f.read().strip()
            return json.loads(contenu) if contenu else []
    except Exception:
        return []

def rechercher_images_web(requete: str, max_results: int = 12) -> list:
    resultats = []
    with DDGS() as ddgs:
        for r in ddgs.images(requete, max_results=max_results):
            resultats.append({
                "title": r.get("title", "Sans titre"),
                "image": r.get("image"),
                "thumbnail": r.get("thumbnail"),
                "source": r.get("url")
            })
    return resultats

def sauvegarder_image_gps(url: str, requete: str, lat: float = None, lon: float = None) -> str:
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()

        nom_fichier = f"gisement_{int(time.time() * 1000)}.jpg"
        chemin = os.path.join(SAVE_DIR, nom_fichier)
        with open(chemin, "wb") as f:
            f.write(r.content)

        meta = _lire_meta()
        meta.append({
            "fichier": nom_fichier,
            "requete": requete,
            "lat": lat,
            "lon": lon,
            "url_source": url,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        })

        with open(META_FILE, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        gps_info = f" (GPS: {lat}, {lon})" if lat and lon else ""
        return f"Image sauvegardÃ©e : {nom_fichier}{gps_info}"
    except Exception as e:
        return f"Erreur : {str(e)}"

def analyser_image_vision_gmi(url_image: str, contexte: str = "") -> str:
    try:
        r = requests.get(url_image, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        b64_img = base64.b64encode(r.content).decode("utf-8")
        mime = r.headers.get("Content-Type", "image/jpeg")
        if not mime.startswith("image/"):
            mime = "image/jpeg"

        client = OpenAI(
            api_key=(os.getenv("GMI_MAAS_API_KEY") or os.getenv("GMI_API_KEY")),
            base_url=os.getenv("GMI_BASE_URL", DEFAULT_URL)
        )

        prompt = (
            "Tu es un gÃ©ologue minier expert. Analyse cette image de roche, d'affleurement ou de radar SAR : "
            "1) Identifie les structures, linÃ©aments, minÃ©raux ou textures visibles (quartz, oxydes de fer/gossan, palÃ©o-chenaux, failles). "
            "2) Ã‰value l'intÃ©rÃªt gÃ©ologique pour la prospection aurifÃ¨re. "
            f"Contexte supplÃ©mentaire : {contexte}"
        )

        resp = client.chat.completions.create(
            model="deepseek-ai/deepseek-v4-flash-vision-exp",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_img}"}}
                    ]
                }
            ],
            temperature=0.2
        )
        return resp.choices[0].message.content
    except Exception as e:
        return f"Erreur d'analyse Vision GMI : {str(e)}"

def exporter_kml() -> str:
    meta = _lire_meta()
    if not meta:
        return "Aucune image enregistrÃ©e dans dataset_or/metadata.json."

    placemarks = []
    for item in meta:
        lat = item.get("lat")
        lon = item.get("lon")
        if lat is None or lon is None:
            continue
        nom = item.get("fichier", "Point")
        desc = f"Requete: {item.get('requete', '')} | Date: {item.get('timestamp', '')}"
        placemarks.append(f"""    <Placemark>
      <name>{nom}</name>
      <description>{desc}</description>
      <Point><coordinates>{lon},{lat},0</coordinates></Point>
    </Placemark>""")

    kml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>Prospection Aurifere - Agent GMI</name>
{chr(10).join(placemarks)}
  </Document>
</kml>"""

    kml_path = os.path.join(SAVE_DIR, "prospection_or.kml")
    with open(kml_path, "w", encoding="utf-8") as f:
        f.write(kml_content)
    return f"Export KML rÃ©ussi : {kml_path} ({len(placemarks)} points GPS)"

def extraire_gps_lien_maps(lien: str) -> dict:
    try:
        r = requests.get(lien.strip(), headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True, timeout=10)
        url_finale = r.url
        match = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", url_finale)
        if not match:
            match = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", url_finale)
        if match:
            return {"ok": True, "lat": float(match.group(1)), "lon": float(match.group(2)), "url": url_finale}
        return {"ok": False, "erreur": "CoordonnÃ©es introuvables dans l'URL rÃ©solue.", "url": url_finale}
    except Exception as e:
        return {"ok": False, "erreur": str(e)}

def rechercher_radar_sar(lat: float, lon: float, capteur: str = "ALOS", max_results: int = 10) -> list:
    """Catalogue radar : aperçus SAR intersectant le point GPS du centre de la carte."""
    cap = capteur.upper()
    base_asf = "https://" + "api.daac.asf." + "alaska.edu" + "/services/search/param"

    def interroger(params):
        r = requests.get(base_asf, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
        r.raise_for_status()
        data = r.json()
        return data[0] if isinstance(data, list) and len(data) > 0 else []

    def extraire(scenes):
        resultats = []
        for sc in sorted(scenes, key=lambda x: str(x.get("startTime") or ""), reverse=True):
            browse = sc.get("browse")
            img_url = ""
            if isinstance(browse, list):
                for b in browse:
                    if isinstance(b, str) and b.startswith("http"):
                        img_url = b
                        break
            elif isinstance(browse, str) and browse.startswith("http"):
                img_url = browse
            if not img_url:
                continue
            label = sc.get("platform") or cap
            date_acq = str(sc.get("startTime") or "")[:10]
            niveau = sc.get("processingLevel") or ""
            resultats.append({
                "title": f"[{label} {niveau}] {sc.get('granuleName') or 'Scene SAR'} ({date_acq})",
                "image": img_url,
                "thumbnail": img_url,
                "source": sc.get("downloadUrl") or img_url,
            })
            if len(resultats) >= max_results:
                break
        return resultats

    try:
        params = {
            "intersectsWith": f"POINT({lon} {lat})",
            "maxResults": 50 if cap == "NISAR" else max_results,
            "output": "json",
        }
        if cap == "NISAR":
            # GCOV = produit geocode, celui qui porte un apercu image
            params["dataset"] = "NISAR"
            params["processingLevel"] = "GCOV"
            resultats = extraire(interroger(params))
            if not resultats:
                del params["processingLevel"]
                resultats = extraire(interroger(params))
            return resultats
        elif cap == "ALOS":
            params["platform"] = "ALOS"
        else:
            params["platform"] = "Sentinel-1A,Sentinel-1B,Sentinel-1C"
        return extraire(interroger(params))
    except Exception as e:
        print("Erreur catalogue SAR :", e)
        return []


import math

def marquer_cible_gps(nom, note, lat, lon, sar_ref=""):

    meta = _lire_meta()

    c = nom.strip() or f"Cible_{int(time.time())}"

    meta.append({"type": "cible_gps", "fichier": c, "requete": note.strip(), "sar_ref": sar_ref, "lat": float(lat), "lon": float(lon), "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")})

    with open(META_FILE, "w", encoding="utf-8") as f:

        json.dump(meta, f, indent=2, ensure_ascii=False)

    return f"Cible enregistree : {c} ({lat}, {lon})"



def croiser_satellite_sar_vision(lat, lon, zoom=14, sar_url="", sar_title=""):

    try:

        z = max(10, min(16, int(zoom)))

        n = 2.0 ** z

        tx = int((float(lon) + 180.0) / 360.0 * n)

        ty = int((1.0 - math.asinh(math.tan(math.radians(float(lat)))) / math.pi) / 2.0 * n)

        sat_url = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/" + f"{z}/{ty}/{tx}"

        hill_url = "https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/MapServer/tile/" + f"{z}/{ty}/{tx}"
        r_sat = requests.get(sat_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)

        b64_sat = base64.b64encode(r_sat.content).decode("utf-8")

        prompt = (

            f"Tu es un geologue minier expert. Analyse cette zone GPS : {lat}, {lon} (zoom {z}). "

            f"Image 1 : Satellite optique. Image 2 : Ombrage du relief (topographie, failles et lineaments). {'Image 2 : Radar SAR (' + sar_title + '). ' if sar_url else ''}"

            "1) Compare optique et SAR pour eliminer les faux positifs urbains ou agricoles. "

            "2) Identifie lineaments, cretes silicifiees, chapeaux de fer ou paleo-chenaux. "

            "3) Detaille obligatoirement les 'Limites et verifications indispensables' : "

            "- Croisement Sentinel-2 / ASTER / Landsat (alterations hydroxylees, oxydes de fer/gossan, quartx). "

            "- Magnetisme aeroporte et radiometrie (intrusions, failles, alterations potassiques). "

            "- Interferogrammes InSAR / coherence temporelle (paleo-chenaux et fractures). "

            "- Confirmation par prospection terrain, radar de sol (GPR), echantillonnage geochimique (stream sediments, sols, roches) et tranchees."

        )

        blocks = [{"type": "text", "text": prompt}, {"text": "", "type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_sat}"}}]

        try:
            r_hill = requests.get(hill_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if r_hill.status_code == 200:
                blocks.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(r_hill.content).decode('utf-8')}"}})
        except Exception:
            pass
        if sar_url:

            r_rs = requests.get(sar_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)

            if r_rs.status_code == 200:

                blocks.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(r_rs.content).decode('utf-8')}"}})

        client = OpenAI(api_key=(os.getenv("GMI_MAAS_API_KEY") or os.getenv("GMI_API_KEY")), base_url=os.getenv("GMI_BASE_URL", DEFAULT_URL))

        resp = client.chat.completions.create(model="deepseek-ai/deepseek-v4-flash-vision-exp", messages=[{"role": "user", "content": blocks}], temperature=0.2)

        return resp.choices[0].message.content

    except Exception as e:

        return f"Erreur croisement Vision GMI ! {e}"
def recuperer_topographie_zone(lat, lon, zoom=12):
    """Image ombrage relief de la tuile zoomee + altitudes d une grille 9x9 autour du centre.
    Altitudes : modele numerique de terrain 90 m, sans cle API."""
    lat = float(lat); lon = float(lon)
    z = max(5, min(15, int(zoom)))
    n = 2.0 ** z
    tx = int((lon + 180.0) / 360.0 * n)
    ty = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    base = "https://server.arcgisonline.com/ArcGIS/rest/services/"
    resultat = {
        "ok": True, "zoom": z, "lat": lat, "lon": lon,
        "hillshade_url": base + f"Elevation/World_Hillshade/MapServer/tile/{z}/{ty}/{tx}",
        "topo_url": base + f"World_Topo_Map/MapServer/tile/{z}/{ty}/{tx}",
        "altitude_centre": None, "erreur_altitude": "",
    }
    try:
        span_lon = 360.0 / n
        span_lat = span_lon * max(0.2, math.cos(math.radians(lat)))
        lats, lons = [], []
        for i in range(9):
            for j in range(9):
                lats.append(round(lat + span_lat * (0.5 - i / 8), 6))
                lons.append(round(lon + span_lon * (j / 8 - 0.5), 6))
        r = requests.get("https://api.open-meteo.com/v1/elevation",
                         params={"latitude": ",".join(map(str, lats)),
                                 "longitude": ",".join(map(str, lons))},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        alt = [float(a) for a in r.json().get("elevation", []) if a is not None]
        if alt:
            resultat.update({
                "altitude_centre": round(alt[len(alt) // 2], 1),
                "altitude_min": round(min(alt), 1),
                "altitude_max": round(max(alt), 1),
                "altitude_moyenne": round(sum(alt) / len(alt), 1),
                "denivele": round(max(alt) - min(alt), 1),
                "points": len(alt),
                "largeur_km": round(span_lon * 111.32 * max(0.2, math.cos(math.radians(lat))), 2),
                "grille_altitudes": alt,
            })
    except Exception as e:
        resultat["erreur_altitude"] = str(e)
    return resultat


def analyser_image_base64(data_url: str, contexte: str = "", nom: str = "") -> str:
    """Analyse une image envoyee depuis le dashboard (data URL base64)."""
    try:
        if not data_url.startswith("data:image/") or ";base64," not in data_url:
            return "Erreur : fichier image non reconnu."
        if len(data_url) > 12_000_000:
            return "Erreur : image trop lourde, maximum environ 8 Mo."
        client = OpenAI(api_key=(os.getenv("GMI_MAAS_API_KEY") or os.getenv("GMI_API_KEY")), base_url=os.getenv("GMI_BASE_URL", DEFAULT_URL), timeout=120, max_retries=2)
        prompt = (
            "Analyse cette image en detail et en francais. "
            "Si c'est un schema electronique ou technique : lis les composants, les valeurs, les connexions et explique le fonctionnement, puis signale les points a verifier. "
            "Si c'est une roche, un affleurement, une carte ou une image satellite/SAR : decris structures, textures, lineaments et interet geologique. "
            "Si c'est un document photographie : transcris le texte lisible puis resume. "
            "Termine par : Limites et verifications indispensables. "
            f"Fichier : {nom}. Contexte : {contexte}"
        )
        resp = client.chat.completions.create(
            model=os.getenv("GMI_VISION_MODEL", "deepseek-ai/deepseek-v4-flash-vision-exp"),
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]}],
            temperature=0.2,
        )
        return resp.choices[0].message.content
    except Exception as e:
        return f"Erreur d'analyse Vision GMI : {str(e)}"
