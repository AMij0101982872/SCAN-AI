import { useCallback, useEffect, useState } from "react";
import { supabase } from "../lib/supabase";
import { useAuth } from "../lib/auth";
import { listerExtractions, type Extraction } from "../lib/extractions";
import { UploadForm } from "../components/UploadForm";
import { ExtractionsTable } from "../components/ExtractionsTable";
import { HistoryChart } from "../components/HistoryChart";

export function Dashboard() {
  const { session } = useAuth();
  const [extractions, setExtractions] = useState<Extraction[]>([]);
  const [chargement, setChargement] = useState(true);

  const rafraichir = useCallback(async () => {
    setChargement(true);
    try {
      setExtractions(await listerExtractions());
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    rafraichir();
  }, [rafraichir]);

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="flex items-center justify-between border-b border-gray-200 bg-white px-6 py-4">
        <h1 className="text-lg font-semibold text-gray-900">LBTP — Extraction PDF vers Excel</h1>
        <div className="flex items-center gap-4 text-sm text-gray-500">
          <span>{session?.user.email}</span>
          <button onClick={() => supabase.auth.signOut()} className="text-blue-600 hover:underline">
            Déconnexion
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-3xl space-y-8 px-6 py-8">
        <UploadForm onTermine={rafraichir} />

        <section className="rounded-lg border border-gray-200 bg-white p-6">
          <h2 className="mb-4 text-sm font-medium text-gray-700">Extractions (30 derniers jours)</h2>
          <HistoryChart extractions={extractions} />
        </section>

        <section className="rounded-lg border border-gray-200 bg-white p-6">
          <h2 className="mb-4 text-sm font-medium text-gray-700">Historique</h2>
          {chargement ? <p className="text-sm text-gray-500">Chargement...</p> : <ExtractionsTable extractions={extractions} />}
        </section>
      </main>
    </div>
  );
}
