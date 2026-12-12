import { useEffect, useMemo, useState } from "react";
import {
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  Bell,
  ChevronDown,
  CircleHelp,
  Download,
  Eye,
  EyeOff,
  Gift,
  Landmark,
  LockKeyhole,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  WalletCards,
} from "lucide-react";

type Customer = { party_ref: string; first_name: string; last_name: string };
type CustomerSummary = Customer & {
  accounts: number;
  deposit_balance: number;
  loan_outstanding: number;
  rewards_points: number;
};
type Account = {
  account_ref: string;
  owner_name: string;
  owner_refs: string | null;
  product_name: string;
  account_type: string;
  currency_code: string;
  status: string;
  debits: number;
  credits: number;
  net_movement: number;
  current_balance: number | null;
  balance_label: string;
  entry_count: number;
};
type Activity = {
  transaction_ref: string;
  transaction_type: string;
  status: string;
  occurred_at: string;
  entry_side: "D" | "C";
  amount: number;
  currency_code: string;
  counterparty_accounts: string | null;
};
type RewardEvent = {
  event_ref: string;
  event_type: string;
  points_delta: number;
  occurred_at: string;
  program_name: string;
};
type PortalTab = "overview" | "accounts" | "activity" | "rewards";

const money = (amount: number, currency = "USD") =>
  new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: 2 }).format(amount);

function CustomerPortal() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [customerRef, setCustomerRef] = useState("");
  const [customer, setCustomer] = useState<CustomerSummary | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [rewards, setRewards] = useState<RewardEvent[]>([]);
  const [activeAccountRef, setActiveAccountRef] = useState("");
  const [tab, setTab] = useState<PortalTab>("overview");
  const [activitySearch, setActivitySearch] = useState("");
  const [activityType, setActivityType] = useState<"all" | "D" | "C">("all");
  const [hideBalances, setHideBalances] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/v1/customers", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Customer demo data is unavailable.");
        return response.json() as Promise<Customer[]>;
      })
      .then((rows) => {
        setCustomers(rows);
        const saved = localStorage.getItem("peoplebank-demo-customer");
        setCustomerRef(rows.some((row) => row.party_ref === saved) ? saved! : rows[0]?.party_ref ?? "");
      })
      .catch((fetchError: unknown) => {
        if (fetchError instanceof DOMException && fetchError.name === "AbortError") return;
        setError(fetchError instanceof Error ? fetchError.message : "Unable to load customer data.");
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!customerRef) return;
    localStorage.setItem("peoplebank-demo-customer", customerRef);
    const controller = new AbortController();
    setBusy(true);
    setError("");
    Promise.all([
      fetch(`/api/v1/customers/${encodeURIComponent(customerRef)}`, { signal: controller.signal }),
      fetch(`/api/v1/customers/${encodeURIComponent(customerRef)}/accounts`, { signal: controller.signal }),
      fetch(`/api/v1/customers/${encodeURIComponent(customerRef)}/rewards`, { signal: controller.signal }),
    ])
      .then(async ([summaryResponse, accountsResponse, rewardsResponse]) => {
        if (!summaryResponse.ok || !accountsResponse.ok || !rewardsResponse.ok) {
          throw new Error("Could not load this customer’s accounts.");
        }
        const [summary, accountRows, rewardRows] = await Promise.all([
          summaryResponse.json() as Promise<CustomerSummary>,
          accountsResponse.json() as Promise<Account[]>,
          rewardsResponse.json() as Promise<RewardEvent[]>,
        ]);
        setCustomer(summary);
        setAccounts(accountRows);
        setRewards(rewardRows);
        setActiveAccountRef((current) =>
          accountRows.some((account) => account.account_ref === current)
            ? current
            : accountRows[0]?.account_ref ?? "",
        );
      })
      .catch((fetchError: unknown) => {
        if (fetchError instanceof DOMException && fetchError.name === "AbortError") return;
        setError(fetchError instanceof Error ? fetchError.message : "Unable to load customer data.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [customerRef, reloadKey]);

  useEffect(() => {
    if (!customerRef || !activeAccountRef) {
      setActivity([]);
      return;
    }
    const controller = new AbortController();
    fetch(
      `/api/v1/customers/${encodeURIComponent(customerRef)}/accounts/${encodeURIComponent(activeAccountRef)}/transactions?limit=100`,
      { signal: controller.signal },
    )
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load account activity.");
        return response.json() as Promise<Activity[]>;
      })
      .then(setActivity)
      .catch((fetchError: unknown) => {
        if (fetchError instanceof DOMException && fetchError.name === "AbortError") return;
        setActivity([]);
      });
    return () => controller.abort();
  }, [customerRef, activeAccountRef, reloadKey]);

  const filteredActivity = useMemo(() => activity.filter((item) => {
    const matchesType = activityType === "all" || item.entry_side === activityType;
    const matchesSearch = `${item.transaction_ref} ${item.transaction_type} ${item.counterparty_accounts ?? ""}`
      .toLowerCase()
      .includes(activitySearch.toLowerCase());
    return matchesType && matchesSearch;
  }), [activity, activitySearch, activityType]);
  const latestActivity = [...activity].slice(0, 5);

  function exportStatement() {
    const header = ["date", "transaction_ref", "type", "direction", "amount", "currency", "counterparty"];
    const values = filteredActivity.map((item) => [
      item.occurred_at,
      item.transaction_ref,
      item.transaction_type,
      item.entry_side === "D" ? "debit" : "credit",
      item.amount.toFixed(2),
      item.currency_code,
      item.counterparty_accounts ?? "",
    ]);
    const csv = [header, ...values].map((row) => row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${activeAccountRef || "account"}-statement.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const tabs: { id: PortalTab; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "accounts", label: "Accounts" },
    { id: "activity", label: "Activity" },
    { id: "rewards", label: "Rewards" },
  ];

  return (
    <div className="customer-shell">
      <header className="customer-topbar">
        <a className="customer-brand" href="/" aria-label="PeopleSphere Bank home">
          <span className="customer-brand-mark">p</span>
          <span><strong>peoplesphere</strong><small>PERSONAL BANKING</small></span>
        </a>
        <nav className="customer-nav" aria-label="Customer navigation">
          {tabs.map((item) => (
            <button key={item.id} className={tab === item.id ? "customer-nav-item active" : "customer-nav-item"} onClick={() => setTab(item.id)}>
              {item.label}
            </button>
          ))}
        </nav>
        <div className="customer-actions">
          <span className="demo-mode-pill"><i /> LOCAL DEMO</span>
          <button className="customer-icon-button" aria-label="Go to recent activity" title="Recent activity" onClick={() => setTab("activity")}><Bell size={17} /><i /></button>
          <div className="customer-profile-picker">
            <span className="customer-avatar">{customer?.first_name.slice(0, 1) ?? "P"}</span>
            <select aria-label="Choose demo customer" value={customerRef} onChange={(event) => setCustomerRef(event.target.value)}>
              {customers.map((item) => <option key={item.party_ref} value={item.party_ref}>{item.first_name} {item.last_name}</option>)}
            </select>
            <ChevronDown size={14} />
          </div>
          <a className="staff-link" href="/admin">Staff view <ArrowUpRight size={13} /></a>
        </div>
      </header>

      <main className="customer-main">
        <div className="customer-welcome-row">
          <div>
            <div className="customer-eyebrow"><span /> YOUR FINANCIAL SPACE</div>
            <h1>{customer ? `Welcome back, ${customer.first_name}` : "Welcome to PeopleSphere"}<span className="customer-period">.</span></h1>
            <p>Here’s what’s happening with your money today.</p>
          </div>
          <div className="customer-welcome-actions">
            <span className="last-updated"><i /> Live from your local banking data</span>
            <button className="customer-refresh" onClick={() => setReloadKey((key) => key + 1)} aria-label="Refresh account data"><RefreshCw size={15} /> Refresh</button>
          </div>
        </div>

        {error && <div className="customer-error"><CircleHelp size={17} /><span>{error} Start FastAPI and check the local Oracle connection.</span></div>}

        <section className="customer-hero">
          <div className="hero-glow hero-glow-one" /><div className="hero-glow hero-glow-two" />
          <div className="hero-main-copy">
            <div className="hero-label"><span><ShieldCheck size={14} /></span> TOTAL DEPOSIT BALANCE</div>
            <div className="hero-amount-row">
              <strong>{hideBalances ? "••••••" : money(customer?.deposit_balance ?? 0)}</strong>
              <button onClick={() => setHideBalances((value) => !value)} aria-label={hideBalances ? "Show balances" : "Hide balances"}>
                {hideBalances ? <Eye size={17} /> : <EyeOff size={17} />}
              </button>
            </div>
            <p>Across your checking and savings accounts</p>
          </div>
          <div className="hero-side-card">
            <div className="hero-side-top"><span>ACCOUNT SNAPSHOT</span><BadgeCheck size={16} /></div>
            <div className="hero-side-stat"><span>Open accounts</span><strong>{customer?.accounts ?? 0}</strong></div>
            <div className="hero-side-stat"><span>Loan outstanding</span><strong>{hideBalances ? "••••" : money(customer?.loan_outstanding ?? 0)}</strong></div>
            <div className="hero-side-foot"><i /> Encrypted local development data</div>
          </div>
          <div className="hero-decoration"><Sparkles size={56} /></div>
        </section>

        <div className="customer-content-grid">
          <div className="customer-primary-column">
            <section className="customer-panel customer-accounts-panel">
              <div className="customer-panel-heading">
                <div><span className="customer-section-kicker">YOUR MONEY</span><h2>Accounts</h2></div>
                <button className="customer-text-link" onClick={() => setTab("accounts")}>All accounts <ArrowRight size={14} /></button>
              </div>
              {busy && !accounts.length ? <div className="customer-empty">Loading your accounts…</div> : accounts.length ? (
                <div className="customer-account-list">
                  {accounts.map((account, index) => (
                    <button
                      className={activeAccountRef === account.account_ref ? `customer-account-card account-card-${index % 3} selected` : `customer-account-card account-card-${index % 3}`}
                      key={account.account_ref}
                      onClick={() => { setActiveAccountRef(account.account_ref); setTab("accounts"); }}
                    >
                      <span className="customer-account-icon">{account.account_type === "LOAN" ? <Landmark size={19} /> : <WalletCards size={19} />}</span>
                      <span className="customer-account-copy"><strong>{account.product_name}</strong><small>{account.account_ref.replace(/-/g, " • ").slice(-20)}</small></span>
                      <span className="customer-account-balance"><small>{account.balance_label.toLowerCase()}</small><strong>{hideBalances ? "••••••" : account.current_balance === null ? "—" : money(account.current_balance, account.currency_code)}</strong></span>
                      <ArrowRight className="customer-account-arrow" size={16} />
                    </button>
                  ))}
                </div>
              ) : <div className="customer-empty">No accounts are linked to this demo profile.</div>}
            </section>

            {(tab === "overview" || tab === "activity" || tab === "accounts") && (
              <section className="customer-panel customer-activity-panel">
                <div className="customer-panel-heading activity-panel-heading">
                  <div><span className="customer-section-kicker">ACCOUNT ACTIVITY</span><h2>{tab === "overview" ? "Recent transactions" : "Your transactions"}</h2></div>
                  <div className="activity-panel-actions">
                    {tab !== "overview" && (
                      <>
                        <label className="activity-search"><Search size={14} /><input placeholder="Search activity" value={activitySearch} onChange={(event) => setActivitySearch(event.target.value)} /></label>
                        <select className="activity-filter" value={activityType} onChange={(event) => setActivityType(event.target.value as "all" | "D" | "C")} aria-label="Filter by transaction direction">
                          <option value="all">All activity</option><option value="D">Money out</option><option value="C">Money in</option>
                        </select>
                      </>
                    )}
                    {tab === "overview" ? <button className="customer-text-link" onClick={() => setTab("activity")}>View all <ArrowRight size={14} /></button> : <button className="statement-button" onClick={exportStatement}><Download size={14} /> Statement</button>}
                  </div>
                </div>
                {tab !== "overview" && accounts.length > 1 && (
                  <div className="account-switcher-row">
                    <span>Showing activity for</span>
                    <select value={activeAccountRef} onChange={(event) => setActiveAccountRef(event.target.value)} aria-label="Select account activity">
                      {accounts.map((account) => <option key={account.account_ref} value={account.account_ref}>{account.product_name} · {account.account_ref}</option>)}
                    </select>
                  </div>
                )}
                {filteredActivity.length ? (
                  <div className="customer-activity-list">
                    {(tab === "overview" ? latestActivity : filteredActivity).map((item) => (
                      <div className="customer-activity-row" key={`${item.transaction_ref}-${item.entry_side}`}>
                        <span className={item.entry_side === "D" ? "activity-icon activity-out" : "activity-icon activity-in"}>{item.entry_side === "D" ? <ArrowUpRight size={17} /> : <ArrowDownLeft size={17} />}</span>
                        <span className="activity-row-copy"><strong>{item.transaction_type.replace(/_/g, " ").toLowerCase()}</strong><small>{item.transaction_ref} <i>·</i> {new Date(item.occurred_at).toLocaleDateString()}</small></span>
                        <span className="activity-counterparty">{item.counterparty_accounts ?? "Account activity"}</span>
                        <span className={item.entry_side === "D" ? "activity-amount debit" : "activity-amount credit"}>{item.entry_side === "D" ? "−" : "+"}{money(item.amount, item.currency_code)}</span>
                      </div>
                    ))}
                  </div>
                ) : <div className="customer-empty">{busy ? "Loading activity…" : "No activity matches this account and filter."}</div>}
              </section>
            )}
          </div>

          <aside className="customer-side-column">
            <section className="customer-panel rewards-card">
              <div className="rewards-card-top"><span className="rewards-icon"><Gift size={19} /></span><span className="rewards-status"><i /> ACTIVE</span></div>
              <span className="customer-section-kicker">PEOPLESPHERE REWARDS</span>
              <h2>{hideBalances ? "••••" : (customer?.rewards_points ?? 0).toLocaleString()} <small>pts</small></h2>
              <p>Points earned from your eligible banking activity.</p>
              <button className="reward-action" onClick={() => setTab("rewards")}>View rewards <ArrowRight size={14} /></button>
            </section>

            {tab === "rewards" ? (
              <section className="customer-panel rewards-history-panel">
                <div className="customer-panel-heading"><div><span className="customer-section-kicker">POINTS HISTORY</span><h2>Recent rewards</h2></div></div>
                {rewards.length ? rewards.map((reward) => (
                  <div className="reward-event-row" key={reward.event_ref}>
                    <span className="reward-event-icon"><Sparkles size={15} /></span>
                    <span><strong>{reward.event_type.toLowerCase()}</strong><small>{reward.event_ref} · {new Date(reward.occurred_at).toLocaleDateString()}</small></span>
                    <b className={reward.points_delta >= 0 ? "points-positive" : "points-negative"}>{reward.points_delta > 0 ? "+" : ""}{reward.points_delta}</b>
                  </div>
                )) : <div className="customer-empty">No rewards activity yet.</div>}
              </section>
            ) : (
              <section className="customer-panel reassurance-card">
                <div className="reassurance-icon"><LockKeyhole size={17} /></div>
                <div><strong>Your data stays local</strong><p>This customer preview uses fictional records in your local Oracle database.</p></div>
              </section>
            )}

            <button className="customer-help-card" onClick={() => setTab("accounts")}><span><CircleHelp size={16} /></span><div><strong>Need a hand?</strong><small>Explore your accounts and recent activity.</small></div><ArrowRight size={14} /></button>
          </aside>
        </div>

        <footer className="customer-footer"><span>© 2026 PeopleSphere Bank</span><span><ShieldCheck size={13} /> Secure local demo <i>·</i> Synthetic data only</span></footer>
      </main>
    </div>
  );
}

export default CustomerPortal;
