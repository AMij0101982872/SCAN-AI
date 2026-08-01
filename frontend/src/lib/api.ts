import { supabase } from "./supabase";

const API_URL = import.meta.env.VITE_API_URL;

export class ExtractionError extends Error {}

/** Envoie un PDF/image au service Python d'extraction, avec le JWT de la
 * session Supabase courante. Renvoie le fichier Excel (Blob) + le nombre
 * d'alertes signalées. */
export async function extraire(fichier: File): Promise<{ blob: Blob; alertes: number }> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ExtractionError("Non connecté");

  const form = new FormData();
  form.append("fichier", fichier);

  const resp = await fetch(`${API_URL}/extraire`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });

  if (!resp.ok) {
    // "erreur" : nos réponses custom (échec pipeline). "detail" : format
    // standard de FastAPI (HTTPException, ex. 401/413).
    const body = await resp.json().catch(() => ({}));
    throw new ExtractionError(body.erreur || body.detail || resp.statusText || "erreur inconnue");
  }

  const alertes = Number(resp.headers.get("X-Alertes") || "0");
  const blob = await resp.blob();
  return { blob, alertes };
}
