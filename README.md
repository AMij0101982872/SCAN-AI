# LBTP — Extraction PDF scanné → Excel

Produit à deux services :
- **Backend Python** (ce dossier) : pipeline d'extraction
  (OpenCV → Mistral vision → OpenPyXL) exposé en API FastAPI.
- **Frontend React** (`frontend/`) : upload, historique, graphiques.
  Comptes/BDD/stockage gérés par **Supabase**, hébergé sur **Netlify**.

Le backend ne tourne PAS sur Netlify (Netlify ne fait pas de backend Python
persistant) : il doit être hébergé séparément (Render/Railway/Fly...), et le
frontend l'appelle par HTTP.

## Pipeline d'extraction

    PDF scanné
      → step1  images 300 DPI (pdf2image + poppler)
      → step2  OpenCV : deskew (redressement) + clean (débruitage)
      → vision un seul appel Mistral (vision) par page : en-tête + tableaux
      → step5  assemblage + validation
      → step6  Excel (un onglet par page, un tableau par section, bordures,
                alertes surlignées)

### Pourquoi une lecture pleine page (et pas cellule par cellule)
Une première version utilisait TATR (Table Transformer) pour détecter
géométriquement les lignes/colonnes, puis lisait chaque cellule séparément
par OCR. En isolant une cellule minuscule, le modèle de lecture perd le
contexte visuel qui aide à lever l'ambiguïté sur de l'écriture manuscrite
serrée -- et une case par appel API = beaucoup d'appels = rate limiting
fréquent. La version actuelle envoie la page entière en un seul appel
(`mistral-medium-latest`), avec un prompt qui renvoie un JSON structuré
(champs d'en-tête + **liste** de tableaux, une fiche pouvant en contenir
plusieurs sections distinctes). Plus fidèle en pratique, un seul appel par
page.

Le code TATR + OCR par cellule reste dans le repo
(`app/step3_table_structure.py`, `app/step4_ocr_cells.py`, et les fonctions
`Grid`/`build_grids`/`validate`/`build_excel` associées) -- réutilisable si
besoin, mais plus appelé par défaut par `app/pipeline.py`. Ses dépendances
(`torch`, `transformers`, `timm`) sont dans `requirements-legacy.txt`, pas
installées par défaut.

## Backend — installation locale

    # Poppler (nécessaire pour pdf2image)
    # Windows : winget install --id oschwartz10612.Poppler
    # Linux   : sudo apt-get install poppler-utils

    python -m venv .venv
    .venv\Scripts\activate          # Windows
    # source .venv/bin/activate     # Linux/Mac

    pip install -r requirements.txt
    cp .env.example .env            # puis remplir les variables

Variables d'environnement (voir `.env.example`) :
- `MISTRAL_API_KEY` -- clé API Mistral.
- `SUPABASE_URL` -- URL du projet Supabase (Dashboard Supabase → Project
  Settings → API → Project URL), utilisée pour récupérer les clés publiques
  (JWKS) qui vérifient que les requêtes viennent d'un utilisateur connecté
  sur le frontend. Supabase signe ses JWT en ES256 (asymétrique) -- pas de
  secret partagé à copier ici.
- `ALLOWED_ORIGIN` -- URL du frontend, pour le CORS (`http://localhost:5173`
  en dev, l'URL Netlify en prod).

Lancer :

    uvicorn api:app --reload

L'API n'a pas d'UI (plus de page web intégrée) : `GET /health` pour vérifier
qu'elle tourne, `POST /extraire` (avec un `Authorization: Bearer <jwt>`
Supabase valide) pour extraire un fichier.

## Backend — déploiement

Un `Dockerfile` est fourni (installe Poppler proprement, portable sur
n'importe quel hébergeur qui supporte Docker). Workflow recommandé :
connecte le dépôt GitHub à Render/Railway/Fly, l'hébergeur détecte le
`Dockerfile` et redéploie à chaque push -- pas besoin de build/push Docker
à la main.

Sur l'hébergeur, définir les 3 variables d'environnement ci-dessus
(`MISTRAL_API_KEY`, `SUPABASE_URL`, `ALLOWED_ORIGIN` = URL Netlify).

## Frontend

Voir `frontend/README.md` (à créer si besoin de détails supplémentaires) --
en résumé :

    cd frontend
    npm install
    cp .env.example .env    # VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY, VITE_API_URL
    npm run dev

Déploiement : connecter le dépôt à Netlify, `netlify.toml` à la racine du
repo configure déjà `base = frontend`, `command = npm run build`,
`publish = dist`. Définir les 3 variables `VITE_*` dans Netlify (Site
settings → Environment variables) -- `VITE_API_URL` doit pointer vers l'URL
publique du backend déployé.

## Supabase

1. Créer un projet sur supabase.com.
2. Exécuter `supabase.sql` (Dashboard → SQL Editor) : crée la table
   `extractions`, les policies RLS (chaque utilisateur ne voit que ses
   propres lignes), et le bucket Storage `extractions`.
3. Créer les comptes utilisateurs à la main (Dashboard → Authentication →
   Users → Add user) -- une seule entreprise cliente, pas d'inscription
   libre-service.
4. Récupérer `Project URL` et `anon public key` (Project Settings → API) :
   `Project URL` sert à la fois pour `VITE_SUPABASE_URL` (frontend) et
   `SUPABASE_URL` (backend) ; `anon public key` pour `VITE_SUPABASE_ANON_KEY`.

## Structure du fichier Excel produit
Un onglet par page (`Fiche`, ou `Fiche 1`/`Fiche 2`/... si plusieurs pages) :
- les champs libres en haut de fiche (date, opérateur, références...) en
  paires libellé/valeur ;
- pour chaque tableau détecté sur la page (une fiche peut en avoir
  plusieurs) : son titre s'il en a un, puis ses colonnes et ses lignes, avec
  bordures et colonnes ajustées à la largeur du contenu.

Si des valeurs sont douteuses, un onglet **Alertes** les récapitule (page,
tableau, ligne, colonne, valeur, raison) -- cellules surlignées en jaune
dans l'onglet de la fiche correspondante.

## Points d'attention (honnêtes)

- **Le modèle n'est pas parfaitement déterministe.** Deux appels sur le même
  PDF peuvent donner des résultats légèrement différents. Toujours vérifier
  le résultat, pas seulement s'y fier.
- **Le manuscrit reste le cas le plus dur.** Même avec le contexte de la
  page entière, quelques chiffres manuscrits peuvent être mal lus. D'où
  l'onglet "Alertes" : relire les valeurs signalées, et plus généralement
  les chiffres manuscrits même non signalés.
- **Une extraction = un appel API Mistral** = un coût à chaque fiche. Pas de
  limite de quota par utilisateur pour l'instant -- à surveiller si l'usage
  monte (amélioration possible plus tard, pas construite dans cette
  version).
- **extract_page() (`app/step_vision_extract.py`) est remplaçable** : le
  prompt et le modèle (`_MODEL`) peuvent être ajustés ou remplacés par un
  autre moteur vision sans toucher au reste du pipeline.

## À tester en premier
Passe une vraie fiche scannée (avec plusieurs tableaux si possible) et
compare, ligne par ligne, avec le PDF d'origine -- en particulier les
chiffres manuscrits.
