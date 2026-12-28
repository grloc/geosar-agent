import os
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from agent_core import GMIAgent
from tools.image_collector import (
    rechercher_images_web,
    sauvegarder_image_gps,
    extraire_gps_lien_maps,
    analyser_image_vision_gmi, analyser_image_base64,
    exporter_kml,
    rechercher_radar_sar, marquer_cible_gps, croiser_satellite_sar_vision,
)

agent = GMIAgent()
HTML_PATH = os.path.join(os.path.dirname(__file__), "index.html")

class WebHandler(BaseHTTPRequestHandler):
    def _send_json(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def do_GET(self):
        if self.path in ("/health","/healthz"):
            self._send_json({"status":"ok","agent":"geosar-agent-v1"})
        elif self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with open(HTML_PATH, "rb") as f:
                self.wfile.write(f.read())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path == "/api/chat":
            try:
                reply = agent.ask(body["prompt"])
            except Exception as e:
                reply = f"Erreur GMI Cloud : {str(e)}"
            self._send_json({"reply": reply})

        elif self.path == "/api/search_images":
            try:
                imgs = rechercher_images_web(body["query"], max_results=12)
                self._send_json(imgs)
            except Exception as e:
                print("Erreur DDGS :", e)
                self._send_json([])

        elif self.path == "/api/search_sar":
            imgs = rechercher_radar_sar(
                float(body["lat"]), float(body["lon"]), body.get("capteur", "ALOS")
            )
            self._send_json(imgs)

        elif self.path == "/api/save_image":
            status = sauvegarder_image_gps(
                body["url"], body["query"], body.get("lat"), body.get("lon")
            )
            self._send_json({"status": status})

        elif self.path == "/api/resolve_maps":
            self._send_json(extraire_gps_lien_maps(body["url"]))

        elif self.path == "/api/vision_image":
            analyse = analyser_image_vision_gmi(body["url"], body.get("contexte", ""))
            self._send_json({"analyse": analyse})

        elif self.path == "/api/vision_upload":
            analyse = analyser_image_base64(body.get("image", ""), body.get("contexte", ""), body.get("nom", ""))
            self._send_json({"analyse": analyse})

        elif self.path == "/api/export_kml":
            status = exporter_kml()
            self._send_json({"status": status})

        elif self.path == "/api/mark_target":
            self._send_json({"status": marquer_cible_gps(body.get("nom",""), body.get("note",""), float(body["lat"]), float(body["lon"]), body.get("sar_ref",""))})
        elif self.path == "/api/cross_vision":
            self._send_json({"analyse": croiser_satellite_sar_vision(float(body["lat"]), float(body["lon"]), int(body.get("zoom",14)), body.get("sar_url",""), body.get("sar_title",""))})

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", 8080))), WebHandler)
    print("Interface multi-tâches active sur http://127.0.0.1:8080")
    server.serve_forever()
