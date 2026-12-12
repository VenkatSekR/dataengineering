import express from 'express';
import path from 'node:path';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import oracledb from 'oracledb';

try {
  const envText = readFileSync(path.resolve('.env'), 'utf8');
  for (const line of envText.split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (match && process.env[match[1]] === undefined) process.env[match[1]] = match[2].replace(/^(["'])(.*)\1$/, '$2');
  }
} catch (error) { if (error.code !== 'ENOENT') throw error; }

const app = express();
const port = Number(process.env.PORT || 3001);
app.use(express.json());

const departments = [
  { department_id: 10, department_name: 'Administration', location: 'New York, USA' },
  { department_id: 20, department_name: 'Marketing', location: 'New York, USA' },
  { department_id: 30, department_name: 'Purchasing', location: 'Seattle, USA' },
  { department_id: 40, department_name: 'Human Resources', location: 'Toronto, Canada' },
  { department_id: 50, department_name: 'Shipping', location: 'Seattle, USA' },
  { department_id: 60, department_name: 'IT', location: 'Southlake, USA' },
  { department_id: 70, department_name: 'Public Relations', location: 'Toronto, Canada' },
  { department_id: 80, department_name: 'Sales', location: 'Oxford, UK' },
  { department_id: 90, department_name: 'Executive', location: 'Seattle, USA' },
  { department_id: 100, department_name: 'Finance', location: 'Seattle, USA' },
  { department_id: 110, department_name: 'Engineering East', location: 'Berlin, Germany' },
  { department_id: 120, department_name: 'Engineering West', location: 'London, UK' },
  { department_id: 130, department_name: 'Customer Success', location: 'Mumbai, India' },
  { department_id: 140, department_name: 'Data & AI', location: 'Bengaluru, India' },
  { department_id: 150, department_name: 'Product', location: 'Tokyo, Japan' },
  { department_id: 160, department_name: 'Operations APAC', location: 'Singapore' },
  { department_id: 170, department_name: 'Design', location: 'Sydney, Australia' },
  { department_id: 180, department_name: 'Partnerships', location: 'São Paulo, Brazil' },
  { department_id: 190, department_name: 'Sales LATAM', location: 'Mexico City, Mexico' },
  { department_id: 200, department_name: 'People Operations', location: 'Nairobi, Kenya' },
  { department_id: 210, department_name: 'Security', location: 'Dubai, UAE' },
  { department_id: 220, department_name: 'Research', location: 'Vancouver, Canada' },
  { department_id: 230, department_name: 'Revenue Operations', location: 'Paris, France' },
  { department_id: 240, department_name: 'Logistics', location: 'Seoul, South Korea' },
];

let people = [
  { employee_id: 100, first_name: 'Steven', last_name: 'King', email: 'SKING', phone_number: '515.123.4567', hire_date: '2003-06-17', job_id: 'AD_PRES', salary: 24000, commission_pct: null, manager_id: null, department_id: 90 },
  { employee_id: 101, first_name: 'Neena', last_name: 'Kochhar', email: 'NKOCHHAR', phone_number: '515.123.4568', hire_date: '2005-09-21', job_id: 'AD_VP', salary: 17000, commission_pct: null, manager_id: 100, department_id: 90 },
  { employee_id: 102, first_name: 'Lex', last_name: 'De Haan', email: 'LDEHAAN', phone_number: '515.123.4569', hire_date: '2001-01-13', job_id: 'AD_VP', salary: 17000, commission_pct: null, manager_id: 100, department_id: 90 },
  { employee_id: 103, first_name: 'Alexander', last_name: 'Hunold', email: 'AHUNOLD', phone_number: '590.423.4567', hire_date: '2006-01-03', job_id: 'IT_PROG', salary: 9000, commission_pct: null, manager_id: 102, department_id: 60 },
  { employee_id: 104, first_name: 'Bruce', last_name: 'Ernst', email: 'BERNST', phone_number: '590.423.4568', hire_date: '2007-05-21', job_id: 'IT_PROG', salary: 6000, commission_pct: null, manager_id: 103, department_id: 60 },
  { employee_id: 105, first_name: 'David', last_name: 'Austin', email: 'DAUSTIN', phone_number: '590.423.4569', hire_date: '2005-06-25', job_id: 'IT_PROG', salary: 4800, commission_pct: null, manager_id: 103, department_id: 60 },
  { employee_id: 106, first_name: 'Valli', last_name: 'Pataballa', email: 'VPATABAL', phone_number: '590.423.4560', hire_date: '2006-02-05', job_id: 'IT_PROG', salary: 4800, commission_pct: null, manager_id: 103, department_id: 60 },
  { employee_id: 107, first_name: 'Diana', last_name: 'Lorentz', email: 'DLORENTZ', phone_number: '590.423.5567', hire_date: '2007-02-07', job_id: 'IT_PROG', salary: 4200, commission_pct: null, manager_id: 103, department_id: 60 },
  { employee_id: 108, first_name: 'Nancy', last_name: 'Greenberg', email: 'NGREENBE', phone_number: '515.124.4569', hire_date: '2002-08-17', job_id: 'FI_MGR', salary: 12008, commission_pct: null, manager_id: 101, department_id: 100 },
  { employee_id: 109, first_name: 'Daniel', last_name: 'Faviet', email: 'DFAVIET', phone_number: '515.124.4169', hire_date: '2002-08-16', job_id: 'FI_ACCOUNT', salary: 9000, commission_pct: null, manager_id: 108, department_id: 100 },
  { employee_id: 110, first_name: 'John', last_name: 'Chen', email: 'JCHEN', phone_number: '515.124.4269', hire_date: '2005-09-28', job_id: 'FI_ACCOUNT', salary: 8200, commission_pct: null, manager_id: 108, department_id: 100 },
  { employee_id: 111, first_name: 'Ismael', last_name: 'Sciarra', email: 'ISCIARRA', phone_number: '515.124.4369', hire_date: '2005-09-30', job_id: 'FI_ACCOUNT', salary: 7700, commission_pct: null, manager_id: 108, department_id: 100 },
  { employee_id: 112, first_name: 'Jose Manuel', last_name: 'Urman', email: 'JMURMAN', phone_number: '515.124.4469', hire_date: '2006-03-07', job_id: 'FI_ACCOUNT', salary: 7800, commission_pct: null, manager_id: 108, department_id: 100 },
  { employee_id: 113, first_name: 'Luis', last_name: 'Popp', email: 'LPOPP', phone_number: '515.124.4567', hire_date: '2007-12-07', job_id: 'FI_ACCOUNT', salary: 6900, commission_pct: null, manager_id: 108, department_id: 100 },
  { employee_id: 114, first_name: 'Den', last_name: 'Raphaely', email: 'DRAPHEAL', phone_number: '515.127.4561', hire_date: '2002-12-07', job_id: 'PU_MAN', salary: 11000, commission_pct: null, manager_id: 100, department_id: 30 },
  { employee_id: 115, first_name: 'Alexander', last_name: 'Khoo', email: 'AKHOO', phone_number: '515.127.4562', hire_date: '2003-05-18', job_id: 'PU_CLERK', salary: 3100, commission_pct: null, manager_id: 114, department_id: 30 },
  { employee_id: 116, first_name: 'Shelli', last_name: 'Baida', email: 'SBAIDA', phone_number: '515.127.4563', hire_date: '2005-12-24', job_id: 'PU_CLERK', salary: 2900, commission_pct: null, manager_id: 114, department_id: 30 },
  { employee_id: 117, first_name: 'Michael', last_name: 'Tobias', email: 'MTOBIAS', phone_number: '515.127.4564', hire_date: '2005-07-24', job_id: 'PU_CLERK', salary: 2800, commission_pct: null, manager_id: 114, department_id: 30 },
  { employee_id: 118, first_name: 'Kevin', last_name: 'Mourgos', email: 'KMOURGOS', phone_number: '515.127.4565', hire_date: '2007-11-16', job_id: 'ST_MAN', salary: 5800, commission_pct: null, manager_id: 100, department_id: 50 },
  { employee_id: 119, first_name: 'Julia', last_name: 'Nayer', email: 'JNAYER', phone_number: '515.127.4566', hire_date: '2005-07-16', job_id: 'ST_CLERK', salary: 3200, commission_pct: null, manager_id: 118, department_id: 50 },
  { employee_id: 120, first_name: 'Jennifer', last_name: 'Whalen', email: 'JWHALEN', phone_number: '515.123.4444', hire_date: '2003-09-17', job_id: 'AD_ASST', salary: 4400, commission_pct: null, manager_id: 101, department_id: 10 },
  { employee_id: 121, first_name: 'Pat', last_name: 'Fay', email: 'PFAY', phone_number: '603.123.6666', hire_date: '2005-08-17', job_id: 'MK_REP', salary: 6000, commission_pct: null, manager_id: 122, department_id: 20 },
  { employee_id: 122, first_name: 'Michael', last_name: 'Hartstein', email: 'MHARTSTE', phone_number: '515.123.5555', hire_date: '2004-02-17', job_id: 'MK_MAN', salary: 13000, commission_pct: null, manager_id: 100, department_id: 20 },
  { employee_id: 123, first_name: 'Susan', last_name: 'Mavris', email: 'SMAVRIS', phone_number: '515.123.7777', hire_date: '2002-06-07', job_id: 'HR_REP', salary: 6500, commission_pct: null, manager_id: 101, department_id: 40 },
  { employee_id: 124, first_name: 'Hermann', last_name: 'Baer', email: 'HBAER', phone_number: '515.123.8888', hire_date: '2002-06-07', job_id: 'PR_REP', salary: 10000, commission_pct: null, manager_id: 101, department_id: 70 },
];

const dbConfigured = Boolean(process.env.ORACLE_USER && process.env.ORACLE_PASSWORD && process.env.ORACLE_CONNECT_STRING);
let oracleReady = false;
async function initOracle() {
  if (!dbConfigured) return;
  try {
    await oracledb.createPool({ user: process.env.ORACLE_USER, password: process.env.ORACLE_PASSWORD, connectString: process.env.ORACLE_CONNECT_STRING, poolMin: 1, poolMax: 5, poolIncrement: 1 });
    oracleReady = true;
    console.log('Oracle connection pool ready');
  } catch (error) {
    console.error('Oracle unavailable; running with in-memory sample data:', error.message);
  }
}
const normalize = (row) => Object.fromEntries(Object.entries(row).map(([key, value]) => [key.toLowerCase(), value instanceof Date ? value.toISOString().slice(0, 10) : value]));
async function query(sql, binds = [], options = {}) {
  const connection = await oracledb.getConnection();
  try { return await connection.execute(sql, binds, { outFormat: oracledb.OUT_FORMAT_OBJECT, ...options }); }
  finally { await connection.close(); }
}
const employeeSelect = `SELECT e.employee_id, e.first_name, e.last_name, e.email, e.phone_number, TO_CHAR(e.hire_date, 'YYYY-MM-DD') AS hire_date, e.job_id, e.salary, e.commission_pct, e.manager_id, e.department_id, d.department_name, d.location FROM employees e LEFT JOIN departments d ON e.department_id = d.department_id`;
const employeeColumns = ["e.first_name || ' ' || e.last_name", 'e.employee_id', 'e.first_name', 'e.last_name', 'e.email', 'e.job_id', 'd.department_name', 'd.location'];
async function employeeById(id) {
  if (oracleReady) {
    const result = await query(`${employeeSelect} WHERE e.employee_id = :id`, { id });
    return result.rows[0] ? normalize(result.rows[0]) : null;
  }
  const person = people.find((item) => item.employee_id === id);
  return person ? { ...person, department_name: departments.find((d) => d.department_id === person.department_id)?.department_name ?? 'Unassigned', location: departments.find((d) => d.department_id === person.department_id)?.location ?? '—' } : null;
}
async function employeePage({ q = '', departmentId = '', page = 1, pageSize = 9, sort = 'employee_id', dir = 'asc' }) {
  if (oracleReady) {
    const filters = [];
    const binds = {};
    if (q) {
      filters.push(`(${employeeColumns.map((column) => `LOWER(TO_CHAR(${column})) LIKE :search`).join(' OR ')})`);
      binds.search = `%${q.toLowerCase()}%`;
    }
    if (departmentId) { filters.push('e.department_id = :department'); binds.department = Number(departmentId); }
    const where = filters.length ? `WHERE ${filters.join(' AND ')}` : '';
    const total = Number((await query(`SELECT COUNT(*) AS TOTAL FROM employees e LEFT JOIN departments d ON e.department_id = d.department_id ${where}`, binds)).rows[0].TOTAL);
    const orderColumns = { employee_id: 'e.employee_id', first_name: 'e.first_name', last_name: 'e.last_name', job_id: 'e.job_id', department_name: 'd.department_name', location: 'd.location', hire_date: 'e.hire_date', salary: 'e.salary' };
    const order = orderColumns[sort] || 'e.employee_id';
    const direction = dir === 'desc' ? 'DESC' : 'ASC';
    const offset = (page - 1) * pageSize;
    const result = await query(`${employeeSelect} ${where} ORDER BY ${order} ${direction}, e.employee_id ASC OFFSET :offset ROWS FETCH NEXT :pageSize ROWS ONLY`, { ...binds, offset, pageSize });
    return { data: result.rows.map(normalize), total, page, pageSize };
  }
  const qNorm = q.toLowerCase();
  const rows = people.map((person) => ({ ...person, department_name: departments.find((d) => d.department_id === person.department_id)?.department_name ?? 'Unassigned', location: departments.find((d) => d.department_id === person.department_id)?.location ?? '—' }))
    .filter((e) => (!qNorm || [e.first_name, e.last_name, e.email, e.job_id, e.department_name, e.location, e.employee_id].some((value) => String(value ?? '').toLowerCase().includes(qNorm))) && (!departmentId || String(e.department_id) === departmentId));
  const sortKey = ['first_name', 'last_name', 'job_id', 'department_name', 'location', 'hire_date', 'salary'].includes(sort) ? sort : 'employee_id';
  rows.sort((a, b) => { const av = a[sortKey] ?? ''; const bv = b[sortKey] ?? ''; const cmp = typeof av === 'number' ? av - bv : String(av).localeCompare(String(bv)); return cmp * (dir === 'desc' ? -1 : 1); });
  return { data: rows.slice((page - 1) * pageSize, page * pageSize), total: rows.length, page, pageSize };
}
app.get('/api/health', (_req, res) => res.json({ status: 'ok', database: oracleReady ? 'oracle' : 'sample', departments: departments.length }));
app.get('/api/departments', async (_req, res) => {
  try {
    const rows = oracleReady ? (await query('SELECT department_id, department_name, location FROM departments ORDER BY department_name')).rows.map(normalize) : departments;
    res.json(rows);
  } catch (error) { res.status(500).json({ error: error.message }); }
});
app.get('/api/summary', async (_req, res) => {
  try {
    if (oracleReady) {
      const totals = normalize((await query(`SELECT COUNT(*) AS TOTAL_PEOPLE, COUNT(DISTINCT e.department_id) AS TEAM_COUNT, ROUND(AVG(e.salary)) AS AVG_SALARY,
        SUM(CASE WHEN e.hire_date >= TRUNC(SYSDATE, 'MM') THEN 1 ELSE 0 END) AS NEW_THIS_MONTH, COUNT(DISTINCT d.location) AS OFFICE_COUNT
        FROM employees e LEFT JOIN departments d ON e.department_id = d.department_id`)).rows[0]);
      const locations = (await query(`SELECT d.location, COUNT(*) AS headcount FROM employees e JOIN departments d ON e.department_id = d.department_id GROUP BY d.location ORDER BY headcount DESC FETCH FIRST 6 ROWS ONLY`)).rows.map(normalize);
      return res.json({ ...totals, locations });
    }
    const salary = people.reduce((sum, person) => sum + Number(person.salary || 0), 0);
    const locationCounts = departments.map((dept) => ({ location: dept.location, headcount: people.filter((person) => person.department_id === dept.department_id).length })).filter((item) => item.headcount).sort((a, b) => b.headcount - a.headcount).slice(0, 6);
    res.json({ total_people: people.length, team_count: new Set(people.map((e) => e.department_id)).size, avg_salary: people.length ? Math.round(salary / people.length) : 0, new_this_month: 0, office_count: new Set(departments.map((d) => d.location)).size, locations: locationCounts });
  } catch (error) { res.status(500).json({ error: error.message }); }
});
app.get('/api/employees', async (req, res) => {
  try {
    const page = Math.max(1, Number.parseInt(req.query.page, 10) || 1);
    const pageSize = Math.min(100, Math.max(1, Number.parseInt(req.query.pageSize, 10) || 9));
    const q = String(req.query.q || '').trim().slice(0, 100);
    const departmentId = req.query.department && /^\d+$/.test(String(req.query.department)) ? String(req.query.department) : '';
    res.json(await employeePage({ q, departmentId, page, pageSize, sort: String(req.query.sort || 'employee_id'), dir: String(req.query.dir || 'asc') }));
  } catch (error) { res.status(500).json({ error: error.message }); }
});
app.post('/api/employees', async (req, res) => {
  const input = req.body;
  const required = ['first_name', 'last_name', 'email', 'job_id', 'hire_date', 'department_id'];
  if (required.some((key) => !input[key]) || !Number.isFinite(Number(input.salary))) return res.status(400).json({ error: 'Name, email, role, hire date, department, and a valid salary are required.' });
  if (String(input.job_id).length > 40) return res.status(400).json({ error: 'Role / job code must be 40 characters or fewer.' });
  try {
    let id;
    if (oracleReady) {
      id = Number(input.employee_id) || Number((await query('SELECT NVL(MAX(employee_id), 0) + 1 AS NEXT_ID FROM employees')).rows[0].NEXT_ID);
      await query(`INSERT INTO employees (employee_id, first_name, last_name, email, phone_number, hire_date, job_id, salary, commission_pct, manager_id, department_id)
        VALUES (:id, :first_name, :last_name, :email, :phone, TO_DATE(:hire_date, 'YYYY-MM-DD'), :job_id, :salary, :commission, :manager, :department)`, { id, first_name: input.first_name, last_name: input.last_name, email: input.email.toUpperCase(), phone: input.phone_number || null, hire_date: input.hire_date, job_id: input.job_id.toUpperCase(), salary: Number(input.salary), commission: input.commission_pct === '' ? null : input.commission_pct, manager: input.manager_id || null, department: Number(input.department_id) }, { autoCommit: true });
    } else {
      id = Number(input.employee_id) || Math.max(people.reduce((max, p) => Math.max(max, p.employee_id), 0) + 1, 200);
      if (people.some((p) => p.employee_id === id)) return res.status(409).json({ error: `Employee ${id} already exists.` });
      people.push({ employee_id: id, first_name: input.first_name, last_name: input.last_name, email: input.email.toUpperCase(), phone_number: input.phone_number || null, hire_date: input.hire_date, job_id: input.job_id.toUpperCase(), salary: Number(input.salary), commission_pct: input.commission_pct ? Number(input.commission_pct) : null, manager_id: input.manager_id ? Number(input.manager_id) : null, department_id: Number(input.department_id) });
    }
    res.status(201).json(await employeeById(id));
  } catch (error) { res.status(500).json({ error: error.message }); }
});
app.put('/api/employees/:id', async (req, res) => {
  const id = Number(req.params.id); const input = req.body;
  if (!input.first_name || !input.last_name || !input.email || !input.job_id || !input.hire_date || !Number.isFinite(Number(input.salary))) return res.status(400).json({ error: 'Name, email, role, hire date, and a valid salary are required.' });
  if (String(input.job_id).length > 40) return res.status(400).json({ error: 'Role / job code must be 40 characters or fewer.' });
  try {
    if (oracleReady) {
      await query(`UPDATE employees SET first_name=:first_name, last_name=:last_name, email=:email, phone_number=:phone, hire_date=TO_DATE(:hire_date, 'YYYY-MM-DD'), job_id=:job_id, salary=:salary, commission_pct=:commission, manager_id=:manager, department_id=:department WHERE employee_id=:id`, { id, first_name: input.first_name, last_name: input.last_name, email: input.email.toUpperCase(), phone: input.phone_number || null, hire_date: input.hire_date, job_id: input.job_id.toUpperCase(), salary: Number(input.salary), commission: input.commission_pct === '' ? null : input.commission_pct, manager: input.manager_id || null, department: Number(input.department_id) }, { autoCommit: true });
    } else {
      const index = people.findIndex((person) => person.employee_id === id);
      if (index < 0) return res.status(404).json({ error: 'Employee not found.' });
      people[index] = { ...people[index], ...input, employee_id: id, department_id: Number(input.department_id), salary: Number(input.salary), commission_pct: input.commission_pct ? Number(input.commission_pct) : null, manager_id: input.manager_id ? Number(input.manager_id) : null, email: input.email.toUpperCase(), job_id: input.job_id.toUpperCase() };
    }
    const employee = await employeeById(id);
    if (!employee) return res.status(404).json({ error: 'Employee not found.' });
    res.json(employee);
  } catch (error) { res.status(500).json({ error: error.message }); }
});
app.delete('/api/employees/:id', async (req, res) => {
  const id = Number(req.params.id);
  try {
    if (oracleReady) await query('DELETE FROM employees WHERE employee_id=:id', { id }, { autoCommit: true });
    else { people = people.filter((person) => person.employee_id !== id); }
    res.status(204).end();
  } catch (error) { res.status(500).json({ error: error.message }); }
});

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const distPath = path.join(__dirname, '..', 'dist');
app.use(express.static(distPath));
app.get('*', (_req, res) => res.sendFile(path.join(distPath, 'index.html'), (error) => { if (error) res.status(404).send('Run the Vite dev server or build the frontend first.'); }));
initOracle().finally(() => app.listen(port, '127.0.0.1', () => console.log(`People Atlas API listening on http://localhost:${port}`)));
