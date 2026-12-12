-- Run once as PEOPLE_APP against FREEPDB1 after classic_schema.sql.
-- Expands the sample organization to 24 worldwide hubs and exactly 10,000 employees.
-- The generated employees are synthetic; all email addresses use the reserved example.com domain.
SET DEFINE OFF

ALTER TABLE employees MODIFY employee_id NUMBER(9);
ALTER TABLE employees MODIFY manager_id NUMBER(9);
ALTER TABLE employees MODIFY job_id VARCHAR2(40);

UPDATE departments SET location = 'New York, USA' WHERE department_id IN (10, 20);
UPDATE departments SET location = 'Seattle, USA' WHERE department_id IN (30, 50, 90, 100);
UPDATE departments SET location = 'Southlake, USA' WHERE department_id = 60;
UPDATE departments SET location = 'Toronto, Canada' WHERE department_id IN (40, 70);
UPDATE departments SET location = 'Oxford, UK' WHERE department_id = 80;

INSERT /*+ APPEND */ INTO employees (
  employee_id, first_name, last_name, email, phone_number, hire_date,
  job_id, salary, commission_pct, manager_id, department_id
)
SELECT
  1000000 + LEVEL,
  CASE MOD(LEVEL, 24)
    WHEN 0 THEN 'Avery' WHEN 1 THEN 'Noah' WHEN 2 THEN 'Maya' WHEN 3 THEN 'Leo'
    WHEN 4 THEN 'Amara' WHEN 5 THEN 'Kai' WHEN 6 THEN 'Sofia' WHEN 7 THEN 'Ethan'
    WHEN 8 THEN 'Priya' WHEN 9 THEN 'Mateo' WHEN 10 THEN 'Zara' WHEN 11 THEN 'Theo'
    WHEN 12 THEN 'Anika' WHEN 13 THEN 'Milo' WHEN 14 THEN 'Nia' WHEN 15 THEN 'Luca'
    WHEN 16 THEN 'Iris' WHEN 17 THEN 'Arjun' WHEN 18 THEN 'Elena' WHEN 19 THEN 'Omar'
    WHEN 20 THEN 'Freya' WHEN 21 THEN 'Ravi' WHEN 22 THEN 'Hana' ELSE 'Ezra'
  END,
  CASE MOD(TRUNC(LEVEL / 3), 24)
    WHEN 0 THEN 'Morgan' WHEN 1 THEN 'Sharma' WHEN 2 THEN 'Kim' WHEN 3 THEN 'Okafor'
    WHEN 4 THEN 'Silva' WHEN 5 THEN 'Chen' WHEN 6 THEN 'Patel' WHEN 7 THEN 'Müller'
    WHEN 8 THEN 'Dubois' WHEN 9 THEN 'Nakamura' WHEN 10 THEN 'Mensah' WHEN 11 THEN 'Brown'
    WHEN 12 THEN 'Kowalski' WHEN 13 THEN 'Rossi' WHEN 14 THEN 'Haddad' WHEN 15 THEN 'Garcia'
    WHEN 16 THEN 'Wilson' WHEN 17 THEN 'Singh' WHEN 18 THEN 'Tanaka' WHEN 19 THEN 'Ivanov'
    WHEN 20 THEN 'Diallo' WHEN 21 THEN 'Andersson' WHEN 22 THEN 'Costa' ELSE 'Lee'
  END,
  'ATLAS' || TO_CHAR(1000 + LEVEL) || '@EXAMPLE.COM',
  '+1-800-' || LPAD(TO_CHAR(MOD(LEVEL * 7919, 10000000)), 7, '0'),
  DATE '2000-01-01' + MOD(LEVEL * 17, 9000),
  CASE MOD(LEVEL, 12)
    WHEN 0 THEN 'PLATFORM_ENG' WHEN 1 THEN 'PRODUCT_DESIGNER' WHEN 2 THEN 'DATA_SCIENTIST'
    WHEN 3 THEN 'PEOPLE_PARTNER' WHEN 4 THEN 'FINANCE_LEAD' WHEN 5 THEN 'SALES_DIRECTOR'
    WHEN 6 THEN 'CUSTOMER_SUCCESS' WHEN 7 THEN 'SECURITY_ANALYST' WHEN 8 THEN 'OPS_MANAGER'
    WHEN 9 THEN 'RESEARCHER' WHEN 10 THEN 'MARKETING_LEAD' ELSE 'PROGRAM_MANAGER'
  END,
  3500 + MOD(LEVEL * 7919, 28000),
  CASE WHEN MOD(LEVEL, 12) = 5 THEN 0.10 WHEN MOD(LEVEL, 12) = 6 THEN 0.05 ELSE NULL END,
  100 + MOD(LEVEL, 25),
  10 + 10 * MOD(LEVEL, 24)
FROM dual CROSS JOIN (SELECT GREATEST(10000 - COUNT(*), 0) AS rows_to_make FROM employees) seed_total
CONNECT BY LEVEL <= seed_total.rows_to_make;

CREATE INDEX employees_department_ix ON employees(department_id);
CREATE INDEX employees_manager_ix ON employees(manager_id);
CREATE INDEX employees_salary_ix ON employees(salary);
CREATE INDEX employees_hire_date_ix ON employees(hire_date);
CREATE INDEX employees_job_id_ix ON employees(job_id);
COMMIT;

-- Expected result: 10,000 employees across 24 departments and global hubs.
SELECT COUNT(*) AS employee_count FROM employees;
