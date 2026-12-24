# Velox — India NSE & US 23/5 Paper Trading Terminal

A high-speed, TradingView-inspired paper trading web app supporting **Indian NSE** (`.NS`, Delivery & 5x Intraday `MIS`) and **US 23/5 Equities** (`USD` + live `INR` conversions, Delivery & 4x Intraday `MIS`), wrapped in a tactile **Cobalt Blue (`315°` single-light) frosted UI**, PIN authentication, and local JSON persistence.

---

## Architecture & Folder Structure

```text
velox/
├── velox.sh                          # Start / stop / restart / status / tunnel CLI script
├── README.md                         # Architecture & command guide
├── .gitignore
│
├── frontend/                         # React + Vite + Tailwind + Lightweight Charts
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── App.jsx                   # Client state, live polling (2.5s/5s/15s), hash routing
│       ├── index.css                 # 315° tactile depth surfaces, inset wells & Cobalt Blue tokens
│       ├── utils/
│       │   └── formatters.js         # INR/USD formatting, dual ET/IST clocks, volume labels
│       └── components/
│           ├── MotionPrimitives.jsx  # TactileToggle, TactileCheckWell, TactileProgressBar, Squash, Tilt
│           ├── LockScreen.jsx        # Soft neumorphic tactile 6-digit / custom PIN unlock screen
│           ├── TopNavbar.jsx         # IN/US switch, Terminal/Portfolio/Arena/Monitor nav, search
│           ├── TradingChart.jsx      # 1m/1D/1W/1M/1Y candles + Delivery & MIS entry price lines
│           ├── TradePanel.jsx        # Delivery (1x) & Intraday (5x/4x Long/Short) Order Ticket
│           ├── HoldingsTabs.jsx      # Delivery, Intraday MIS (Square-Off), & Order History tables
│           ├── PortfolioView.jsx     # Human account KPIs, equity curve, reset & liquidation card
│           ├── LiquidationCard.jsx   # Live sell-off bank payout + STT/GST/DP/STCG/LTCG breakdown
│           ├── ArenaView.jsx         # AI Agent vs Python Quant duel, Swing/MIS Autopilot & feed
│           ├── MonitorView.jsx       # Gemini AI key, SmartAPI, & Intraday/Interday run telemetry
│           ├── SmartApiModal.jsx     # Angel One SmartAPI credentials & WebSocket controls
│           ├── ResetModal.jsx        # Hold-to-confirm reset modal (Human, Bots, or All)
│           └── AnimatedNumber.jsx    # Smooth animated currency counters
│
├── middleware/                       # Market Feeds, SmartAPI & Security Layer
│   ├── __init__.py
│   ├── market.py                     # Yahoo Finance adapter, 2s/20s/5m TTLCache, IN & US 23/5 clocks
│   ├── angel_smartapi.py             # Angel One SmartAPI WebSocketV2 + 0.36s rate-limited REST
│   └── api_bridge.py                 # PIN auth guard, CORS, portfolio enrichment & liquidation math
│
├── agent/                            # AI Agent vs Python Quant Simulation Engine
│   ├── __init__.py
│   ├── risk_rules.py                 # 13 institutional rules (SL, 1:2+ R:R, daily loss, cooldowns)
│   ├── research_data.py              # Technicals (20/50 EMA, 200 SMA, VWAP, RSI), volume & news
│   ├── python_quant.py               # Deterministic Swing & Intraday MIS Long/Short engine
│   ├── ai_researcher.py              # Weighted round-robin Gemini router + rule enforcement
│   └── arena_manager.py              # Dual IN/US bot coordinators, EOD square-off & autopilot loop
│
└── backend/                          # FastAPI Server, Persistence & Telemetry
    ├── __init__.py
    ├── main.py                       # REST API endpoints & production SPA serving
    ├── auth.py                       # PBKDF2 PIN hashing, HMAC session cookies & rate limiting
    ├── portfolio.py                  # Atomic JSON ledger supporting Delivery & MIS Long/Short
    ├── telemetry.py                  # Persistent Gemini, SmartAPI & Intraday/Interday run tracker
    └── requirements.txt              # Python dependencies
```

---

## Quick Start

From inside `velox/`:

```bash
./velox.sh start     # Start Velox locally (Mac + iPhone Wi-Fi)
./velox.sh tunnel    # Start Velox + Cloudflare HTTPS tunnel (legacy quick tunnel)
./velox.sh restart   # Restart FastAPI backend cleanly
./velox.sh status    # Show running status, URLs & PIN
./velox.sh stop      # Stop backend & tunnel
```
