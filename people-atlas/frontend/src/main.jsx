import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, ArrowDown, ArrowDownUp, ArrowUp, ArrowUpRight, ArrowUpRight as ArrowRight, BriefcaseBusiness, Building2, Check, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, Download, Ellipsis, Filter, LayoutDashboard, ListFilter, Mail, MapPin, MoreHorizontal, Plus, Search, Settings2, Sparkles, Users, X } from 'lucide-react';
import './styles.css';
import './global.css';

const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
const initials = (e) => `${e.first_name?.[0] || ''}${e.last_name?.[0] || ''}`.toUpperCase();
const fullName = (e) => `${e.first_name || ''} ${e.last_name || ''}`.trim();
const avatarColors = ['#e9dffb', '#d9edf5', '#fbe6dc', '#e2eee1', '#f5e6c9', '#e7e7f4', '#f6dfe6'];

async function api(url, options) {
  const response = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...options });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || body.detail || 'Something went wrong. Please try again.');
  }
  return response.status === 204 ? null : response.json();
}

function App() {
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [summary, setSummary] = useState({ total_people: 0, team_count: 0, avg_salary: 0, new_this_month: 0, office_count: 0, locations: [] });
  const [totalPeople, setTotalPeople] = useState(0);
  const [query, setQuery] = useState('');
  const [departmentFilter, setDepartmentFilter] = useState('all');
  const [sort, setSort] = useState({ key: 'employee_id', dir: 'asc' });
  const [selected, setSelected] = useState(null);
  const [modal, setModal] = useState(false);
  const [editing, setEditing] = useState(null);
  const [toast, setToast] = useState('');
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState('People');
  const [pageNum, setPageNum] = useState(1);
  const pageSize = 9;
  const requestSequence = useRef(0);

  const refresh = async () => {
    const requestId = ++requestSequence.current;
    const params = new URLSearchParams({ page: String(pageNum), pageSize: String(pageSize), sort: sort.key, dir: sort.dir });
    if (query.trim()) params.set('q', query.trim());
    if (departmentFilter !== 'all') params.set('department', departmentFilter);
    setLoading(true);
    try {
      const result = await api(`/api/employees?${params}`);
      if (requestId !== requestSequence.current) return;
      setEmployees(result.data); setTotalPeople(result.total);
      setSelected((current) => current ? result.data.find((p) => p.employee_id === current.employee_id) || current : null);
    } catch (error) { setToast(error.message); }
    finally { if (requestId === requestSequence.current) setLoading(false); }
  };
  const refreshOverview = async () => {
    try {
      const [depts, metrics] = await Promise.all([api('/api/departments'), api('/api/summary')]);
      setDepartments(depts); setSummary(metrics);
    } catch (error) { setToast(error.message); }
  };
  useEffect(() => { refreshOverview(); }, []);
  useEffect(() => { const timer = setTimeout(refresh, 220); return () => clearTimeout(timer); }, [query, departmentFilter, sort, pageNum]);
  useEffect(() => { if (!toast) return; const id = setTimeout(() => setToast(''), 3200); return () => clearTimeout(id); }, [toast]);

  const pages = Math.max(1, Math.ceil(totalPeople / pageSize));
  const visible = employees;
  const stats = { total: summary.total_people || 0, avg: summary.avg_salary || 0, depts: summary.team_count || 0, newThisMonth: summary.new_this_month || 0, offices: summary.office_count || 0 };

  const openCreate = () => { setEditing(null); setModal(true); };
  const saveEmployee = async (form) => {
    try {
      const saved = await api(editing ? `/api/employees/${editing.employee_id}` : '/api/employees', { method: editing ? 'PUT' : 'POST', body: JSON.stringify(form) });
      await refresh(); await refreshOverview(); setSelected(saved); setModal(false); setToast(editing ? 'Employee details updated' : 'Employee added to your team');
    } catch (error) { setToast(error.message); }
  };
  const deleteEmployee = async (employee) => {
    if (!window.confirm(`Remove ${fullName(employee)} from your directory?`)) return;
    try { await api(`/api/employees/${employee.employee_id}`, { method: 'DELETE' }); setSelected(null); await refresh(); await refreshOverview(); setToast(`${fullName(employee)} was removed`); }
    catch (error) { setToast(error.message); }
  };
  const exportCsv = () => {
    const fields = ['employee_id', 'first_name', 'last_name', 'email', 'job_id', 'salary', 'hire_date', 'department_name'];
    const csv = [fields.join(','), ...visible.map((e) => fields.map((f) => `"${String(e[f] ?? '').replaceAll('"', '""')}"`).join(','))].join('\n');
    const link = document.createElement('a'); link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); link.download = `people-atlas-page-${pageNum}.csv`; link.click(); URL.revokeObjectURL(link.href);
  };
  const changeSort = (key) => { setPageNum(1); setSort((current) => ({ key, dir: current.key === key && current.dir === 'asc' ? 'desc' : 'asc' })); };

  return <div className="app-shell">
    <aside className="sidebar glass-panel">
      <a className="brand" href="#home"><span className="brand-icon"><Sparkles size={17} strokeWidth={2.2}/></span><span>people<span className="brand-light">atlas</span></span></a>
      <div className="workspace-card"><div className="workspace-logo">A</div><div className="workspace-copy"><b>Atlas Studio</b><small>Workspace</small></div><ChevronDown size={15}/></div>
      <div className="nav-label">WORKSPACE</div>
      <nav className="nav-list">
        <button className={`nav-item ${page === 'Overview' ? 'active' : ''}`} onClick={() => setPage('Overview')}><LayoutDashboard size={17}/> Overview</button>
        <button className={`nav-item ${page === 'People' ? 'active' : ''}`} onClick={() => setPage('People')}><Users size={17}/> People <span className="nav-count">{totalPeople.toLocaleString()}</span></button>
        <button className={`nav-item ${page === 'Departments' ? 'active' : ''}`} onClick={() => setPage('Departments')}><Building2 size={17}/> Departments</button>
      </nav>
      <div className="sidebar-foot"><div className="upgrade-card"><div className="upgrade-mark"><Sparkles size={16}/></div><b>A little more room?</b><p>Bring your whole team together in one place.</p><button onClick={() => setToast('You’re already on the team plan ✨')}>Explore Atlas <ArrowUpRight size={13}/></button><span className="upgrade-orb orb-one"/><span className="upgrade-orb orb-two"/></div>
        <button className="nav-item muted"><CircleHelp size={17}/> Help & support</button><button className="nav-item muted"><Settings2 size={17}/> Settings</button>
        <div className="profile-row"><div className="profile-avatar">V</div><div><b>Venky Raj</b><small>Workspace admin</small></div><MoreHorizontal className="profile-more" size={17}/></div>
      </div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="breadcrumbs">Workspace <span>/</span> <b>{page}</b></div><div className="top-actions"><span className="live-chip"><i/> All systems lovely</span><button className="icon-button" aria-label="Help"><CircleHelp size={17}/></button><div className="top-avatar">V</div></div></header>
      <div className="content-wrap">
        <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-dot"/> YOUR PEOPLE, IN PERSPECTIVE</div><h1>{page === 'Departments' ? 'Departments' : page === 'Overview' ? 'Your team at a glance' : 'A better view of your people.'}</h1><p className="page-subtitle">A little more clarity for the people who make it all happen.</p></div><button className="primary-button" onClick={openCreate}><Plus size={17}/> Add a person</button></div>
        <section className="stats-grid">
          <StatCard icon={<Users size={17}/>} iconTone="lavender" label="Total people" value={stats.total.toLocaleString()} foot="Across your workspace" trend="↗" />
          <StatCard icon={<Building2 size={17}/>} iconTone="mint" label="Departments" value={stats.depts} foot="Teams working together" />
          <StatCard icon={<Activity size={17}/>} iconTone="peach" label="Average salary" value={money.format(stats.avg)} foot="Across your whole team" />
          <StatCard icon={<MapPin size={17}/>} iconTone="blue" label="Global offices" value={stats.offices} foot="Across 6 continents" />
        </section>

        <section className="global-card glass-panel"><div className="global-story"><div className="globe-art"><span className="globe-core"><i/><i/><i/><i/></span><span className="globe-orbit orbit-a"/><span className="globe-orbit orbit-b"/><span className="globe-pin pin-a"/><span className="globe-pin pin-b"/><span className="globe-pin pin-c"/><span className="globe-pin pin-d"/></div><div className="global-copy"><div className="eyebrow"><span className="eyebrow-dot"/> ONE TEAM, EVERY TIME ZONE</div><h2>Big world. One Atlas.</h2><p>A million colleagues building things together, from wherever the day begins.</p><div className="continent-pills"><span>Americas</span><span>Europe</span><span>Africa</span><span>Asia Pacific</span></div></div></div><div className="hub-panel"><div className="hub-heading"><b>GLOBAL PULSE</b><span>People by hub</span></div>{(summary.locations || []).length ? summary.locations.slice(0, 5).map((hub, index) => <div className="hub-row" key={hub.location}><span className={`hub-rank rank-${index + 1}`}>{String(index + 1).padStart(2, '0')}</span><span className="hub-name">{hub.location}</span><span className="hub-meter"><i style={{ width: `${Math.max(8, Number(hub.headcount) / Number(summary.locations[0].headcount) * 100)}%` }}/></span><b>{Number(hub.headcount).toLocaleString()}</b></div>) : <div className="hub-empty">Hubs will light up as people join.</div>}</div></section>

        <section className="directory-card glass-panel">
          <div className="section-heading"><div><div className="section-title-line"><h2>{page === 'Departments' ? 'Your departments' : 'People directory'}</h2><span className="count-pill">{totalPeople.toLocaleString()} people</span></div><p>Search across the whole company. Oracle brings back just this page.</p></div><button className="quiet-icon" aria-label="More options"><Ellipsis size={20}/></button></div>
          <div className="toolbar"><div className="search-box"><Search size={16}/><input value={query} onChange={(e) => { setQuery(e.target.value); setPageNum(1); }} placeholder="Search names, roles, departments…"/><kbd>⌘ K</kbd></div>
            <div className="toolbar-right"><div className="select-wrap"><Filter size={14}/><select value={departmentFilter} onChange={(e) => { setDepartmentFilter(e.target.value); setPageNum(1); }}><option value="all">All departments</option>{departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}</select><ChevronDown size={14}/></div><button className="outline-button" onClick={exportCsv}><Download size={15}/> Export page</button></div>
          </div>
          <div className="table-scroll"><table><thead><tr><th><button onClick={() => changeSort('employee_id')}>PERSON <ArrowDownUp size={13}/></button></th><th><button onClick={() => changeSort('job_id')}>ROLE <ArrowDownUp size={13}/></button></th><th><button onClick={() => changeSort('department_name')}>DEPARTMENT <ArrowDownUp size={13}/></button></th><th><button onClick={() => changeSort('hire_date')}>START DATE <ArrowDownUp size={13}/></button></th><th><button onClick={() => changeSort('salary')}>SALARY <ArrowDownUp size={13}/></button></th><th/></tr></thead>
            <tbody>{loading ? <tr><td className="empty-state" colSpan="6">Gathering your people…</td></tr> : visible.length ? visible.map((e) => <tr key={e.employee_id} className={selected?.employee_id === e.employee_id ? 'selected-row' : ''} onClick={() => setSelected(e)}><td><div className="person-cell"><span className="person-avatar" style={{ background: avatarColors[Number(e.employee_id) % avatarColors.length] }}>{initials(e)}</span><span className="person-copy"><b>{fullName(e)}</b><small>{e.email?.toLowerCase()} <span className="id-dot">·</span> #{e.employee_id}</small></span></div></td><td><span className="role-tag"><i/>{String(e.job_id || '').replaceAll('_', ' ')}</span></td><td><span className="department-cell"><span className={`dept-icon dept-${e.department_id % 5}`}><BriefcaseBusiness size={13}/></span>{e.department_name}</span></td><td className="date-cell">{new Date(`${e.hire_date}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}</td><td className="salary-cell">{money.format(e.salary)}</td><td><button className="row-more" onClick={(event) => { event.stopPropagation(); setSelected(e); }} aria-label="Open employee"><MoreHorizontal size={17}/></button></td></tr>) : <tr><td className="empty-state" colSpan="6"><span className="empty-icon"><Search size={19}/></span><b>No people found</b><span>Try another name or switch up your filters.</span><button onClick={() => { setQuery(''); setDepartmentFilter('all'); }}>Clear filters</button></td></tr>}</tbody></table></div>
          <div className="table-footer"><span>Showing <b>{totalPeople ? (pageNum - 1) * pageSize + 1 : 0}–{Math.min(pageNum * pageSize, totalPeople)}</b> of <b>{totalPeople.toLocaleString()}</b> people</span><div className="pagination"><button disabled={pageNum === 1} onClick={() => setPageNum(pageNum - 1)} aria-label="Previous"><ChevronLeft size={15}/></button><span>Page</span><input className="page-jump" type="number" min="1" max={pages} value={pageNum} onChange={(e) => setPageNum(Math.max(1, Math.min(pages, Number(e.target.value) || 1)))}/><span>of {pages.toLocaleString()}</span><button disabled={pageNum === pages} onClick={() => setPageNum(pageNum + 1)} aria-label="Next"><ChevronRight size={15}/></button></div></div>
        </section>
        <footer className="page-footer"><span>Made for the people behind the work <span className="footer-heart">♥</span></span><span><i/> Secure team directory <span className="footer-sep">·</span> Last synced just now</span></footer>
      </div>
    </main>

    {selected && <div className="drawer-scrim" onClick={() => setSelected(null)}><aside className="detail-drawer glass-panel" onClick={(e) => e.stopPropagation()}><div className="drawer-top"><span className="detail-label">PEOPLE PROFILE</span><button className="quiet-icon" onClick={() => setSelected(null)}><X size={18}/></button></div><div className="detail-hero"><span className="detail-avatar" style={{ background: avatarColors[Number(selected.employee_id) % avatarColors.length] }}>{initials(selected)}</span><h2>{fullName(selected)}</h2><div className="detail-role">{String(selected.job_id).replaceAll('_', ' ')} <span>·</span> {selected.department_name}</div><span className="status-chip"><i/> Active teammate</span></div><div className="detail-divider"/><div className="detail-section-label">THE DETAILS</div><DetailRow icon={<Mail size={16}/>} label="Email" value={selected.email?.toLowerCase() || '—'}/><DetailRow icon={<Building2 size={16}/>} label="Department" value={selected.department_name}/><DetailRow icon={<MapPin size={16}/>} label="Office" value={selected.location || '—'}/><DetailRow icon={<Clock3 size={16}/>} label="Joined" value={new Date(`${selected.hire_date}T00:00:00`).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })}/><div className="salary-highlight"><span>Annual salary</span><b>{money.format(selected.salary)}</b><small>Employee #{selected.employee_id}</small></div><div className="drawer-actions"><button className="outline-button" onClick={() => { setEditing(selected); setModal(true); }}><Settings2 size={15}/> Edit details</button><button className="delete-button" onClick={() => deleteEmployee(selected)}>Remove person</button></div></aside></div>}
    {modal && <EmployeeModal employee={editing} departments={departments} employees={employees} onClose={() => setModal(false)} onSave={saveEmployee}/>}
    {toast && <div className="toast"><span><Check size={15}/></span>{toast}<button onClick={() => setToast('')}><X size={14}/></button></div>}
  </div>;
}

function StatCard({ icon, iconTone, label, value, foot, trend }) { return <div className="stat-card glass-panel"><div className="stat-top"><span className={`stat-icon ${iconTone}`}>{icon}</span>{trend && <span className="trend-pill">{trend} 12.8%</span>}</div><div className="stat-label">{label}</div><div className="stat-value">{value}</div><div className="stat-foot">{foot}</div><span className="stat-glow"/></div>; }
function DetailRow({ icon, label, value }) { return <div className="detail-row"><span className="detail-row-icon">{icon}</span><div><small>{label}</small><b>{value}</b></div></div>; }

function EmployeeModal({ employee, departments, employees, onClose, onSave }) {
  const [form, setForm] = useState({ first_name: '', last_name: '', email: '', phone_number: '', job_id: '', salary: '', hire_date: new Date().toISOString().slice(0, 10), department_id: departments[0]?.department_id || '', manager_id: '', commission_pct: '', ...employee });
  const [saving, setSaving] = useState(false); const [error, setError] = useState('');
  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const submit = async (event) => { event.preventDefault(); setSaving(true); setError(''); try { await onSave(form); } catch (e) { setError(e.message); } finally { setSaving(false); } };
  return <div className="modal-scrim" onClick={onClose}><section className="employee-modal glass-panel" onClick={(e) => e.stopPropagation()}><div className="modal-top"><div><span className="eyebrow"><span className="eyebrow-dot"/> A NEW CHAPTER</span><h2>{employee ? 'A little update.' : 'Meet your new teammate.'}</h2><p>{employee ? 'Keep their place in your world up to date.' : 'Let’s make a little space for someone wonderful.'}</p></div><button className="quiet-icon" onClick={onClose}><X size={18}/></button></div><form onSubmit={submit}><div className="form-grid"><label>First name<input autoFocus required value={form.first_name || ''} onChange={(e) => update('first_name', e.target.value)} placeholder="e.g. Alex"/></label><label>Last name<input required value={form.last_name || ''} onChange={(e) => update('last_name', e.target.value)} placeholder="e.g. Morgan"/></label><label>Email address<input type="email" required value={form.email || ''} onChange={(e) => update('email', e.target.value)} placeholder="alex@company.com"/></label><label>Phone <span className="optional">OPTIONAL</span><input value={form.phone_number || ''} onChange={(e) => update('phone_number', e.target.value)} placeholder="+1 (555) 000-0000"/></label><label>Role / job code<input required maxLength={40} value={form.job_id || ''} onChange={(e) => update('job_id', e.target.value)} placeholder="e.g. PRODUCT_DESIGNER"/></label><label>Department<select required value={form.department_id || ''} onChange={(e) => update('department_id', e.target.value)}><option value="" disabled>Choose a department</option>{departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}</select></label><label>Annual salary<input type="number" min="0" required value={form.salary || ''} onChange={(e) => update('salary', e.target.value)} placeholder="e.g. 85000"/></label><label>Start date<input type="date" required value={String(form.hire_date || '').slice(0, 10)} onChange={(e) => update('hire_date', e.target.value)}/></label><label>Manager <span className="optional">OPTIONAL</span><select value={form.manager_id || ''} onChange={(e) => update('manager_id', e.target.value)}><option value="">No manager selected</option>{employees.filter((e) => e.employee_id !== employee?.employee_id).map((e) => <option key={e.employee_id} value={e.employee_id}>{fullName(e)}</option>)}</select></label><label>Commission <span className="optional">OPTIONAL</span><input type="number" min="0" max="1" step="0.01" value={form.commission_pct ?? ''} onChange={(e) => update('commission_pct', e.target.value)} placeholder="0.10"/></label></div>{error && <div className="form-error">{error}</div>}<div className="modal-bottom"><span><span className="required-dot">*</span> A few details keep things tidy.</span><div><button className="outline-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" disabled={saving}>{saving ? 'Saving…' : <>{employee ? 'Save changes' : 'Add to your people'} <ArrowRight size={15}/></>}</button></div></div></form></section></div>;
}

createRoot(document.getElementById('root')).render(<App/>);
