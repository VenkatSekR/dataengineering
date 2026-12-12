-- Classic Oracle HR-style EMPLOYEES and DEPARTMENTS tables.
-- Run as a schema owner in a clean practice schema (for example, HR).

CREATE TABLE departments (
  department_id   NUMBER(4) CONSTRAINT departments_pk PRIMARY KEY,
  department_name VARCHAR2(30) NOT NULL,
  location        VARCHAR2(30)
);

CREATE TABLE employees (
  employee_id    NUMBER(9) CONSTRAINT employees_pk PRIMARY KEY,
  first_name     VARCHAR2(30),
  last_name      VARCHAR2(30) NOT NULL,
  email          VARCHAR2(50) NOT NULL CONSTRAINT employees_email_uk UNIQUE,
  phone_number   VARCHAR2(25),
  hire_date      DATE NOT NULL,
  job_id         VARCHAR2(40) NOT NULL,
  salary         NUMBER(8,2) CONSTRAINT employees_salary_ck CHECK (salary >= 0),
  commission_pct NUMBER(2,2) CONSTRAINT employees_commission_ck CHECK (commission_pct BETWEEN 0 AND 1),
  manager_id     NUMBER(9),
  department_id  NUMBER(4),
  CONSTRAINT employees_department_fk FOREIGN KEY (department_id) REFERENCES departments(department_id),
  CONSTRAINT employees_manager_fk FOREIGN KEY (manager_id) REFERENCES employees(employee_id)
);

INSERT INTO departments VALUES (10, 'Administration', 'New York, USA');
INSERT INTO departments VALUES (20, 'Marketing', 'New York, USA');
INSERT INTO departments VALUES (30, 'Purchasing', 'Seattle, USA');
INSERT INTO departments VALUES (40, 'Human Resources', 'Toronto, Canada');
INSERT INTO departments VALUES (50, 'Shipping', 'Seattle, USA');
INSERT INTO departments VALUES (60, 'IT', 'Southlake, USA');
INSERT INTO departments VALUES (70, 'Public Relations', 'Toronto, Canada');
INSERT INTO departments VALUES (80, 'Sales', 'Oxford, UK');
INSERT INTO departments VALUES (90, 'Executive', 'Seattle, USA');
INSERT INTO departments VALUES (100, 'Finance', 'Seattle, USA');
INSERT INTO departments VALUES (110, 'Engineering East', 'Berlin, Germany');
INSERT INTO departments VALUES (120, 'Engineering West', 'London, UK');
INSERT INTO departments VALUES (130, 'Customer Success', 'Mumbai, India');
INSERT INTO departments VALUES (140, 'Data & AI', 'Bengaluru, India');
INSERT INTO departments VALUES (150, 'Product', 'Tokyo, Japan');
INSERT INTO departments VALUES (160, 'Operations APAC', 'Singapore');
INSERT INTO departments VALUES (170, 'Design', 'Sydney, Australia');
INSERT INTO departments VALUES (180, 'Partnerships', 'São Paulo, Brazil');
INSERT INTO departments VALUES (190, 'Sales LATAM', 'Mexico City, Mexico');
INSERT INTO departments VALUES (200, 'People Operations', 'Nairobi, Kenya');
INSERT INTO departments VALUES (210, 'Security', 'Dubai, UAE');
INSERT INTO departments VALUES (220, 'Research', 'Vancouver, Canada');
INSERT INTO departments VALUES (230, 'Revenue Operations', 'Paris, France');
INSERT INTO departments VALUES (240, 'Logistics', 'Seoul, South Korea');

INSERT INTO employees VALUES (100, 'Steven', 'King', 'SKING', '515.123.4567', DATE '2003-06-17', 'AD_PRES', 24000, NULL, NULL, 90);
INSERT INTO employees VALUES (101, 'Neena', 'Kochhar', 'NKOCHHAR', '515.123.4568', DATE '2005-09-21', 'AD_VP', 17000, NULL, 100, 90);
INSERT INTO employees VALUES (102, 'Lex', 'De Haan', 'LDEHAAN', '515.123.4569', DATE '2001-01-13', 'AD_VP', 17000, NULL, 100, 90);
INSERT INTO employees VALUES (103, 'Alexander', 'Hunold', 'AHUNOLD', '590.423.4567', DATE '2006-01-03', 'IT_PROG', 9000, NULL, 102, 60);
INSERT INTO employees VALUES (104, 'Bruce', 'Ernst', 'BERNST', '590.423.4568', DATE '2007-05-21', 'IT_PROG', 6000, NULL, 103, 60);
INSERT INTO employees VALUES (105, 'David', 'Austin', 'DAUSTIN', '590.423.4569', DATE '2005-06-25', 'IT_PROG', 4800, NULL, 103, 60);
INSERT INTO employees VALUES (106, 'Valli', 'Pataballa', 'VPATABAL', '590.423.4560', DATE '2006-02-05', 'IT_PROG', 4800, NULL, 103, 60);
INSERT INTO employees VALUES (107, 'Diana', 'Lorentz', 'DLORENTZ', '590.423.5567', DATE '2007-02-07', 'IT_PROG', 4200, NULL, 103, 60);
INSERT INTO employees VALUES (108, 'Nancy', 'Greenberg', 'NGREENBE', '515.124.4569', DATE '2002-08-17', 'FI_MGR', 12008, NULL, 101, 100);
INSERT INTO employees VALUES (109, 'Daniel', 'Faviet', 'DFAVIET', '515.124.4169', DATE '2002-08-16', 'FI_ACCOUNT', 9000, NULL, 108, 100);
INSERT INTO employees VALUES (110, 'John', 'Chen', 'JCHEN', '515.124.4269', DATE '2005-09-28', 'FI_ACCOUNT', 8200, NULL, 108, 100);
INSERT INTO employees VALUES (111, 'Ismael', 'Sciarra', 'ISCIARRA', '515.124.4369', DATE '2005-09-30', 'FI_ACCOUNT', 7700, NULL, 108, 100);
INSERT INTO employees VALUES (112, 'Jose Manuel', 'Urman', 'JMURMAN', '515.124.4469', DATE '2006-03-07', 'FI_ACCOUNT', 7800, NULL, 108, 100);
INSERT INTO employees VALUES (113, 'Luis', 'Popp', 'LPOPP', '515.124.4567', DATE '2007-12-07', 'FI_ACCOUNT', 6900, NULL, 108, 100);
INSERT INTO employees VALUES (114, 'Den', 'Raphaely', 'DRAPHEAL', '515.127.4561', DATE '2002-12-07', 'PU_MAN', 11000, NULL, 100, 30);
INSERT INTO employees VALUES (115, 'Alexander', 'Khoo', 'AKHOO', '515.127.4562', DATE '2003-05-18', 'PU_CLERK', 3100, NULL, 114, 30);
INSERT INTO employees VALUES (116, 'Shelli', 'Baida', 'SBAIDA', '515.127.4563', DATE '2005-12-24', 'PU_CLERK', 2900, NULL, 114, 30);
INSERT INTO employees VALUES (117, 'Michael', 'Tobias', 'MTOBIAS', '515.127.4564', DATE '2005-07-24', 'PU_CLERK', 2800, NULL, 114, 30);
INSERT INTO employees VALUES (118, 'Kevin', 'Mourgos', 'KMOURGOS', '515.127.4565', DATE '2007-11-16', 'ST_MAN', 5800, NULL, 100, 50);
INSERT INTO employees VALUES (119, 'Julia', 'Nayer', 'JNAYER', '515.127.4566', DATE '2005-07-16', 'ST_CLERK', 3200, NULL, 118, 50);
INSERT INTO employees VALUES (120, 'Jennifer', 'Whalen', 'JWHALEN', '515.123.4444', DATE '2003-09-17', 'AD_ASST', 4400, NULL, 101, 10);
INSERT INTO employees VALUES (121, 'Pat', 'Fay', 'PFAY', '603.123.6666', DATE '2005-08-17', 'MK_REP', 6000, NULL, NULL, 20);
INSERT INTO employees VALUES (122, 'Michael', 'Hartstein', 'MHARTSTE', '515.123.5555', DATE '2004-02-17', 'MK_MAN', 13000, NULL, 100, 20);
INSERT INTO employees VALUES (123, 'Susan', 'Mavris', 'SMAVRIS', '515.123.7777', DATE '2002-06-07', 'HR_REP', 6500, NULL, 101, 40);
INSERT INTO employees VALUES (124, 'Hermann', 'Baer', 'HBAER', '515.123.8888', DATE '2002-06-07', 'PR_REP', 10000, NULL, 101, 70);

COMMIT;
