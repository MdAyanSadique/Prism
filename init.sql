\getenv analyst_key ANALYST_DB
\getenv finance_key FINANCE_DB
CREATE ROLE analyst LOGIN PASSWORD :'analyst_key';
CREATE ROLE finance LOGIN PASSWORD :'finance_key';
REVOKE ALL ON DATABASE prism FROM PUBLIC;
GRANT CONNECT ON DATABASE prism TO analyst,finance;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA reporting;
CREATE TABLE reporting.regions (region_id int PRIMARY KEY, region text UNIQUE NOT NULL);
CREATE TABLE reporting.categories (category_id int PRIMARY KEY, category text UNIQUE NOT NULL);
INSERT INTO reporting.regions VALUES (0,'North'),(1,'South'),(2,'East'),(3,'West');
INSERT INTO reporting.categories VALUES (0,'Electronics'),(1,'Home'),(2,'Sports'),(3,'Apparel'),(4,'Books');
CREATE TABLE public.orders (
 id integer PRIMARY KEY, month text NOT NULL,
 region_id integer NOT NULL REFERENCES reporting.regions,
 category_id integer NOT NULL REFERENCES reporting.categories,
 revenue integer NOT NULL, profit integer NOT NULL
);
INSERT INTO public.orders
SELECT i, to_char(date '2025-01-01' + (i%365),'YYYY-MM'),
 ((i*17)%13)%4, ((i*7)%19)%5,
 300+((i*137)%3600)+((i%365)*4),60+((i*29)%232)
FROM generate_series(1,12000) AS g(i);
CREATE INDEX orders_lookup ON public.orders(month, region_id, category_id);
ANALYZE public.orders;
ANALYZE reporting.regions;
ANALYZE reporting.categories;
CREATE VIEW reporting.sales AS SELECT month,region_id,category_id,revenue,profit FROM public.orders;
GRANT USAGE ON SCHEMA reporting TO analyst,finance;
GRANT SELECT ON reporting.categories,reporting.regions TO analyst,finance;
GRANT SELECT(month,region_id,category_id,revenue) ON reporting.sales TO analyst;
GRANT SELECT ON reporting.sales TO finance;
ALTER ROLE analyst SET default_transaction_read_only = on;
ALTER ROLE finance SET default_transaction_read_only = on;
