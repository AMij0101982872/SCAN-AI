"""
Étape 6 — écriture du fichier Excel (openpyxl).

build_excel() : approche cellule-par-cellule (TATR), une Grid = un onglet.
build_excel_documents() : approche lecture pleine page, utilisée par défaut
-- une page = un onglet (en-tête en haut, tableau en dessous). Dans les deux
cas, les cellules signalées par une alerte (step5) sont surlignées, et un
onglet "Alertes" récapitule pour la relecture métier.
"""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side

from .step5_assemble import Grid, Document

_ALERT_FILL = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
_THIN = Side(style="thin", color="000000")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _bordered_row(ws, values) -> None:
    """Ajoute une ligne avec bordure sur chaque cellule (aspect tableau, pas
    du texte flottant) -- pour se rapprocher visuellement de la fiche source."""
    ws.append(values)
    for cell in ws[ws.max_row]:
        cell.border = _BORDER


def build_excel(grids: list[Grid], out_path: str, alerts: list[dict]) -> None:
    wb = Workbook()
    wb.remove(wb.active)  # feuille par défaut vide, on crée une feuille par bloc

    alert_cells = {(a["bloc_id"], a["row"], a["col"]) for a in alerts}

    for g in grids:
        ws = wb.create_sheet(title=f"Bloc {g.bloc_id + 1}")
        for r, row in enumerate(g.cells):
            for c, val in enumerate(row):
                cell = ws.cell(row=r + 1, column=c + 1, value=val)
                if (g.bloc_id, r, c) in alert_cells:
                    cell.fill = _ALERT_FILL

    if alerts:
        ws = wb.create_sheet(title="Alertes")
        ws.append(["Bloc", "Ligne", "Colonne", "Valeur", "Raison"])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for a in alerts:
            ws.append([a["bloc_id"] + 1, a["row"] + 1, a["col"] + 1,
                      a["valeur"], a["raison"]])

    if not wb.sheetnames:
        wb.create_sheet(title="Vide")

    wb.save(out_path)


def build_excel_documents(docs: list[tuple[Document, list[dict]]], out_path: str) -> None:
    """docs : une entrée (Document, alertes) par page. Une page -> un onglet
    ("Fiche" si une seule page, "Fiche N" sinon). Une page peut contenir
    plusieurs tableaux distincts (doc.tables) : chacun est écrit à la suite
    dans le même onglet, séparé par une ligne vide, avec son titre s'il en a
    un. Les alertes de toutes les pages sont regroupées dans un onglet
    "Alertes" commun (avec le titre du tableau concerné, utile quand une
    page en a plusieurs)."""
    wb = Workbook()
    wb.remove(wb.active)
    bold = Font(bold=True)
    all_alerts = []

    for i, (doc, alerts) in enumerate(docs):
        title = f"Fiche {i + 1}" if len(docs) > 1 else "Fiche"
        ws = wb.create_sheet(title=title)

        for champ, valeur in doc.entete:
            _bordered_row(ws, [champ, valeur])
            ws.cell(row=ws.max_row, column=1).font = bold

        alerts_by_table: dict[int, dict] = {}
        for a in alerts:
            alerts_by_table.setdefault(a["tableau"], {})[(a["ligne"], a["colonne"])] = a

        for ti, table in enumerate(doc.tables):
            ws.append([])  # ligne vide de séparation, sans bordure
            if table.titre:
                ws.append([table.titre])
                ws.cell(row=ws.max_row, column=1).font = bold

            header_row = ws.max_row + 1
            _bordered_row(ws, table.colonnes)
            for cell in ws[header_row]:
                cell.font = bold

            alert_cells = alerts_by_table.get(ti, {})
            for r, row in enumerate(table.lignes):
                _bordered_row(ws, row)
                excel_row = ws.max_row
                for c, col_name in enumerate(table.colonnes):
                    if (r, col_name) in alert_cells:
                        ws.cell(row=excel_row, column=c + 1).fill = _ALERT_FILL

        for col_cells in ws.columns:
            width = max((len(str(c.value)) for c in col_cells if c.value), default=8)
            ws.column_dimensions[col_cells[0].column_letter].width = min(width + 2, 45)

        for a in alerts:
            all_alerts.append({**a, "page": i + 1})

    if all_alerts:
        aws = wb.create_sheet(title="Alertes")
        aws.append(["Page", "Tableau", "Ligne", "Colonne", "Valeur", "Raison"])
        for cell in aws[1]:
            cell.font = bold
        for a in all_alerts:
            aws.append([a["page"], a["titre"] or f'Tableau {a["tableau"] + 1}',
                       a["ligne"] + 1, a["colonne"], a["valeur"], a["raison"]])

    if not wb.sheetnames:
        wb.create_sheet(title="Vide")

    wb.save(out_path)
