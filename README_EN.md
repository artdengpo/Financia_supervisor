<div align="center">

[🇷🇺 Русский](README.md) | [🇬🇧 English](README_EN.md)

# Financia Supervisor

### Learn to analyze the market before risking real money

**A learning environment for practicing trading decisions, analyzing risk, and testing your own hypotheses.**

[Screenshots](#interface) · [Features](#features) · [Quick start](#quick-start) · [Versions](#version-history) · [Roadmap](#whats-next)

</div>

---

> **Core principle:** the model suggests; the human decides.<br>
> Financia Supervisor is an educational project, not a broker or investment adviser.

## About

Financia Supervisor helps beginners learn through simulation instead of risking real capital. Users explore market data, practice paper trades, record why they made a decision, and note the risks they see. The model provides simple analytical signals that users can question and verify rather than blindly follow.

The interface has been rebuilt as a standalone HTML, CSS, and JavaScript web app with a local Python API. The trading screen brings together an instrument list, price chart, paper-trade ticket, portfolio, and decision journal. The app preserves its **$50,000 USD** virtual account, models, and local profile data from the previous prototype.

## Interface

| Previous prototype | New version — light theme |
|---|---|
| ![Previous Financia Supervisor Streamlit prototype](assets/screenshots/old-streamlit.png) | ![New Financia Supervisor trading terminal](assets/screenshots/new-terminal-light.png) |

The new terminal also supports a dark theme:

![New Financia Supervisor terminal in dark theme](assets/screenshots/new-terminal-dark.png)

Screenshots are from a local demo build. Market prices may change; the demo profile name contains no personal data.

## Features

| Section | What you can do |
|---|---|
| **Trading screen** | Choose a stock from a compact list, inspect its chart, and place a virtual trade. |
| **Light and dark themes** | Switch the terminal appearance. Your choice is saved in the browser. |
| **Paper portfolio** | Buy and sell stocks with a virtual account. No real trades are placed. |
| **Decision journal** | Record an expectation, reason, and risk; compare it with the outcome after five trading sessions. |
| **Experimental analytics** | Explore a technical signal and a model estimate for the next trading day. |

### Prototype limitations

- Quotes come from Yahoo Finance; availability, delay, and data coverage depend on the provider.
- Paper trading currently supports stocks quoted in USD only; there is no currency conversion or commission model.
- Forecasts and indicators are experimental, can be wrong, and **are not financial advice**.
- Risk prompts are educational signals, not a guarantee against losses.
- A move within ±0.5% is classified as "roughly unchanged". Results appear after five complete trading sessions and when updated quotes are available.
- Profiles use a username without a password. Do not enter real personal information.
- This is a local learning app; its server only accepts connections from this computer.

## Quick start

You need **Python 3.11 or 3.12** and an internet connection to retrieve market data.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python server.py
```

Open `http://localhost:8502`. Press `Ctrl+C` in the terminal to stop the server.

On first launch, SQLite creates a local `finance.db` file next to the app. It stores profiles, likes, and paper trades, so Git ignores it and it should not be published.

## Project structure

```text
Financia_supervisor/
├── web/
│   ├── index.html        # Sign-in and terminal screens
│   ├── styles.css        # Responsive design and color themes
│   └── app.js            # Interface and API requests
├── server.py             # Local HTTP server and JSON API
├── app.py                # Compatible launch command
├── config.py             # Tickers and app settings
├── database.py           # SQLite: profiles, likes, and paper trades
├── data_loader.py        # Market data loading
├── ml_engine.py          # Experimental models
├── requirements.txt      # Python dependencies
├── VERSION               # Current development stage
└── README.md             # Project documentation
```

## Version history

Versions mark successive development milestones; the Git history is preserved.

| Version | Milestone |
|---|---|
| **0.1.0** | Learning prototype: market quotes, watchlist, early ML recommendations, and a virtual account. |
| **0.2.0** | Visual identity and Russian/English documentation; continued development of paper trading and learning prompts. |
| **0.3.0** | Hypothesis journal: record an expectation before buying and review it after five trading sessions. |
| **0.4.0-dev — current** | New web terminal replacing Streamlit: chart, stock list, portfolio, journal, and light/dark themes. Quotes load in the background so the interface appears immediately. |

## What's next

1. **0.5.0** — let users choose a hypothesis review horizon and explain which trading session is used for comparison.
2. **0.6.0** — add learning scenarios for diversification, position sizing, and drawdowns.
3. **0.7.0** — evaluate ML models on historical data against simple baseline forecasts.
4. **1.0.0** — establish reliable startup, tests, data limitations, and clear instructions before expanding the project further.

## Credits

The project idea and repository belong to **Artem_VrZam**. GitHub Copilot is credited as a co-author of selected code changes and was used as an AI development assistant.

---

<div align="center">

**Understand the risk first. Then make a decision.**

</div>
