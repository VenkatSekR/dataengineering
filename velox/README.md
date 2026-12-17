# Velox — NSE Paper Trading Terminal

A fast, TradingView-inspired paper trading web app for Indian NSE (`.NS`) stocks with a frosted white Apple glassmorphism UI, PIN protection, IST market-clock awareness, 20-second in-memory TTL caching, and local JSON persistence.

---

## Folder Structure

```text
velox/
├── velox.sh                  # One-stop start / stop / tunnel / status CLI script
├── README.md                 # Project overview & quick commands
├── .gitignore
│
├── frontend/                 # React + Vite + Tailwind + TradingView Lightweight Charts
│   ├── index.html            # Safari & iOS Web App meta tags
│   ├── package.json
│   ├── vite.config.js        # Dev proxy (/api -> http://127.0.0.1:8000)
│   └── src/
│       ├── App.jsx           # Client cache, optimistic UI, 15s polling, IST clock
│       ├── index.css         # White Apple glassmorphism & spring animations
│       ├── utils/
│       │   └── formatters.js # ₹ INR formatting, volume & IST timestamps
│       └── components/
│           ├── MotionPrimitives.jsx  # Magnetic, tilt, squash, glide, hold-to-confirm, morph
│           ├── LockScreen.jsx        # PIN unlock screen
│           ├── TopNavbar.jsx         # Terminal/Portfolio switcher, expanding search, glide pills
│           ├── PortfolioView.jsx     # Full simulation equity curve, allocation, scorecard & CSV export
│           ├── TradingChart.jsx      # Lightweight Charts + Avg Buy line + skeleton handoff
│           ├── TradePanel.jsx        # Buy/Sell ticket with live/closing price validation
│           ├── HoldingsTabs.jsx      # Active Holdings & Order History tables
│           ├── AnimatedNumber.jsx    # Smooth animated ₹ counters
│           └── ResetModal.jsx        # Hold-to-confirm virtual balance reset modal
│
├── middleware/               # Market Data, 20s TTL Cache & Security Layer
│   ├── __init__.py
│   ├── market.py             # yfinance adapter, 20s TTLCache, NSE IST clock (09:15–15:30)
│   └── api_bridge.py         # Session auth guard, scoped CORS, security & timing headers
│
└── backend/                  # FastAPI Server & Local Storage
    ├── __init__.py
    ├── main.py               # REST API routes + static SPA serving
    ├── auth.py               # PBKDF2 PIN hashing, HMAC cookies, brute-force lockout
    ├── portfolio.py          # In-memory state synced atomically to portfolio.json
    └── requirements.txt      # Python dependencies
```

---

## Quick Start (One-Stop Script)

From inside `velox/`:

```bash
# Start locally (Mac + iPhone on same Wi-Fi)
./velox.sh start

# Start with a public Cloudflare HTTPS link (works on iPhone cellular anywhere)
./velox.sh tunnel

# Check status & URLs
./velox.sh status

# Stop everything cleanly
./velox.sh stop
```

### Custom PIN
Set `VELOX_PIN` before starting if you want your own custom PIN instead of the auto-generated one:

```bash
VELOX_PIN=246810 ./velox.sh start
```
