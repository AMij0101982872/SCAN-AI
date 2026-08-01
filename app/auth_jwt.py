"""
Vérification du JWT émis par Supabase Auth (utilisé par le frontend React).

Le service Python ne gère aucun compte lui-même -- Supabase Auth s'en charge
côté frontend. Ce module vérifie juste que la requête vers /extraire porte un
token valide, signé avec le secret JWT du projet Supabase (Dashboard Supabase
-> Project Settings -> API -> JWT Secret).

Pré-requis :
    pip install PyJWT
    export SUPABASE_JWT_SECRET=...
"""
import os
import jwt
from fastapi import Header, HTTPException

_ALGORITHMS = ["HS256"]


def require_user(authorization: str = Header(default=None)) -> str:
    """Dépendance FastAPI : vérifie l'en-tête Authorization: Bearer <jwt>,
    renvoie l'id utilisateur (claim "sub"). 401 si absent/invalide/expiré."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="jeton manquant")

    token = authorization.removeprefix("Bearer ").strip()
    secret = os.environ["SUPABASE_JWT_SECRET"]

    try:
        payload = jwt.decode(token, secret, algorithms=_ALGORITHMS,
                             audience="authenticated")
    except jwt.PyJWTError as e:
        raise HTTPException(status_code=401, detail=f"jeton invalide : {e}")

    return payload["sub"]
