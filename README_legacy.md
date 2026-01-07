# PhoenixQuantBot - Automated MetaTrader 5 Trading Bot

## Overview

PhoenixQuantBot is an automated trading system designed to execute trading strategies on MetaTrader 5 (MT5). It integrates various technical indicators, risk management principles, and robust error handling to facilitate systematic trading.

**Disclaimer:** Trading in financial markets carries a high level of risk, and losses can exceed your initial deposit. This bot is provided for educational and demonstrative purposes only. **Always test extensively on a demo account before considering live trading.** The developer is not responsible for any financial losses incurred.

## Features

* **Modular Design:** Separate modules for database, data fetching, indicators, trade execution, notifications, and strategy logic.
* **Configurable Strategy:** All strategy parameters are externalized in `config/strategy_params.yaml`.
* **Secure Credentials:** Uses `.env` file for sensitive API keys and IDs.
* **MetaTrader 5 Integration:** Executes trades directly via the `MetaTrader5` library.
* **Telegram Notifications:** Sends real-time alerts for trades, status updates, and errors.
* **Risk Management:** Includes parameters for risk per trade, daily loss limits, and maximum open positions.
* **Position Management:** Handles initial Stop Loss (SL), Take Profit (TP), breakeven SL, and trailing stops.
* **Trade Logging:** Stores trade history and bot state in a local SQLite database.
* **Graceful Shutdown:** Implements signal handling for clean exits.

## Project Structure