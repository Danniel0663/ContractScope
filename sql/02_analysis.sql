-- Ejecutar después de la primera carga / Run after the first load.
SELECT s.start_on, s.end_before, s.source_rows, count(c.contract_id) AS warehouse_rows
FROM warehouse.snapshot AS s LEFT JOIN warehouse.contract AS c
ON c.signed_on >= s.start_on AND c.signed_on < s.end_before
GROUP BY s.start_on, s.end_before, s.source_rows;

SELECT date_trunc('month', signed_on)::date AS month, count(*) AS contracts,
       count(contracted_cop) AS rows_with_amount, sum(contracted_cop) AS reported_contract_cop,
       sum(reported_paid_cop) AS reported_paid_cop
FROM warehouse.contract GROUP BY 1 ORDER BY 1;

SELECT department, count(*) AS contracts, sum(contracted_cop) AS contracted_cop
FROM warehouse.contract GROUP BY 1 ORDER BY contracted_cop DESC NULLS LAST LIMIT 10;
