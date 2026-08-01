"""
API FastAPI — expose le pipeline en un endpoint /extraire.

Service backend uniquement (JSON + fichiers) : pas d'UI ici, le frontend est
une app React séparée (voir frontend/) hébergée sur Netlify. L'auth est
gérée par Supabase Auth côté frontend ; ce service vérifie juste le JWT émis
(app/auth_jwt.py).

Lancer :
    pip install -r requirements.txt
    export MISTRAL_API_KEY=...
    export SUPABASE_URL=https://xxxxx.supabase.co
    export ALLOWED_ORIGIN=http://localhost:5173   # URL du frontend en dev
    uvicorn api:app --reload

Appeler (JWT Supabase requis) :
    curl -F "fichier=@fiche.pdf" \\
         -H "Authorization: Bearer <jwt>" \\
         http://localhost:8000/extraire -o sortie.xlsx
"""
import os
import tempfile
import uuid
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

load_dotenv()  # charge .env en local si présent ; no-op en prod (Render fournit les vraies variables d'env)

from app.pipeline import run
from app.auth_jwt import require_user

_MAX_UPLOAD = 20 * 1024 * 1024  # 20 Mo

app = FastAPI(title="LBTP Extraction")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("ALLOWED_ORIGIN", "http://localhost:5173")],
    allow_methods=["POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/extraire")
async def extraire(fichier: UploadFile = File(...), user_id: str = Depends(require_user)):
    data = await fichier.read()
    if len(data) > _MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="fichier trop volumineux (max 20 Mo)")

    out = os.path.join(tempfile.gettempdir(), f"sortie_{uuid.uuid4().hex}.xlsx")
    is_pdf = fichier.filename.lower().endswith(".pdf")
    try:
        if is_pdf:
            res = run(pdf_bytes=data, out_path=out)
        else:
            tmp = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4().hex}_{fichier.filename}")
            with open(tmp, "wb") as f:
                f.write(data)
            try:
                res = run(image_path=tmp, out_path=out)
            finally:
                os.remove(tmp)
    except Exception as e:
        return JSONResponse(status_code=500, content={"erreur": str(e)})

    return FileResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="extraction.xlsx",
        headers={"X-Alertes": str(res["alertes"])},
        background=BackgroundTask(os.remove, out))
