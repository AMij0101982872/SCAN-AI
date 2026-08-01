"""
Étape 1 — PDF scanné -> images.

pdf2image (via poppler) rasterise chaque page du PDF. Chaque page devient une
image OpenCV (BGR), le format attendu par step2 (deskew) et step3.

200 DPI par défaut (au lieu de 300) : reste largement suffisant pour la
lecture par un modèle de vision, et réduit nettement l'empreinte mémoire
(important sur un hébergeur à RAM limitée -- cf. app/pipeline.py).

Pré-requis :
    pip install pdf2image
    poppler-utils installé sur le système (sudo apt-get install poppler-utils)
"""
import numpy as np
import cv2
from pdf2image import convert_from_bytes


def pdf_to_images(pdf_bytes: bytes, dpi: int = 200) -> list[np.ndarray]:
    """PDF (bytes) -> liste d'images OpenCV (BGR), une par page."""
    pages = convert_from_bytes(pdf_bytes, dpi=dpi)
    return [cv2.cvtColor(np.array(p), cv2.COLOR_RGB2BGR) for p in pages]


def load_image(image_path: str) -> np.ndarray:
    """Charge directement une image déjà scannée (pas de PDF) en BGR."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Impossible de lire l'image : {image_path}")
    return img
