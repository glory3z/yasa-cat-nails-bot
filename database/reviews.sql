create table if not exists public.nail_review_visits (
 booking_id uuid primary key references public.nail_bookings(id) on delete cascade,
 telegram_id bigint not null,
 confirmed_by bigint not null,
 confirmed_at timestamptz not null default now()
);
create table if not exists public.nail_reviews (
 id uuid primary key default gen_random_uuid(),
 booking_id uuid not null unique references public.nail_review_visits(booking_id) on delete cascade,
 telegram_id bigint not null,
 client_name text not null check (char_length(client_name) between 1 and 150),
 rating integer not null check (rating between 1 and 5),
 body text not null check (char_length(btrim(body)) between 1 and 1000),
 created_at timestamptz not null default now()
);
alter table public.nail_review_visits enable row level security;
alter table public.nail_reviews enable row level security;
revoke all on public.nail_review_visits, public.nail_reviews from public, anon, authenticated;
grant select, insert, update, delete on public.nail_review_visits, public.nail_reviews to service_role;
create index if not exists nail_review_visits_telegram_idx on public.nail_review_visits (telegram_id);
create index if not exists nail_reviews_telegram_idx on public.nail_reviews (telegram_id);
create index if not exists nail_reviews_created_idx on public.nail_reviews (created_at desc);
