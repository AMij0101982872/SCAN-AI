-- À exécuter dans Supabase Dashboard -> SQL Editor sur ton projet.
-- Crée la table d'historique des extractions + les policies RLS
-- (chaque utilisateur ne voit que ses propres lignes) + le bucket Storage
-- pour les fichiers Excel générés.

create table if not exists public.extractions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) default auth.uid(),
  filename text not null,
  storage_path text not null,
  n_alertes int not null default 0,
  created_at timestamptz not null default now()
);

alter table public.extractions enable row level security;

create policy "lecture de ses propres extractions"
  on public.extractions for select
  using (auth.uid() = user_id);

create policy "creation de ses propres extractions"
  on public.extractions for insert
  with check (auth.uid() = user_id);

-- Storage : bucket privé pour les fichiers Excel générés.
insert into storage.buckets (id, name, public)
values ('extractions', 'extractions', false)
on conflict (id) do nothing;

create policy "lecture de son propre dossier (storage)"
  on storage.objects for select
  using (bucket_id = 'extractions' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "ecriture dans son propre dossier (storage)"
  on storage.objects for insert
  with check (bucket_id = 'extractions' and (storage.foldername(name))[1] = auth.uid()::text);
