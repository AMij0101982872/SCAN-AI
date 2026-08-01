"""
Étape 2 — OpenCV : redressement (deskew) + débruitage (clean).

Ces deux traitements améliorent la détection TATR (step3) et la lecture OCR
(step4) sans jamais modifier la structure du tableau.
"""
import numpy as np
import cv2


def deskew(img_bgr: np.ndarray) -> np.ndarray:
    """Redresse une image scannée légèrement penchée (angle via minAreaRect)."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    bw = cv2.threshold(~gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(bw > 0))
    if coords.size == 0:
        return img_bgr

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.1:
        return img_bgr

    h, w = img_bgr.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img_bgr, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def clean(img_bgr: np.ndarray) -> np.ndarray:
    """Débruite l'image (grain de scan) sans toucher aux traits du tableau."""
    return cv2.fastNlMeansDenoisingColored(
        img_bgr, None, h=7, hColor=7, templateWindowSize=7, searchWindowSize=21)
