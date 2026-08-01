import { supabase } from "./supabase";

export interface Extraction {
  id: string;
  filename: string;
  storage_path: string;
  n_alertes: number;
  created_at: string;
}

/** Upload le résultat vers Supabase Storage (dossier scopé à l'utilisateur
 * courant via RLS) puis enregistre une ligne dans Postgres. */
export async function enregistrerExtraction(
  userId: string,
  filename: string,
  blob: Blob,
  nAlertes: number
): Promise<void> {
  const path = `${userId}/${Date.now()}_${filename}`;

  const { error: uploadError } = await supabase.storage
    .from("extractions")
    .upload(path, blob, {
      contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
  if (uploadError) throw uploadError;

  const { error: insertError } = await supabase.from("extractions").insert({
    filename,
    storage_path: path,
    n_alertes: nAlertes,
  });
  if (insertError) throw insertError;
}

export async function listerExtractions(): Promise<Extraction[]> {
  const { data, error } = await supabase
    .from("extractions")
    .select("id, filename, storage_path, n_alertes, created_at")
    .order("created_at", { ascending: false });
  if (error) throw error;
  return data;
}

export async function telechargerExtraction(storagePath: string): Promise<Blob> {
  const { data, error } = await supabase.storage.from("extractions").download(storagePath);
  if (error) throw error;
  return data;
}
