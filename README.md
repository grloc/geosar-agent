# GeoSAR Agent

Agent local connecte au cloud: carte satellite, topographie, radar NISAR / Sentinel-1 / ALOS sur le meme point GPS, analyse croisee par IA, bascule automatique entre modeles.

Le cloud reflechit, l'embarque reagit, l'humain decide.

## Lancer en local
```
pip install -r requirements.txt
set GMI_MAAS_API_KEY=votre_cle
python -m interfaces.web_ui
```
Puis http://127.0.0.1:8080

## Image publique
```
docker build -t VOTRE_COMPTE/geosar-agent:1.0.0 .
docker push VOTRE_COMPTE/geosar-agent:1.0.0
```
URL a coller dans le formulaire: docker.io/VOTRE_COMPTE/geosar-agent:1.0.0
Port: 8080. Cle lue depuis GMI_MAAS_API_KEY, jamais dans l'image.

## Securite
Ne jamais publier .env, .env.txt, dataset_or, coordonnees privees ni cle API.
