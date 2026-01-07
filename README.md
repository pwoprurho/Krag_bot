# Deriv AI Talent Sprint - Automated Trading Bot

## Overview
This project is a specialized adaptation of the PhoenixQuantBot for the **Deriv AI Talent Sprint**. It combines traditional algorithmic trading strategies with cutting-edge **Generative AI (Google Gemini)** to make informed trading decisions on the MetaTrader 5 (MT5) platform.

By integrating an LLM into the decision loop, the bot can "reason" about market conditions beyond simple threshold checks, providing a hybrid approach to automated trading.

**Disclaimer:** Trading in financial markets carries a high level of risk. This project is a prototype for the Deriv AI Talent Sprint.

## AI Integration Review
The core innovation in this project is the `modules/ai_analysis.py` module.
1.  **Market Context:** The bot collects OHLCV data and technical indicators (RSI, MACD, etc.).
2.  **Signal Validation:** When a technical signal is detected (e.g., RSI Oversold), the data is sent to **Google Gemini**.
3.  **AI Decision:** The AI analyzes the recent price action and technicals to provide a second opinion (CONFIRM, REJECT, HOLD) and a confidence score.
4.  **Execution:** The strategy only executes if the AI confirms the signal or if the confidence is high enough, filtering out false positives.

## Features
*   **Generative AI Analysis:** Uses Google Gemini to validate trading signals and analyze market sentiment.
*   **MetaTrader 5 Integration:** Direct execution on MT5 (compatible with Deriv MT5 accounts).
*   **Modular Strategy:** Configurable parameters in `config/strategy_params.yaml`.
*   **Risk Management:** Built-in SL/TP, trailing stops, and daily risk limits.
*   **Notification System:** Real-time Telegram alerts for AI decisions and trades.

## Setup
1.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
2.  **Configuration:**
    *   Edit `config/strategy_params.yaml`.
    *   Set `ai_enabled: true`.
    *   Set your desired `ai_model_name` (default: `gemini-2.0-flash-exp`).
3.  **Environment Variables:**
    Create a `.env` file with:
    ```env
    MT5_LOGIN=your_login
    MT5_PASSWORD=your_password
    MT5_SERVER=Deriv-Demo
    GEMINI_API_KEY=your_google_ai_key
    TELEGRAM_BOT_TOKEN=your_token
    TELEGRAM_CHAT_ID=your_chat_id
    ```
4.  **Run:**
    ```bash
    python main.py
    ```

## Project Structure
*   `main.py`: Entry point for live trading.
*   `modules/ai_analysis.py`: **NEW** - Connector to Google Generative AI.
*   `modules/strategy.py`: Updated strategy engine calls AI for validation.
*   `config/strategy_params.yaml`: Configuration file.
