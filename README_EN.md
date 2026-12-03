<div align="center">

[🇷🇺 Русский](README.md) | [🇬🇧 English](README_EN.md)

# Financia Supervisor

### Learn to analyze the market before risking real money

**A learning environment for practicing trading decisions, analyzing risk, and testing your own hypotheses.**

[Features](#features) · [Quick start](#quick-start) · [Project structure](#project-structure) · [Roadmap](#roadmap)

</div>

---

> **Core principle:** the model suggests; the human decides.<br>
> Financia Supervisor is an educational project, not a broker or investment adviser.

## About

Financia Supervisor helps beginners learn through simulation instead of risking real capital. Users explore market data, practice paper trades, record why they made a decision, and note the risks they see. The model provides simple analytical signals that users can question and verify rather than blindly follow.

This is an early Streamlit prototype. It includes Yahoo Finance quotes, a watchlist, experimental recommendations, basic technical analysis, and a paper-trading account with **$50,000 USD** in virtual funds. Before buying, users predict the price direction after **5 trading sessions**, explain their decision, and note a risk. After five complete market sessions, the app compares the outcome with the hypothesis and saves it in the journal.

## Features

| Section | What you can do |
|---|---|
| **Market** | View quotes and historical prices, search stocks, and filter by region, country, or sector. |
| **Paper portfolio** | Buy and sell stocks with a virtual account. No real trades are placed. |
| **Decision journal** | Record an expectation, reason, and risk before buying; compare the expectation with the outcome after 5 trading sessions. |
| **Learning prompts** | See gentle warnings about trade size and the share of a single stock in your portfolio. |
| **Experimental analytics** | Explore moving averages, momentum, recommendations, and a model estimate of next-day returns. |
| **Export** | Download the filtered market list as an Excel file. |

### Prototype limitations

- Quotes come from Yahoo Finance; availability, delay, and data coverage depend on the provider.
- Paper trading currently supports stocks quoted in USD only; there is no currency conversion or commission model.
- Forecasts and indicators are experimental, can be wrong, and **are not financial advice**.
- Risk prompts are educational signals, not a guarantee against losses.
- A move within ±0.5% is classified as "roughly unchanged". Results appear after five complete trading sessions and when updated quotes are available.
- Profiles currently use a username without a password. Do not enter real personal information.

## Quick start

You need **Python 3.11 or 3.12** and an internet connection to retrieve market data.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Open the address printed by Streamlit, usually `http://localhost:8501`.

On first launch, SQLite creates a local `finance.db` file next to the app. It stores profiles, likes, and paper trades, so Git ignores it and it should not be published.

## Project structure

```text
Financia_supervisor/
├── .streamlit/
│   └── config.toml       # Streamlit color theme
├── app.py                # App interface and pages
├── auth.py               # Local user profiles
├── config.py             # Tickers and app settings
├── database.py           # SQLite: profiles, likes, and paper trades
├── data_loader.py        # Market data loading
├── ml_engine.py          # Recommendations and experimental models
├── utils.py              # Value formatting helpers
├── requirements.txt      # Python dependencies
├── VERSION               # Current development stage
└── README.md             # Project documentation
```

## Roadmap

The project is developed in small, understandable versions. Existing Git history is preserved.

1. **Prototype** — market data, watchlist, initial models, and a paper account.
2. **Learning flow** — explain decisions, record hypotheses, and review outcomes.
3. **Risk trainer** — learning scenarios, diversification, and portfolio stress tests.
4. **First stable release** — reliable data, tests, clear limitations, and documentation.

## Credits

The project idea and repository belong to **Artem_VrZam**. GitHub Copilot is credited as a co-author of selected code changes and was used as an AI development assistant.

---

<div align="center">

**Understand the risk first. Then make a decision.**

</div>
