"""
Vérification du JWT émis par Supabase Auth (utilisé par le frontend React).

Le service Python ne gère aucun compte lui-même -- Supabase Auth s'en charge
côté frontend. Ce module vérifie juste que la requête vers /extraire porte un
token valide.

Supabase signe désormais ses JWT en ES256 (clé asymétrique), pas avec un
secret partagé HS256 -- la vérification passe donc par le point de
distribution de clés publiques (JWKS) du projet, pas par un secret à
configurer ici. `PyJWKClient` télécharge et met en cache les clés
automatiquement (et suit leur rotation).

Pré-requis :
    pip install "PyJWT[crypto]"
    export SUPABASE_URL=https://xxxxx.supabase.co
"""
import os
import jwt
from fastapi import Header, HTTPException

_ALGORITHMS = ["ES256", "RS256", "HS256"]

_jwk_client: jwt.PyJWKClient | None = None


def _get_jwk_client() -> jwt.PyJWKClient:
    global _jwk_client
    if _jwk_client is None:
        url = os.environ["SUPABASE_URL"].rstrip("/")
        _jwk_client = jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json")
    return _jwk_client


def require_user(authorization: str = Header(default=None)) -> str:
    """Dépendance FastAPI : vérifie l'en-tête Authorization: Bearer <jwt>,
    renvoie l'id utilisateur (claim "sub"). 401 si absent/invalide/expiré."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="jeton manquant")

    token = authorization.removeprefix("Bearer ").strip()

    try:
        signing_key = _get_jwk_client().get_signing_key_from_jwt(token)
        payload = jwt.decode(token, signing_key.key, algorithms=_ALGORITHMS,
                             audience="authenticated")
    except jwt.PyJWTError as e:
        raise HTTPException(status_code=401, detail=f"jeton invalide : {e}")

    return payload["sub"]
