import os
from openai import OpenAI

DEFAULT_URL = "https://" + "api." + "gmi-serving.com" + "/v1"

class GMIAgent:
    """Agent chat: bascule automatique entre modeles si pas de reponse."""
    def __init__(self):
        self.key = os.getenv("GMI_MAAS_API_KEY") or os.getenv("GMI_API_KEY")
        self.base_url = os.getenv("GMI_BASE_URL", DEFAULT_URL)
        models = os.getenv("GMI_MODELS") or os.getenv("GMI_MODEL") or "deepseek-ai/deepseek-v4-flash-vision-exp"
        self.models = [m.strip() for m in models.split(",") if m.strip()]

    def ask(self, prompt):
        if not self.key:
            return "Cle API absente: definir GMI_MAAS_API_KEY dans l'environnement."
        client = OpenAI(api_key=self.key, base_url=self.base_url, timeout=60, max_retries=0)
        last = None
        for model in self.models:
            try:
                r = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Tu es GeoSAR Agent, assistant terrain: satellite, topographie, radar SAR, embarque, geofencing, drone, lidar. Reponds en francais, concret, sans inventer de coordonnees."},
                        {"role": "user", "content": prompt},
                    ],
                )
                txt = r.choices[0].message.content
                if txt:
                    return txt
            except Exception as e:
                last = e
                continue
        return f"Aucun modele n'a repondu. Derniere erreur: {last}"
