import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Extraction } from "../lib/extractions";

const JOURS = 30;

function derniersJours(n: number): string[] {
  const jours: string[] = [];
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    jours.push(d.toISOString().slice(0, 10));
  }
  return jours;
}

export function HistoryChart({ extractions }: { extractions: Extraction[] }) {
  const parJour = new Map<string, number>();
  for (const jour of derniersJours(JOURS)) parJour.set(jour, 0);
  for (const ext of extractions) {
    const jour = ext.created_at.slice(0, 10);
    if (parJour.has(jour)) parJour.set(jour, (parJour.get(jour) ?? 0) + 1);
  }

  const data = Array.from(parJour, ([jour, total]) => ({
    jour: jour.slice(5), // MM-JJ
    total,
  }));

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
        <XAxis dataKey="jour" tick={{ fontSize: 11 }} interval={4} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={28} />
        <Tooltip />
        <Bar dataKey="total" name="Extractions" fill="#2563eb" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
