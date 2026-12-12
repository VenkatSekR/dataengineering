-- Keep all classic HR rows and reduce the remaining dataset to 10,000 total.
-- This is safe to rerun; it only removes rows when the table exceeds 10,000.
SET DEFINE OFF
WHENEVER SQLERROR EXIT SQL.SQLCODE

UPDATE employees
SET manager_id = NULL
WHERE manager_id IN (
  SELECT employee_id
  FROM (
    SELECT employee_id,
           ROW_NUMBER() OVER (
             ORDER BY CASE WHEN employee_id BETWEEN 100 AND 124 THEN 0 ELSE 1 END,
                      employee_id
           ) AS row_num
    FROM employees
  )
  WHERE row_num > 10000
);

DELETE FROM employees
WHERE employee_id IN (
  SELECT employee_id
  FROM (
    SELECT employee_id,
           ROW_NUMBER() OVER (
             ORDER BY CASE WHEN employee_id BETWEEN 100 AND 124 THEN 0 ELSE 1 END,
                      employee_id
           ) AS row_num
    FROM employees
  )
  WHERE row_num > 10000
);

COMMIT;
SELECT COUNT(*) AS employee_count FROM employees;
