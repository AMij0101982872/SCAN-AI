import { telechargerExtraction, type Extraction } from "../lib/extractions";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
}

async function onTelecharger(ext: Extraction) {
  const blob = await telechargerExtraction(ext.storage_path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = ext.filename.replace(/\.[^.]+$/, "") + "_extraction.xlsx";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function ExtractionsTable({ extractions }: { extractions: Extraction[] }) {
  if (extractions.length === 0) {
    return <p className="text-sm text-gray-500">Aucune extraction pour l'instant.</p>;
  }

  return (
    <table className="w-full text-left text-sm">
      <thead>
        <tr className="border-b border-gray-200 text-gray-500">
          <th className="py-2 font-medium">Fichier</th>
          <th className="py-2 font-medium">Date</th>
          <th className="py-2 font-medium">Alertes</th>
          <th className="py-2 font-medium"></th>
        </tr>
      </thead>
      <tbody>
        {extractions.map((ext) => (
          <tr key={ext.id} className="border-b border-gray-100">
            <td className="py-2 text-gray-900">{ext.filename}</td>
            <td className="py-2 text-gray-500">{formatDate(ext.created_at)}</td>
            <td className="py-2">
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                  ext.n_alertes > 0 ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-800"
                }`}
              >
                {ext.n_alertes}
              </span>
            </td>
            <td className="py-2 text-right">
              <button onClick={() => onTelecharger(ext)} className="text-blue-600 hover:underline">
                Télécharger
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
