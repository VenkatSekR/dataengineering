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
│           ├── TopNavbar.jsx         # Terminal/Portfolio/Arena switcher, search expand, glide pills
│           ├── PortfolioView.jsx     # Full simulation equity curve, allocation, scorecard & CSV export
│           ├── ArenaView.jsx         # 3-way Human vs AI Agent vs Python Quant leaderboard & feed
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
├── agent/                    # 3-Way Trading Arena (AI Research + Python Quant + Autopilot)
│   ├── __init__.py
│   ├── research_data.py      # Technicals (SMA/RSI/Mom/Vol), fundamentals & news via yfinance
│   ├── python_quant.py       # Deterministic SMA 20/50 + RSI-14 + stop-loss/take-profit engine
│   ├── ai_researcher.py      # Gemini 2.5 Flash researcher (with clean fallback engine)
│   └── arena_manager.py      # Separate ₹1L accounts, leaderboard & NSE-hours autopilot loop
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

### Custom PIN & Gemini AI Key
Set `VELOX_PIN` or `GEMINI_API_KEY` before starting (or enter your Gemini key inside the **Arena** UI):

```bash
VELOX_PIN=246810 GEMINI_API_KEY=your_key ./velox.sh start
```
