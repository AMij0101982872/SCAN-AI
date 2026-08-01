"""
Étape 5 — assemblage + validation.

Deux jeux de fonctions, pour les deux approches du pipeline :

- Grid / build_grids / normalize_value / validate : pour l'approche
  cellule-par-cellule (TATR + OCR, step3/step4). Normalise les valeurs
  (virgule -> point) et assemble le dict {(bloc_id, row, col): texte} en une
  Grid 2D par bloc. Toujours utilisable, mais plus appelée par défaut par
  pipeline.py.
- Document / build_document / validate_document : pour l'approche lecture
  pleine page (step_vision_extract), utilisée par défaut. Pas de
  normalisation virgule/point ici -- le modèle est instruit de recopier les
  valeurs telles qu'écrites sur le document, pour rester fidèle au PDF.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
import re

if TYPE_CHECKING:
    # Import uniquement pour l'annotation de type de build_grids() -- pas au
    # runtime, pour ne pas tirer torch/transformers (dépendances de
    # step3_table_structure) dans le chemin par défaut (step_vision_extract),
    # qui ne les utilise pas.
    from .step3_table_structure import Cell

_NUM_RE = re.compile(r"^-?\d+([.,]\d+)?$")


def normalize_value(text: str | None) -> str | None:
    """Nettoie une valeur OCR : espaces superflus, virgule décimale -> point."""
    if text is None:
        return None
    t = text.strip()
    if not t:
        return None
    if _NUM_RE.match(t):
        t = t.replace(",", ".")
    return t


@dataclass
class Grid:
    bloc_id: int
    n_rows: int
    n_cols: int
    cells: list[list[str | None]]  # cells[row][col]


def build_grids(cells: list[Cell],
                texts: dict[tuple[int, int, int], str | None]) -> list[Grid]:
    """cells (géométrie TATR, step3) + texts (lectures OCR, step4) -> une Grid
    par bloc_id, valeurs normalisées.

    Les dimensions de chaque Grid viennent de `cells` (toutes les cellules
    détectées géométriquement), pas de `texts` (qui ne contient que les
    cellules jugées non vides par step4) : sinon une ligne/colonne entière
    sans encre détectée disparaîtrait silencieusement de la grille au lieu
    d'y rester vide.
    """
    dims: dict[int, tuple[int, int]] = {}
    by_bloc: dict[int, dict[tuple[int, int], str | None]] = {}
    for c in cells:
        n_rows, n_cols = dims.get(c.bloc_id, (0, 0))
        dims[c.bloc_id] = (max(n_rows, c.row + 1), max(n_cols, c.col + 1))
        val = normalize_value(texts.get((c.bloc_id, c.row, c.col)))
        by_bloc.setdefault(c.bloc_id, {})[(c.row, c.col)] = val

    grids = []
    for bloc_id, (n_rows, n_cols) in sorted(dims.items()):
        cellmap = by_bloc[bloc_id]
        grid_cells = [[cellmap.get((r, c)) for c in range(n_cols)] for r in range(n_rows)]
        grids.append(Grid(bloc_id=bloc_id, n_rows=n_rows, n_cols=n_cols, cells=grid_cells))
    return grids


def validate(grids: list[Grid]) -> list[dict]:
    """Repère les cellules à relire manuellement -> liste d'alertes."""
    alerts = []
    for g in grids:
        for r, row in enumerate(g.cells):
            for c, val in enumerate(row):
                if val is None:
                    continue
                if val.startswith("__ERR__"):
                    alerts.append({
                        "bloc_id": g.bloc_id, "row": r, "col": c,
                        "valeur": val, "raison": "échec de lecture OCR",
                    })

        # colonne majoritairement numérique -> une valeur non numérique isolée
        # est probablement une erreur de lecture (manuscrit mal reconnu).
        for c in range(g.n_cols):
            col_vals = [g.cells[r][c] for r in range(g.n_rows)
                       if g.cells[r][c] and not g.cells[r][c].startswith("__ERR__")]
            numeric = [bool(_NUM_RE.match(v)) for v in col_vals]
            if len(col_vals) < 3 or sum(numeric) / len(numeric) < 0.6:
                continue
            for r in range(g.n_rows):
                v = g.cells[r][c]
                if v and not v.startswith("__ERR__") and not _NUM_RE.match(v):
                    alerts.append({
                        "bloc_id": g.bloc_id, "row": r, "col": c,
                        "valeur": v, "raison": "valeur non numérique inattendue",
                    })
    return alerts


# ------------------------------------------------------------------
# Approche lecture pleine page (step_vision_extract) -- utilisée par défaut.
# Une page peut contenir PLUSIEURS tableaux distincts (sections différentes,
# chacune avec ses propres colonnes) -> Document.tables est une liste.
# ------------------------------------------------------------------
@dataclass
class Table:
    titre: str
    colonnes: list[str]
    lignes: list[list[str]]         # lignes[i][j], j aligné sur colonnes


@dataclass
class Document:
    entete: list[tuple[str, str]]   # (champ, valeur)
    tables: list[Table]


def build_document(raw: dict) -> Document:
    """Sortie JSON de step_vision_extract -> Document, dimensions homogènes."""
    entete = [((e.get("champ") or "").strip(), (e.get("valeur") or "").strip())
             for e in raw.get("entete", [])]

    tables = []
    for t in raw.get("tableaux", []):
        titre = (t.get("titre") or "").strip()
        colonnes = [str(c).strip() for c in t.get("colonnes", [])]
        lignes_brutes = [[str(v).strip() if v is not None else "" for v in row]
                        for row in t.get("lignes", [])]

        # Le modèle se trompe parfois sur le nombre de colonnes déclaré
        # (typiquement : en-tête à plusieurs niveaux mal aplati -> il ne
        # renvoie que les titres groupés du haut). Ne JAMAIS tronquer des
        # valeurs réelles pour coller à une largeur de "colonnes" trop
        # étroite -- des mesures perdues silencieusement sont bien pires que
        # des noms de colonnes génériques à corriger à la main.
        largeur = max([len(colonnes)] + [len(r) for r in lignes_brutes], default=0)
        if len(colonnes) < largeur:
            colonnes = colonnes + [f"Colonne {i + 1}" for i in range(len(colonnes), largeur)]
        lignes = [(r + [""] * largeur)[:largeur] for r in lignes_brutes]

        tables.append(Table(titre=titre, colonnes=colonnes, lignes=lignes))

    return Document(entete=entete, tables=tables)


def validate_document(doc: Document) -> list[dict]:
    """Repère les cellules à relire -> liste d'alertes
    {tableau, titre, ligne, colonne, valeur, raison}."""
    alerts = []
    for ti, table in enumerate(doc.tables):
        if any(c.startswith("Colonne ") for c in table.colonnes):
            alerts.append({
                "tableau": ti, "titre": table.titre, "ligne": 0, "colonne": "",
                "valeur": ", ".join(table.colonnes),
                "raison": "en-têtes de colonnes probablement mal reconnus (tableau à vérifier en entier)",
            })

        for r, row in enumerate(table.lignes):
            for c, val in enumerate(row):
                if val == "?":
                    alerts.append({
                        "tableau": ti, "titre": table.titre, "ligne": r,
                        "colonne": table.colonnes[c] if c < len(table.colonnes) else c,
                        "valeur": val, "raison": "caractère illisible signalé par le modèle",
                    })

        # colonne majoritairement numérique -> une valeur non numérique isolée
        # est probablement une erreur de lecture (manuscrit mal reconnu).
        for c, col_name in enumerate(table.colonnes):
            col_vals = [row[c] for row in table.lignes if c < len(row) and row[c] not in ("", "?")]
            numeric = [bool(_NUM_RE.match(v)) for v in col_vals]
            if len(col_vals) < 3 or sum(numeric) / len(numeric) < 0.6:
                continue
            for r, row in enumerate(table.lignes):
                v = row[c] if c < len(row) else ""
                if v and v != "?" and not _NUM_RE.match(v):
                    alerts.append({
                        "tableau": ti, "titre": table.titre, "ligne": r,
                        "colonne": col_name,
                        "valeur": v, "raison": "valeur non numérique inattendue",
                    })
    return alerts
