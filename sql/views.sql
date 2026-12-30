create or replace view public.v_price_daily
with (security_invoker=true) as
 SELECT f.id,
    f.product_id,
    f.price_czk,
    f.original_price_czk,
    f.is_on_sale,
    f.availability_state,
    f.scraped_at,
    (f.scraped_at AT TIME ZONE 'Europe/Prague'::text)::date AS den
   FROM fact_price_snapshot f
     JOIN ( SELECT max(fact_price_snapshot.scraped_at) AS scraped_at
           FROM fact_price_snapshot
          GROUP BY ((fact_price_snapshot.scraped_at AT TIME ZONE 'Europe/Prague'::text)::date)) posledni ON posledni.scraped_at = f.scraped_at;

create or replace view public.v_price_changes
with (security_invoker=true) as
 SELECT product_id,
    den,
    price_czk,
    availability_state,
    lag(price_czk) OVER w AS cena_pred,
    lag(den) OVER w AS den_pred,
    round((price_czk - lag(price_czk) OVER w)::numeric * 100.0 / NULLIF(lag(price_czk) OVER w, 0)::numeric, 1) AS zmena_pct
   FROM v_price_daily
  WINDOW w AS (PARTITION BY product_id ORDER BY den);

create or replace view public.v_daily_summary
with (security_invoker=true) as
 SELECT den,
    count(*) AS produktu,
    count(*) FILTER (WHERE price_czk > cena_pred) AS zdrazilo,
    count(*) FILTER (WHERE price_czk < cena_pred) AS zlevnilo,
    count(*) FILTER (WHERE price_czk = cena_pred) AS beze_zmeny,
    count(*) FILTER (WHERE cena_pred IS NULL) AS novych
   FROM v_price_changes
  GROUP BY den;

create or replace view public.v_price_index
with (security_invoker=true) as
 WITH zaklad AS (
         SELECT v_price_daily.product_id,
            v_price_daily.price_czk AS cena_zakl
           FROM v_price_daily
          WHERE v_price_daily.den = (( SELECT min(v_price_daily_1.den) AS min
                   FROM v_price_daily v_price_daily_1))
        )
 SELECT v.den,
    count(*) AS produktu,
    round(avg(v.price_czk::numeric * 100.0 / z.cena_zakl::numeric), 1) AS index_prum,
    round(percentile_cont(0.5::double precision) WITHIN GROUP (ORDER BY ((v.price_czk::numeric * 100.0 / z.cena_zakl::numeric)::double precision))::numeric, 1) AS index_median
   FROM v_price_daily v
     JOIN zaklad z USING (product_id)
  GROUP BY v.den;