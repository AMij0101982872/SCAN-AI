import { useState, type FormEvent } from "react";
import { extraire, ExtractionError } from "../lib/api";
import { enregistrerExtraction } from "../lib/extractions";
import { useAuth } from "../lib/auth";

export function UploadForm({ onTermine }: { onTermine: () => void }) {
  const { session } = useAuth();
  const [fichier, setFichier] = useState<File | null>(null);
  const [statut, setStatut] = useState<{ type: "ok" | "erreur"; message: string } | null>(null);
  const [enCours, setEnCours] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!fichier || !session) return;

    setEnCours(true);
    setStatut({ type: "ok", message: "Extraction en cours (30 s à quelques minutes selon la fiche)..." });

    try {
      const { blob, alertes } = await extraire(fichier);
      await enregistrerExtraction(session.user.id, fichier.name, blob, alertes);

      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fichier.name.replace(/\.[^.]+$/, "") + "_extraction.xlsx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);

      setStatut({ type: "ok", message: `Terminé — ${alertes} alerte(s) à relire. Téléchargement lancé.` });
      setFichier(null);
      onTermine();
    } catch (err) {
      const message = err instanceof ExtractionError ? err.message : "erreur inattendue";
      setStatut({ type: "erreur", message: `Échec : ${message}` });
    } finally {
      setEnCours(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="rounded-lg border-2 border-dashed border-gray-300 bg-white p-8 text-center">
      <input
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        onChange={(e) => setFichier(e.target.files?.[0] ?? null)}
        className="mb-4 text-sm"
      />
      <div>
        <button
          type="submit"
          disabled={!fichier || enCours}
          className="rounded-md bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:bg-gray-400"
        >
          {enCours ? "Extraction..." : "Extraire"}
        </button>
      </div>
      {statut && (
        <p className={`mt-4 text-sm ${statut.type === "erreur" ? "text-red-600" : "text-green-700"}`}>
          {statut.message}
        </p>
      )}
    </form>
  );
}
