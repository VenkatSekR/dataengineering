import { useEffect, useState } from "react";
import {
  ArrowDownLeft,
  ArrowDownRight,
  ArrowUpRight,
  Banknote,
  BriefcaseBusiness,
  ChevronDown,
  CircleHelp,
  Clock3,
  Command,
  Database,
  FileClock,
  GitBranch,
  LayoutDashboard,
  LockKeyhole,
  Menu,
  MoreHorizontal,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  UsersRound,
  WalletCards,
  X,
  Zap,
} from "lucide-react";

type Overview = {
  project: string;
  environment: string;
  customer_data_loaded: boolean;
  domains: number;
  pipeline_mode: string;
  account_count: number;
  individuals: number;
  ledger_entries: number;
  transactions: number;
};

type Domain = { id: string; name: string; status: string };
type Account = {
  account_ref: string;
  owner_name: string;
  owner_refs: string | null;
  party_type: string;
  product_name: string;
  product_domain: string;
  account_type: string;
  currency_code: string;
  status: string;
  debits: number;
  credits: number;
  net_movement: number;
  entry_count: number;
};
type AccountTransaction = {
  transaction_ref: string;
  transaction_type: string;
  status: string;
  occurred_at: string;
  entry_side: "D" | "C";
  amount: number;
  currency_code: string;
  counterparty_accounts: string | null;
};
type Run = {
  domain: string;
  status: string;
  batch_id: string;
  input_rows: number;
  accepted_rows: number;
  rejected_rows: number;
};

const domainIcons = [Banknote, BriefcaseBusiness, Sparkles, ArrowUpRight];

function App() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [selectedAccountRef, setSelectedAccountRef] = useState("");
  const [accountTransactions, setAccountTransactions] = useState<AccountTransaction[]>([]);
  const [accountFilter, setAccountFilter] = useState("");
  const [accountBusy, setAccountBusy] = useState(false);
  const [apiState, setApiState] = useState<"connecting" | "online" | "offline">(
    "connecting",
  );
  const [menuOpen, setMenuOpen] = useState(false);

  async function refresh() {
    try {
      const [overviewResponse, domainsResponse, runsResponse, accountsResponse] =
        await Promise.all([
          fetch("/api/v1/overview"),
          fetch("/api/v1/domains"),
          fetch("/api/v1/pipeline-runs"),
          fetch("/api/v1/accounts"),
        ]);
      if (!overviewResponse.ok || !domainsResponse.ok || !runsResponse.ok || !accountsResponse.ok) {
        throw new Error("API request failed");
      }
      setOverview(await overviewResponse.json());
      setDomains(await domainsResponse.json());
      setRuns(await runsResponse.json());
      const accountRows: Account[] = await accountsResponse.json();
      setAccounts(accountRows);
      setSelectedAccountRef((current) =>
        accountRows.some((account) => account.account_ref === current)
          ? current
          : accountRows[0]?.account_ref ?? "",
      );
      setApiState("online");
    } catch {
      setApiState("offline");
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  useEffect(() => {
    if (!selectedAccountRef) {
      setAccountTransactions([]);
      return;
    }
    const controller = new AbortController();
    setAccountBusy(true);
    fetch(`/api/v1/accounts/${encodeURIComponent(selectedAccountRef)}/transactions?limit=50`, {
      signal: controller.signal,
    })
      .then((response) => {
        if (!response.ok) throw new Error("Account activity request failed");
        return response.json();
      })
      .then((rows: AccountTransaction[]) => setAccountTransactions(rows))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setAccountTransactions([]);
      })
      .finally(() => setAccountBusy(false));
    return () => controller.abort();
  }, [selectedAccountRef]);

  const successCount = runs.filter((run) => run.status === "success").length;
  const latestRun = [...runs].sort((a, b) =>
    b.batch_id.localeCompare(a.batch_id),
  )[0];
  const selectedAccount = accounts.find((account) => account.account_ref === selectedAccountRef);
  const visibleAccounts = accounts.filter((account) =>
    `${account.account_ref} ${account.owner_name} ${account.owner_refs} ${account.product_name}`
      .toLowerCase()
      .includes(accountFilter.toLowerCase()),
  );
  const money = (value: number, currency = "USD") =>
    new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: 2 }).format(value);

  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><span>p</span></div>
          <div className="brand-copy">
            <strong>peoplesphere</strong>
            <span>bank platform</span>
          </div>
          <button className="icon-button mobile-close" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18} /></button>
        </div>
        <div className="workspace-picker">
          <div className="workspace-avatar">PB</div>
          <div className="workspace-name"><strong>PeopleSphere Bank</strong><span>Development workspace</span></div>
          <ChevronDown size={15} />
        </div>

        <div className="nav-section-label">Workspace</div>
        <nav className="main-nav" aria-label="Main navigation">
          <a className="nav-item active" href="#overview"><LayoutDashboard size={17} /><span>Overview</span></a>
          <a className="nav-item" href="#domains"><Database size={17} /><span>Data domains</span><span className="nav-count">04</span></a>
          <a className="nav-item" href="#accounts"><WalletCards size={17} /><span>Accounts</span><span className="nav-count">{accounts.length.toString().padStart(2, "0")}</span></a>
          <a className="nav-item" href="#pipelines"><GitBranch size={17} /><span>Pipelines</span></a>
          <a className="nav-item" href="#activity"><FileClock size={17} /><span>Run history</span></a>
        </nav>
        <div className="nav-section-label nav-label-spaced">Manage</div>
        <nav className="main-nav">
          <a className="nav-item" href="/"><WalletCards size={17} /><span>Customer preview</span><ArrowUpRight size={13} /></a>
          <a className="nav-item" href="#governance"><ShieldCheck size={17} /><span>Governance</span><span className="soon">SOON</span></a>
          <a className="nav-item" href="#settings"><Settings2 size={17} /><span>Settings</span></a>
        </nav>

        <div className="sidebar-bottom">
          <div className="help-card">
            <div className="help-icon"><CircleHelp size={17} /></div>
            <div><strong>Building your foundation</strong><p>Connect a data source to get started.</p></div>
            <ArrowUpRight size={14} className="help-arrow" />
          </div>
          <div className="user-profile">
            <div className="user-avatar">V</div>
            <div className="user-copy"><strong>Developer</strong><span>Local environment</span></div>
            <MoreHorizontal size={18} />
          </div>
        </div>
      </aside>

      {menuOpen && <button className="mobile-backdrop" onClick={() => setMenuOpen(false)} aria-label="Close navigation" />}

      <main className="main-content" id="overview">
        <header className="topbar">
          <div className="breadcrumb"><button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={19} /></button><span>Workspace</span><span className="crumb-slash">/</span><strong>Overview</strong></div>
          <div className="topbar-actions">
            <div className={`connection-pill ${apiState}`}><span className="connection-dot" />{apiState === "online" ? "API connected" : apiState === "offline" ? "API offline" : "Connecting"}</div>
            <button className="icon-button top-icon" title="Search"><Search size={17} /></button>
            <button className="help-link"><CircleHelp size={16} /> Help</button>
            <div className="top-avatar">V</div>
          </div>
        </header>

        <div className="page-wrap">
          <section className="welcome-row">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> BANKING DATA PLATFORM <span className="dev-tag">DEV</span></div>
              <h1>Good evening<span className="period">.</span></h1>
              <p className="welcome-sub">Your banking data foundation, ready to take shape.</p>
            </div>
            <div className="welcome-actions">
              <button className="button button-secondary" onClick={() => void refresh()}><RefreshCw size={15} /> Refresh</button>
              <button className="button button-primary" onClick={() => setMenuOpen(true)}><Plus size={16} /> Explore workspace</button>
            </div>
          </section>

          <section className="notice-banner">
            <div className="notice-icon"><LockKeyhole size={17} /></div>
            <div className="notice-copy"><strong>Development environment · synthetic data only</strong><p>No real customer or financial data is connected. Keep sample data fictional while building.</p></div>
            <button className="notice-close" aria-label="Dismiss notice"><X size={16} /></button>
          </section>

          <section className="stats-grid" aria-label="Platform status">
            <article className="stat-card">
              <div className="stat-heading"><span>DATA DOMAINS</span><div className="stat-icon mint"><Database size={16} /></div></div>
              <div className="stat-number">{overview?.domains ?? 4}<span className="stat-unit"> domains</span></div>
              <div className="stat-foot"><span className="foot-muted">4 business areas configured</span></div>
            </article>
            <article className="stat-card">
              <div className="stat-heading"><span>PIPELINE RUNS</span><div className="stat-icon violet"><GitBranch size={16} /></div></div>
              <div className="stat-number">{runs.length.toString().padStart(2, "0")}<span className="stat-unit"> batches</span></div>
              <div className="stat-foot"><span className="status-dot neutral" />{runs.length ? `${successCount} completed successfully` : "No daily batches run yet"}</div>
            </article>
            <article className="stat-card">
              <div className="stat-heading"><span>INDIVIDUALS</span><div className="stat-icon blue"><UsersRound size={16} /></div></div>
              <div className="stat-number">{overview?.individuals ?? 0}<span className="stat-unit"> people</span></div>
              <div className="stat-foot"><span className="foot-muted">Synthetic customer profiles</span></div>
            </article>
            <article className="stat-card">
              <div className="stat-heading"><span>LEDGER ENTRIES</span><div className="stat-icon amber"><Banknote size={16} /></div></div>
              <div className="stat-number">{overview?.ledger_entries ?? 0}<span className="stat-unit"> entries</span></div>
              <div className="stat-foot"><span className="status-dot green" />Debit and credit activity</div>
            </article>
          </section>

          <section className="content-grid">
            <div className="panel domains-panel" id="domains">
              <div className="panel-header">
                <div><div className="panel-kicker">YOUR BANKING MODEL</div><h2>Data domains</h2><p className="panel-description">Four independent business areas. One connected foundation.</p></div>
                <button className="text-button">View model <ArrowUpRight size={14} /></button>
              </div>
              <div className="domain-list">
                {domains.map((domain, index) => {
                  const Icon = domainIcons[index] ?? Database;
                  const run = runs.find((item) => item.domain === domain.id);
                  return (
                    <div className="domain-row" key={domain.id}>
                      <div className={`domain-icon domain-${index}`}><Icon size={18} /></div>
                      <div className="domain-info"><strong>{domain.name}</strong><span>{domain.status === "foundation" ? "Schema foundation in progress" : domain.status}</span></div>
                      <div className="domain-tables"><span className="table-glyph" />Relational model</div>
                      <div className={`domain-status ${run?.status === "success" ? "status-ready" : ""}`}><span />{run?.status === "success" ? "Processed" : "Ready to build"}</div>
                      <button className="row-more" aria-label={`More about ${domain.name}`}><MoreHorizontal size={18} /></button>
                    </div>
                  );
                })}
                {!domains.length && <div className="empty-domain">Connect to the local API to view your domains.</div>}
              </div>
              <button className="add-domain" onClick={() => setMenuOpen(true)}><Plus size={15} /> Add a data source <span>Connect your first source</span><ArrowUpRight size={15} /></button>
            </div>

            <div className="right-column">
              <div className="panel pipeline-panel" id="pipelines">
                <div className="panel-header compact">
                  <div><div className="panel-kicker">DAILY OPERATIONS</div><h2>Pipeline health</h2></div>
                  <button className="icon-button" onClick={() => void refresh()} aria-label="Refresh pipeline health"><RefreshCw size={15} /></button>
                </div>
                <div className="pipeline-health">
                  <div className="health-mark"><Zap size={19} /></div>
                  <div className="health-text"><strong>{runs.length ? "Pipelines operational" : "Ready for first run"}</strong><span>{runs.length ? `${successCount} of ${runs.length} recent batches succeeded` : "Your four daily jobs will run in parallel"}</span></div>
                  <span className={`health-indicator ${runs.length ? "live" : ""}`} />
                </div>
                <div className="pipeline-meta">
                  <div><span>ORCHESTRATION</span><strong>Local parallel runner</strong></div>
                  <div><span>PROCESSING</span><strong>Stage → Clean → Load</strong></div>
                </div>
                <button className="run-button" onClick={() => setMenuOpen(true)}><Play size={14} fill="currentColor" /> Run daily pipelines <span className="run-hint">CLI</span></button>
                <div className="run-help">Load the 100-record practice feeds into Oracle with <code>python -m etl.run_daily --input-root etl/samples_100 --load-oracle</code>.</div>
              </div>

              <div className="panel latest-panel" id="activity">
                <div className="panel-header compact">
                  <div><div className="panel-kicker">LATEST ACTIVITY</div><h2>Recent runs</h2></div>
                  <button className="text-button">History <ArrowUpRight size={14} /></button>
                </div>
                {latestRun ? (
                  <div className="latest-run">
                    <div className={`run-status-icon ${latestRun.status}`}><Clock3 size={15} /></div>
                    <div className="latest-run-copy"><strong>{latestRun.domain.replace(/_/g, " ")}</strong><span>{latestRun.accepted_rows} accepted · {latestRun.rejected_rows} rejected</span></div>
                    <span className={`run-badge ${latestRun.status}`}>{latestRun.status}</span>
                  </div>
                ) : (
                  <div className="activity-empty">
                    <div className="activity-arrows"><ArrowDownLeft size={17} /><ArrowUpRight size={17} /></div>
                    <strong>Your activity will show up here</strong>
                    <span>Run your first daily batch to see status, counts and outcomes.</span>
                  </div>
                )}
                <div className="activity-footer"><span><span className={`tiny-dot ${apiState}`} />{apiState === "online" ? "Connected to local API" : apiState === "offline" ? "Local API not reachable" : "Checking local API"}</span><button onClick={() => void refresh()}>Refresh <RefreshCw size={12} /></button></div>
              </div>
            </div>
          </section>

          <section className="accounts-panel panel" id="accounts">
            <div className="panel-header accounts-panel-header">
              <div>
                <div className="panel-kicker">RELATIONAL BANKING DATA</div>
                <h2>Accounts &amp; ledger</h2>
                <p className="panel-description">Browse account ownership and inspect posted debit and credit activity.</p>
              </div>
              <label className="account-search">
                <Search size={15} />
                <input
                  aria-label="Search accounts"
                  placeholder="Search account or owner"
                  value={accountFilter}
                  onChange={(event) => setAccountFilter(event.target.value)}
                />
              </label>
            </div>

            <div className="table-scroll">
              <table className="accounts-table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Owner</th>
                    <th>Product</th>
                    <th>Type</th>
                    <th className="numeric-cell">Debits</th>
                    <th className="numeric-cell">Credits</th>
                    <th className="numeric-cell">Net movement</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleAccounts.map((account) => (
                    <tr
                      key={account.account_ref}
                      className={selectedAccountRef === account.account_ref ? "account-row selected" : "account-row"}
                      onClick={() => setSelectedAccountRef(account.account_ref)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          setSelectedAccountRef(account.account_ref);
                        }
                      }}
                      tabIndex={0}
                    >
                      <td><strong className="account-ref">{account.account_ref}</strong><span className="account-subref">{account.owner_refs || "Internal account"}</span></td>
                      <td>{account.owner_name}</td>
                      <td>{account.product_name}</td>
                      <td><span className={`account-type type-${account.account_type.toLowerCase()}`}>{account.account_type.toLowerCase()}</span></td>
                      <td className="numeric-cell">{money(account.debits, account.currency_code)}</td>
                      <td className="numeric-cell">{money(account.credits, account.currency_code)}</td>
                      <td className={`numeric-cell movement-cell ${account.net_movement >= 0 ? "movement-positive" : "movement-negative"}`}>{money(account.net_movement, account.currency_code)}</td>
                      <td><span className={`account-state ${account.status.toLowerCase()}`}><i />{account.status.toLowerCase()}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!accounts.length && (
                <div className="accounts-empty">
                  <WalletCards size={23} />
                  <strong>{apiState === "offline" ? "Oracle data is unavailable" : "No accounts found"}</strong>
                  <span>Check the API connection and Oracle credentials, then refresh.</span>
                </div>
              )}
              {accounts.length > 0 && !visibleAccounts.length && <div className="accounts-empty">No accounts match that search.</div>}
            </div>

            {selectedAccount && (
              <div className="account-detail">
                <div className="account-detail-heading">
                  <div>
                    <div className="panel-kicker">SELECTED ACCOUNT</div>
                    <h3>{selectedAccount.owner_name}<span>{selectedAccount.account_ref}</span></h3>
                  </div>
                  <div className="account-movement-value">
                    <span>NET LEDGER MOVEMENT</span>
                    <strong>{money(selectedAccount.net_movement, selectedAccount.currency_code)}</strong>
                  </div>
                </div>
                <div className="movement-note"><LockKeyhole size={14} /> Movement is credits minus debits. No opening balances are seeded, so this is not an available account balance.</div>

                <div className="ledger-heading">
                  <div><strong>Recent activity</strong><span>{selectedAccount.entry_count} ledger entries</span></div>
                  <span className="ledger-limit">Latest 50 entries</span>
                </div>
                {accountBusy ? (
                  <div className="ledger-empty">Loading ledger activity…</div>
                ) : accountTransactions.length ? (
                  <div className="table-scroll ledger-scroll">
                    <table className="ledger-table">
                      <thead><tr><th>Transaction</th><th>Date</th><th>Counterparty</th><th>Entry</th><th className="numeric-cell">Amount</th><th>Status</th></tr></thead>
                      <tbody>
                        {accountTransactions.map((transaction) => (
                          <tr key={`${transaction.transaction_ref}-${transaction.entry_side}`}>
                            <td><strong>{transaction.transaction_ref}</strong><span>{transaction.transaction_type.replace(/_/g, " ").toLowerCase()}</span></td>
                            <td>{new Date(transaction.occurred_at).toLocaleString()}</td>
                            <td>{transaction.counterparty_accounts || "—"}</td>
                            <td><span className={`entry-side side-${transaction.entry_side.toLowerCase()}`}>{transaction.entry_side === "D" ? <ArrowDownRight size={13} /> : <ArrowUpRight size={13} />}{transaction.entry_side === "D" ? "Debit" : "Credit"}</span></td>
                            <td className="numeric-cell">{money(transaction.amount, transaction.currency_code)}</td>
                            <td><span className="account-state posted"><i />{transaction.status.toLowerCase()}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="ledger-empty">No ledger entries for this account yet.</div>
                )}
              </div>
            )}
          </section>

          <section className="next-step-card" id="governance">
            <div className="next-step-symbol"><Command size={17} /></div>
            <div className="next-step-copy"><span>UP NEXT</span><strong>Build your first data pipeline</strong><p>Load a synthetic daily file, validate it, and publish your first curated batch.</p></div>
            <div className="next-step-right"><div className="step-progress"><span className="step-active" /><span /><span /><span /></div><button className="button button-dark" onClick={() => setMenuOpen(true)}>See getting started <ArrowUpRight size={14} /></button></div>
            <div className="next-step-spark"><Sparkles size={46} /></div>
          </section>

          <footer className="page-footer"><span>PeopleSphere Bank <span className="footer-sep">·</span> Foundation v0.1</span><span><span className="footer-api"><span className={`tiny-dot ${apiState}`} />{apiState === "online" ? "Local API healthy" : "Local development"}</span><span className="footer-sep">·</span> AWS-ready architecture <ArrowUpRight size={11} /></span></footer>
        </div>
      </main>
      {menuOpen && (
        <div className="quick-modal-backdrop" onClick={() => setMenuOpen(false)}>
          <div className="quick-modal" onClick={(event) => event.stopPropagation()}>
            <button className="icon-button modal-close" onClick={() => setMenuOpen(false)} aria-label="Close"><X size={17} /></button>
            <div className="modal-icon"><GitBranch size={20} /></div>
            <div className="panel-kicker">LOCAL DEVELOPMENT</div>
            <h2>Ready to build your first pipeline?</h2>
            <p>From the project directory, run the 100-record practice feeds through validation and load accepted rows to Oracle.</p>
            <pre>python -m etl.run_daily --input-root etl/samples_100 --load-oracle</pre>
            <button className="button button-primary modal-done" onClick={() => setMenuOpen(false)}>Got it <ArrowDownLeft size={14} /></button>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
