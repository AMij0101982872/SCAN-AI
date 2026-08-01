"""
Orchestration du pipeline complet.

  PDF scanné
    -> step1  images 200 DPI
    -> step2  OpenCV (deskew)
    -> vision un seul appel Mistral (vision) par page : en-tête + tableaux
    -> step5  assemblage + validation
    -> step6  Excel

Pourquoi une lecture pleine page plutôt que TATR + OCR cellule par cellule
(toujours dans step3_table_structure.py / step4_ocr_cells.py, conservés
réutilisables -- par ex. pour vérifier/repositionner la structure lue) :
en isolant chaque cellule, le modèle de lecture perd le contexte visuel
(alignement, cellules voisines) qui aide à lever l'ambiguïté sur de
l'écriture manuscrite serrée. En pratique, un seul passage pleine page lit
plus fidèlement ce type de fiche, et ne fait qu'un appel API par page.

Note mémoire (hébergeur à 512 Mo de RAM -> OOM en prod, cf. historique git) :
- clean() (débruitage OpenCV, toujours dans step2_preprocess.py) n'est plus
  appelé ici -- cv2.fastNlMeansDenoisingColored() est gourmand en mémoire et
  son apport n'est pas net avec la lecture vision pleine page, qui gère bien
  un bruit léger toute seule. deskew() (redressement) suffit.
- DPI par défaut baissé de 300 à 200 : une image ~44% plus petite en pixels,
  donc en mémoire, à chaque étape (numpy, PNG, base64 envoyé à Mistral).
  200 DPI reste largement suffisant pour la lecture de texte imprimé/
  manuscrit par un modèle de vision (contrairement à un OCR géométrique fin
  cellule par cellule, qui bénéficierait plus d'une haute résolution).
"""
from .step1_pdf_to_images import pdf_to_images, load_image
from .step2_preprocess import deskew
from .step_vision_extract import extract_page
from .step5_assemble import build_document, validate_document
from .step6_build_excel import build_excel_documents


def run(pdf_bytes=None, image_path=None, out_path="sortie.xlsx", dpi=200):
    # 1. entrée -> images
    if image_path:
        images = [load_image(image_path)]
    else:
        images = pdf_to_images(pdf_bytes=pdf_bytes, dpi=dpi)

    docs = []
    for img in images:
        img = deskew(img)                    # 2. OpenCV
        raw = extract_page(img)              # 3. lecture vision pleine page
        doc = build_document(raw)            # 4a. assemblage
        alerts = validate_document(doc)      # 4b. validation
        docs.append((doc, alerts))

    build_excel_documents(docs, out_path)    # 5. Excel
    return {"out_path": out_path, "n_pages": len(docs),
            "alertes": sum(len(a) for _, a in docs)}
