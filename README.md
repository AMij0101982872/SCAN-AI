# LBTP — Extraction PDF scanné → Excel

Pipeline : **OpenCV → Mistral (vision, lecture pleine page) → OpenPyXL**, avec
une petite interface web pour tester sans ligne de commande.

    PDF scanné
      → step1  images 300 DPI (pdf2image + poppler)
      → step2  OpenCV : deskew (redressement) + clean (débruitage)
      → vision un seul appel Mistral (vision) par page : en-tête + tableau
      → step5  assemblage + validation
      → step6  Excel (un onglet par page, bordures, alertes surlignées)

## Pourquoi une lecture pleine page (et pas cellule par cellule)

Une première version de ce pipeline utilisait TATR (Table Transformer) pour
détecter géométriquement les lignes/colonnes, puis lisait chaque cellule
séparément par OCR. En pratique, sur des fiches manuscrites, ça posait deux
problèmes :
- en isolant une cellule minuscule, le modèle de lecture perd le contexte
  visuel (alignement, cellules voisines) qui aide à lever l'ambiguïté sur de
  l'écriture manuscrite serrée → plus d'erreurs de lecture ;
- une case par appel API = beaucoup d'appels → rate limiting fréquent.

La version actuelle envoie la page entière en un seul appel à un modèle de
vision (`mistral-medium-latest`), avec un prompt qui lui demande de renvoyer
un JSON structuré (champs d'en-tête + tableau). Plus fidèle en pratique, et
un seul appel par page.

Le code TATR + OCR par cellule reste dans le repo (`step3_table_structure.py`,
`step4_ocr_cells.py`, fonctions `Grid`/`build_grids`/`validate` dans
`step5_assemble.py`, `build_excel` dans `step6_build_excel.py`) — réutilisable
si besoin (ex. pour vérifier/repositionner la structure lue), mais **plus
appelé par défaut** par `pipeline.py`.

## Installation

    # Poppler (nécessaire pour pdf2image)
    # Windows : winget install --id oschwartz10612.Poppler
    # Linux   : sudo apt-get install poppler-utils

    python -m venv .venv
    .venv\Scripts\activate          # Windows
    # source .venv/bin/activate     # Linux/Mac

    pip install -r requirements.txt
    export MISTRAL_API_KEY=...      # ou setx MISTRAL_API_KEY ... sur Windows

## Lancer

### Interface web (recommandé pour tester)
    uvicorn api:app --host 127.0.0.1 --port 8000
Puis ouvrir **http://localhost:8000** dans un navigateur : choisir un PDF ou
une image, cliquer "Extraire", le fichier Excel se télécharge automatiquement.

### En ligne de commande
    curl -F "fichier=@fiche.pdf" http://localhost:8000/extraire -o sortie.xlsx

### En direct (sans API)
    from app.pipeline import run
    run(pdf_bytes=open("fiche.pdf", "rb").read(), out_path="sortie.xlsx")

## Structure du fichier Excel produit
Un onglet par page (`Fiche`, ou `Fiche 1`/`Fiche 2`/... si plusieurs pages) :
- les champs libres en haut de fiche (date, opérateur, références...) en
  paires libellé/valeur ;
- une ligne vide ;
- le tableau de données, avec bordures, colonnes ajustées à la largeur du
  contenu.

Si des valeurs sont douteuses, un onglet **Alertes** les récapitule (page,
ligne, colonne, valeur, raison) — cellules surlignées en jaune dans l'onglet
de la fiche correspondante.

## Points d'attention (honnêtes)

- **Le modèle n'est pas parfaitement déterministe.** Deux appels sur le même
  PDF peuvent donner des résultats légèrement différents (une ligne ou une
  colonne mal placée sur un essai, correcte sur le suivant). Toujours
  vérifier le résultat, pas seulement s'y fier.
- **Le manuscrit reste le cas le plus dur.** Même avec le contexte de la page
  entière, quelques chiffres manuscrits peuvent être mal lus (ex. `0,13` lu à
  la place de `0,3`). D'où l'onglet "Alertes" : relire les valeurs signalées,
  et plus généralement les chiffres manuscrits même non signalés.
- **Ce pipeline a besoin d'un backend Python.** Mistral vision ne tourne pas
  dans un navigateur / Netlify statique. Prévoir Render / Railway / Fly pour
  un déploiement.
- **Une extraction = un appel API Mistral** = un coût et une consommation de
  quota à chaque fiche. Le rate limiting (429) déclenche un retry automatique
  avec backoff, mais un compte à palier très restrictif peut quand même être
  lent.
- **extract_page() (step_vision_extract.py) est remplaçable** : le prompt et
  le modèle (`_MODEL`) peuvent être ajustés ou remplacés par un autre moteur
  vision sans toucher au reste du pipeline.

## À tester en premier
Passe une vraie fiche scannée dans l'interface web et compare, ligne par
ligne, avec le PDF d'origine — en particulier les chiffres manuscrits.
