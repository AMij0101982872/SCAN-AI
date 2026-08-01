"""
Étape 4 — Lecture du contenu de chaque cellule (Mistral, vision chat).

Principe : TATR a isolé chaque cellule. On recadre l'image de la cellule et on
la fait lire. Lire une case déjà isolée est la tâche FACILE — c'est là que
l'OCR/vision réussit, contrairement à "lis tout le tableau d'un coup".

Note : on utilise le endpoint chat (vision) plutôt que /ocr. L'endpoint /ocr
est conçu pour des pages entières ; sur un recadrage minuscule (une seule
cellule), il a tendance à halluciner du contenu de document sans rapport
(observé en test : contenu inventé n'ayant aucun lien avec la fiche scannée)
plutôt que de reconnaître que la case est vide/ambiguë. Un prompt de chat
contraint ("transcris exactement, sinon réponds '?'") est beaucoup plus fiable
sur ce cas d'usage.

read_cell() est isolée : tu peux la remplacer par n'importe quel moteur
(autre OCR, autre modèle vision) sans toucher au reste du pipeline.

Pré-requis :
    pip install mistralai
    export MISTRAL_API_KEY=...

Astuce coût/latence : on ne lit QUE les cellules non vides (filtre par densité
de pixels d'encre) et on parallélise modérément avec retry sur rate limit
(429) — les comptes Mistral standards ne supportent pas une concurrence trop
élevée.
"""
import os
import time
import base64
import random
import concurrent.futures as cf
import numpy as np
import cv2

from .step3_table_structure import Cell

_MODEL = "mistral-small-latest"
_PROMPT = (
    "Cette image est UNE SEULE cellule d'un tableau scanné. Transcris "
    "EXACTEMENT ce qui y est écrit (chiffres, texte manuscrit ou imprimé), "
    "sans rien ajouter ni interpréter. Si la cellule est vide ou illisible, "
    "réponds uniquement par '?'."
)


# --- filtre "cellule vide" : évite un appel API pour une case blanche ---
def _has_ink(cell_img: np.ndarray, min_ratio: float = 0.01) -> bool:
    gray = cv2.cvtColor(cell_img, cv2.COLOR_BGR2GRAY)
    bw = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                               cv2.THRESH_BINARY, 15, -2)
    return (bw > 0).mean() > min_ratio


def _crop(img_bgr: np.ndarray, c: Cell, pad: int = 3) -> np.ndarray:
    H, W = img_bgr.shape[:2]
    x0 = max(0, c.x - pad); y0 = max(0, c.y - pad)
    x1 = min(W, c.x + c.w + pad); y1 = min(H, c.y + c.h + pad)
    return img_bgr[y0:y1, x0:x1]


def _is_rate_limited(exc: Exception) -> bool:
    resp = getattr(exc, "raw_response", None)
    return getattr(resp, "status_code", None) == 429


# ------------------------------------------------------------------
# Moteur de lecture — remplaçable. Ici : Mistral (chat vision).
# ------------------------------------------------------------------
def read_cell(cell_img: np.ndarray, client, max_retries: int = 8) -> str | None:
    """Lit le texte d'une image de cellule. Retourne None si vide/illisible."""
    ok, buf = cv2.imencode(".png", cell_img)
    if not ok:
        return None
    b64 = base64.b64encode(buf.tobytes()).decode()

    delay = 2.0
    for attempt in range(max_retries):
        try:
            resp = client.chat.complete(
                model=_MODEL,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _PROMPT},
                        {"type": "image_url",
                         "image_url": f"data:image/png;base64,{b64}"},
                    ],
                }],
                temperature=0,
            )
            break
        except Exception as e:
            if _is_rate_limited(e) and attempt < max_retries - 1:
                time.sleep(delay + random.uniform(0, 0.5))
                delay = min(delay * 2, 20.0)
                continue
            raise

    text = (resp.choices[0].message.content or "").strip()
    if not text or text == "?":
        return None
    return text


def read_cells_mistral(img_bgr: np.ndarray, cells: list[Cell],
                       max_workers: int = 1) -> dict[tuple[int, int, int], str | None]:
    """
    Retourne {(bloc_id, row, col): texte|None} pour toutes les cellules non vides.
    """
    from mistralai.client import Mistral
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])

    todo = []
    for c in cells:
        crop = _crop(img_bgr, c)
        if crop.size and _has_ink(crop):
            todo.append((c, crop))

    out: dict[tuple[int, int, int], str | None] = {}

    def _work(item):
        c, crop = item
        try:
            return (c.bloc_id, c.row, c.col), read_cell(crop, client)
        except Exception as e:               # une cellule en échec ne casse pas tout
            return (c.bloc_id, c.row, c.col), f"__ERR__:{e}"

    with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for key, val in ex.map(_work, todo):
            out[key] = val
    return out
