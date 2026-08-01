"""
Lecture en un seul passage — la page entière part vers le modèle de vision.

Remplace l'approche cellule-par-cellule (TATR + OCR par case, toujours dans
step3_table_structure.py / step4_ocr_cells.py, conservés réutilisables) :
en recadrant chaque cellule isolément, le modèle de lecture perd le contexte
visuel (alignement, cellules voisines) qui aide à lever l'ambiguïté sur de
l'écriture manuscrite serrée. Un seul appel sur la page complète a accès à
tout ce contexte -- et ne coûte qu'une requête au lieu de N (accessoirement,
ça élimine aussi le rate limiting rencontré avec l'approche par cellule).

Pré-requis :
    pip install mistralai
    export MISTRAL_API_KEY=...
"""
import os
import time
import json
import base64
import random
import numpy as np
import cv2

_MODEL = "mistral-medium-latest"
_PROMPT = """Tu regardes une fiche scannée (formulaire de laboratoire), possiblement partiellement manuscrite. Transcris-la EXACTEMENT, sans rien inventer, corriger ni compléter.

Réponds UNIQUEMENT en JSON strict, de cette forme :
{
  "entete": [{"champ": "...", "valeur": "..."}],
  "tableaux": [
    {"titre": "...", "colonnes": ["...", "..."], "lignes": [["...", "..."], ["...", "..."]]}
  ]
}

Règles :
- "entete" : les champs libres en haut de page (ex : nom du labo, références, dates, opérateur...), dans l'ordre d'apparition. "champ" = le libellé imprimé, "valeur" = ce qui est écrit à côté (imprimé ou manuscrit). Ignore les logos et le texte purement décoratif.
- "tableaux" : une entrée PAR TABLEAU VISUELLEMENT DISTINCT sur la page, dans l'ordre. Une fiche peut avoir PLUSIEURS tableaux séparés (des sections différentes, chacune avec ses propres colonnes) -- ne rate AUCUN d'entre eux, même s'ils ont un format différent du premier. Ne les fusionne jamais en un seul.
- "titre" : le texte qui chapeaute le tableau s'il y en a un (ex. "A-Données pour...", "B-1- Limite de Liquidité"), sinon "".
- "colonnes" : les en-têtes de colonnes de CE tableau tels qu'imprimés, dans l'ordre. "lignes" : une entrée par ligne de CE tableau, dans l'ordre, avec exactement autant de valeurs que de colonnes ("" si une cellule est vide).
- Si un tableau a un en-tête à PLUSIEURS niveaux (une ligne de titres groupés au-dessus d'une ligne de sous-titres, ex. un titre qui chapeaute deux colonnes plus précises en dessous), utilise UNIQUEMENT la ligne d'en-têtes la plus précise (la plus basse, celle juste au-dessus des données) comme "colonnes". Cette ligne de sous-titres ne doit PAS réapparaître comme une ligne de "lignes".

  Exemple concret (2 niveaux d'en-tête au-dessus des données) :
    Ligne imprimée 1 :         AVANT | TAMIS         | POIDS SEC
    Ligne imprimée 2 : EXTRACTION | CODE TAMIS | DIAMETRE | REFUS CUMULE
    Ligne de données  :        1)Tare | | 40 |
  -> "colonnes" DOIT être ["AVANT EXTRACTION", "CODE TAMIS", "DIAMETRE", "REFUS CUMULE"]
     (la ligne 1, groupée, sert seulement à composer les noms si besoin -- ici
     "AVANT EXTRACTION" vient de la ligne 1 seule car rien en dessous ; les
     3 autres viennent de la ligne 2). La ligne 2 ("CODE TAMIS", "DIAMETRE",
     "REFUS CUMULE") ne doit PAS apparaître une deuxième fois dans "lignes".
  -> "lignes" commence directement par ["1)Tare", "", "40", ""].
- Un bloc signature / responsable situé sous ou à côté d'un tableau n'est PAS une ligne de ce tableau : ne l'inclus pas dans "lignes", et n'en fais pas un tableau séparé.
- Recopie les nombres EXACTEMENT comme écrits (virgule ou point selon ce qui est sur le document ; ne convertis rien).
- Si un caractère est vraiment illisible, mets "?" à cet endroit plutôt que de deviner."""


def _is_rate_limited(exc: Exception) -> bool:
    resp = getattr(exc, "raw_response", None)
    return getattr(resp, "status_code", None) == 429


def extract_page(img_bgr: np.ndarray, client=None, max_retries: int = 8) -> dict:
    """Image OpenCV (page entière) -> {"entete": [...], "tableaux": [...]}."""
    if client is None:
        from mistralai.client import Mistral
        client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])

    # JPEG plutôt que PNG : un scan (texture/bruit) compresse très mal en PNG
    # (sans perte) -- certains PDF produisaient une image encodée dépassant
    # la limite de 20 Mo de l'API Mistral. JPEG qualité 90 réduit fortement
    # la taille sans perte visible pour la lecture de texte.
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("encodage image echoue")
    b64 = base64.b64encode(buf.tobytes()).decode()

    delay = 2.0
    resp = None
    for attempt in range(max_retries):
        try:
            resp = client.chat.complete(
                model=_MODEL,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _PROMPT},
                        {"type": "image_url",
                         "image_url": f"data:image/jpeg;base64,{b64}"},
                    ],
                }],
                temperature=0,
                response_format={"type": "json_object"},
            )
            break
        except Exception as e:
            if _is_rate_limited(e) and attempt < max_retries - 1:
                time.sleep(delay + random.uniform(0, 0.5))
                delay = min(delay * 2, 20.0)
                continue
            raise

    data = json.loads(resp.choices[0].message.content)
    data.setdefault("entete", [])
    data.setdefault("tableaux", [])
    return data
