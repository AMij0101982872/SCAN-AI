"""
Étape 3 — Table Transformer (TATR) : reconnaissance de la STRUCTURE.

TATR (microsoft/table-transformer-structure-recognition) détecte, dans une
image de tableau, les lignes, les colonnes et donc les cellules par leurs
coordonnées. C'est cette étape géométrique qui résout ton problème :
- les deux blocs sont détectés séparément (chacun avec ses colonnes/lignes)
- chaque valeur reçoit une position (ligne, colonne) certaine, pas devinée.

Pré-requis :
    pip install torch transformers timm pillow

Note : au 1er lancement, les poids se téléchargent depuis Hugging Face.
Prévois un accès réseau à huggingface.co (ou pré-télécharge les poids).
"""
from dataclasses import dataclass
import numpy as np
from PIL import Image
import torch
from transformers import (AutoImageProcessor,
                          TableTransformerForObjectDetection)

_MODEL_DET = "microsoft/table-transformer-detection"            # trouve les tableaux
_MODEL_STR = "microsoft/table-transformer-structure-recognition"  # lignes/colonnes


@dataclass
class Cell:
    bloc_id: int
    row: int
    col: int
    x: int
    y: int
    w: int
    h: int


def _nms_1d(objs: list[dict], lo_idx: int, hi_idx: int,
           iou_thr: float = 0.3) -> list[list[float]]:
    """Supprime les détections TATR redondantes pour une même ligne/colonne.

    objs : sortie de _detect() (chaque élément a "box" et "score"). lo_idx/
    hi_idx désignent les coordonnées de box qui définissent l'intervalle 1D à
    comparer (1,3 -> étendue verticale d'une ligne ; 0,2 -> étendue
    horizontale d'une colonne). Garde la détection la plus confiante de
    chaque groupe qui se chevauche fortement, écarte les autres.
    """
    kept: list[list[float]] = []
    for o in sorted(objs, key=lambda o: -o["score"]):
        lo, hi = o["box"][lo_idx], o["box"][hi_idx]
        if hi <= lo:
            continue
        if any(min(hi, kb[hi_idx]) - max(lo, kb[lo_idx])
              > iou_thr * (max(hi, kb[hi_idx]) - min(lo, kb[lo_idx]))
              for kb in kept):
            continue
        kept.append(o["box"])
    return kept


def _pad_trailing_row(rows: list[list[float]], crop_h: int) -> list[list[float]]:
    """TATR rate parfois la toute dernière ligne d'un tableau, trop proche du
    bord bas de la zone détectée, sans baisse de score qu'un seuil pourrait
    rattraper (observé : la ligne manque même à thr très bas). S'il reste un
    espace significatif (> la moitié d'une hauteur de ligne médiane) sous la
    dernière ligne détectée, on ajoute une ligne synthétique pour le couvrir
    plutôt que de perdre silencieusement son contenu.
    """
    if not rows:
        return rows
    heights = sorted(r[3] - r[1] for r in rows)
    med_h = heights[len(heights) // 2]
    last_bottom = max(r[3] for r in rows)
    leftover = crop_h - last_bottom
    if leftover > med_h * 0.5:
        x0 = min(r[0] for r in rows)
        x1 = max(r[2] for r in rows)
        rows = rows + [[x0, last_bottom, x1, float(crop_h)]]
    return rows


class TableStructure:
    def __init__(self, device: str | None = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.proc_det = AutoImageProcessor.from_pretrained(_MODEL_DET)
        self.det = TableTransformerForObjectDetection.from_pretrained(
            _MODEL_DET).to(self.device).eval()
        self.proc_str = AutoImageProcessor.from_pretrained(_MODEL_STR)
        self.str = TableTransformerForObjectDetection.from_pretrained(
            _MODEL_STR).to(self.device).eval()

    # ---- 1. trouver les tableaux (blocs) sur la page ----
    def find_tables(self, pil: Image.Image, thr: float = 0.6):
        boxes = self._detect(self.det, self.proc_det, pil, thr)
        # ne garde que les boîtes étiquetées "table"
        tables = [b["box"] for b in boxes if "table" in b["label"]]
        return tables or [(0, 0, pil.width, pil.height)]  # secours : page entière

    # ---- 2. pour un bloc, extraire lignes + colonnes -> cellules ----
    def cells_of_table(self, pil: Image.Image, table_box, bloc_id: int,
                       thr: float = 0.5) -> list[Cell]:
        x0, y0, x1, y1 = map(int, table_box)
        crop = pil.crop((x0, y0, x1, y1))
        objs = self._detect(self.str, self.proc_str, crop, thr)

        # Labels exacts uniquement : TATR distingue "table row"/"table column"
        # (vraies lignes/colonnes) de "table row header"/"table column header"
        # (bandeaux d'en-tête, qui s'étendent sur toute la largeur/hauteur).
        # Un simple "in" sur le label capturerait aussi ces bandeaux comme si
        # c'étaient des lignes/colonnes de données.
        # NMS en plus : TATR renvoie parfois deux détections quasi identiques
        # pour la même ligne/colonne réelle -> on ne garde que la plus fiable.
        row_boxes = _nms_1d([o for o in objs if o["label"] == "table row"], 1, 3)
        col_boxes = _nms_1d([o for o in objs if o["label"] == "table column"], 0, 2)
        row_boxes = _pad_trailing_row(row_boxes, crop.height)
        rows = sorted(row_boxes, key=lambda b: b[1])
        cols = sorted(col_boxes, key=lambda b: b[0])
        cells = []
        for r, rb in enumerate(rows):
            for c, cb in enumerate(cols):
                cx0 = int(cb[0]); cx1 = int(cb[2])
                cy0 = int(rb[1]); cy1 = int(rb[3])
                cells.append(Cell(
                    bloc_id=bloc_id, row=r, col=c,
                    x=x0 + cx0, y=y0 + cy0,
                    w=cx1 - cx0, h=cy1 - cy0))
        return cells

    # ---- utilitaire commun ----
    def _detect(self, model, proc, pil, thr):
        inputs = proc(images=pil, return_tensors="pt").to(self.device)
        with torch.no_grad():
            out = model(**inputs)
        size = torch.tensor([[pil.height, pil.width]]).to(self.device)
        res = proc.post_process_object_detection(
            out, threshold=thr, target_sizes=size)[0]
        results = []
        for score, label, box in zip(res["scores"], res["labels"], res["boxes"]):
            results.append({
                "label": model.config.id2label[int(label)],
                "score": float(score),
                "box": [float(v) for v in box.tolist()],
            })
        return results


def extract_structure(img_bgr: np.ndarray) -> list[Cell]:
    """Point d'entrée : image OpenCV -> liste de cellules (tous blocs)."""
    pil = Image.fromarray(img_bgr[:, :, ::-1])  # BGR -> RGB
    ts = TableStructure()
    all_cells: list[Cell] = []
    for bloc_id, tbox in enumerate(ts.find_tables(pil)):
        all_cells.extend(ts.cells_of_table(pil, tbox, bloc_id))
    return all_cells
