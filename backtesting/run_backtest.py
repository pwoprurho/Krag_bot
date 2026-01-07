import os
import sys
import logging
import yaml
from datetime import datetime, timedelta
from dotenv import load_dotenv
import pandas as pd

# Add the parent directory to sys.path to allow imports from 'modules'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import necessary modules from the main project
from modules import database
from modules import data_provider
from modules import indicators
from modules import strategy
from backtesting import mock_trading_execution as trade_execution # IMPORTANT: Import the mock!

# Set up logging for the backtesting script
# We'll log to console and a separate backtest log file
logging.basicConfig(level=logging.INFO, # This will be overridden by config.get('log_level')
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    handlers=[
                        logging.FileHandler(os.path.join(os.path.dirname(__file__), '..', 'logs', 'backtest.log')),
                        logging.StreamHandler(sys.stdout)
                    ])
logger = logging.getLogger(__name__)

def run_backtest():
    logger.info("Starting backtesting process...")

    # 1. Load Environment Variables from .env file
    load_dotenv()

    # 2. Load Configuration from strategy_params.yaml
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'strategy_params.yaml')
    try:
        with open(config_path, 'r') as file:
            config = yaml.safe_load(file)
    except FileNotFoundError:
        logger.critical(f"Error: Config file not found at {config_path}")
        sys.exit(1)
    except yaml.YAMLError as e:
        logger.critical(f"Error parsing config file: {e}")
        sys.exit(1)
    
    # Set logging level from config
    log_level_str = config.get('log_level', 'INFO').upper()
    numeric_log_level = getattr(logging, log_level_str, logging.INFO)
    logger.setLevel(numeric_log_level)
    logger.debug(f"Log level set to: {log_level_str}")


    # 3. Initialize Mock Trade Execution
    initial_equity = config.get('initial_equity_for_backtest', 10000.0)
    trade_execution.mock_trade_executor = trade_execution.MockTradeExecution(initial_equity=initial_equity)
    logger.info(f"Mock trade executor initialized with initial equity: {initial_equity:.2f}")

    # 4. Initialize Database Connection (separate DB for backtesting)
    db_file_name = 'bot_state_backtest.db'
    db_path = os.path.join(os.path.dirname(__file__), '..', 'data') # Path to the data directory
    full_db_file_path = os.path.join(db_path, db_file_name) # Full path to the database file
    db_conn = None

    try:
        # Ensure the data directory exists
        os.makedirs(db_path, exist_ok=True)
        logger.debug(f"Ensured data directory exists at: {db_path}")

        db_conn = database.connect_db(db_file=full_db_file_path)
        database.create_tables(db_conn)
        # Reset bot state for backtest if desired (e.g., clear previous backtest trades)
        database.reset_bot_state_and_trades(db_conn)
        database.update_bot_state(db_conn, last_trading_day="1970-01-01", daily_trade_count=0, daily_equity_start=initial_equity, daily_profit_loss=0.0, last_heartbeat_time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        logger.info(f"Backtesting database initialized successfully ({db_file_name}).")
    except Exception as e:
        logger.critical(f"Failed to initialize backtesting database: {e}", exc_info=True)
        sys.exit(1)
    
    # 5. Instantiate Strategy (passes db_conn for logging trades)
    trading_strategy = strategy.TradingStrategy(db_connection=db_conn)

    # 6. Load Historical Data from CSV
    # Define the path to your BTC 1-minute CSV file
    btc_csv_file_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'btcusd_till27-03-25.csv') 
    # Adjust 'BTCUSDT_1min.csv' to your actual filename and path
    
    # For simplicity, backtest with the first symbol in config
    test_symbol = config['trade_symbols'][0]
    ltf_interval = config['low_timeframe_interval']
    
    logger.info(f"Loading historical data for {test_symbol} from CSV: {btc_csv_file_path}")
    historical_ltf_data = data_provider.load_ohlcv_from_csv(btc_csv_file_path, ltf_interval)
    
    if historical_ltf_data.empty:
        logger.critical("Failed to load historical data from CSV for backtesting. Exiting.")
        sys.exit(1)

    # For HTF, we'll use the same LTF data and assume resampling will be done if needed by indicators
    # or that your strategy is built to handle this.
    historical_htf_data = historical_ltf_data.copy()

    # Prepare for iteration
    min_bars_required = max(
        max(config['ema_periods'].values()),
        config['adx_period'],
        config['rsi_period'],
        config['crsi_rsi_price_period'],
        config['crsi_up_down_length_period'],
        config['crsi_percent_rank_period'],
        max(config['macd_fast_period'], config['macd_slow_period'], config['macd_signal_period']),
        config['atr_period'],
        config['volume_avg_period']
    )
    if len(historical_ltf_data) < min_bars_required:
        logger.critical(f"Not enough historical LTF data ({len(historical_ltf_data)} bars) for indicator calculation (need at least {min_bars_required}). Adjust CSV data or lookback periods.")
        sys.exit(1)
    if len(historical_htf_data) < min_bars_required: # Although HTF is copy of LTF, keep check
        logger.critical(f"Not enough historical HTF data ({len(historical_htf_data)} bars) for indicator calculation (need at least {min_bars_required}). Adjust CSV data or lookback periods.")
        sys.exit(1)


    equity_history = []
    max_equity = trade_execution.mock_trade_executor.equity # Initial equity
    max_drawdown = 0.0

    # 7. Backtesting Loop
    logger.info(f"Starting backtesting loop over {len(historical_ltf_data) - min_bars_required + 1} bars...")
    for i in range(min_bars_required - 1, len(historical_ltf_data)):
        current_ltf_bar_time = historical_ltf_data.index[i]
        
        # Simulate time progression for strategy (e.g., daily resets for database)
        current_day = current_ltf_bar_time.strftime('%Y-%m-%d')
        bot_state = database.get_bot_state(db_conn)
        if bot_state and bot_state['last_trading_day'] != current_day: # Check if bot_state is not None
            database.update_bot_state(db_conn,
                                      last_trading_day=current_day,
                                      daily_trade_count=0,
                                      daily_equity_start=trade_execution.mock_trade_executor.equity,
                                      daily_profit_loss=0.0)
            logger.debug(f"Backtest: New day started - {current_day}. Equity reset: {trade_execution.mock_trade_executor.equity:.2f}")


        # Get slice of data up to current bar for indicator calculation
        ltf_slice = historical_ltf_data.iloc[:i+1].copy()
        htf_slice = historical_htf_data.iloc[:i+1].copy()

        # Check if slices are too small for indicators (should be handled by min_bars_required, but good to double check)
        if len(ltf_slice) < min_bars_required or len(htf_slice) < min_bars_required:
            logger.warning(f"Skipping bar {current_ltf_bar_time} due to insufficient slice data for indicator calculation.")
            continue

        # Calculate indicators on the current slices
        ltf_data_with_indicators = indicators.calculate_all_indicators(ltf_slice, config)
        htf_data_with_indicators = indicators.calculate_all_indicators(htf_slice, config)
        
        # Ensure indicators are not NaN for the last bar where we will make decisions
        if ltf_data_with_indicators.iloc[-1].isnull().any() or htf_data_with_indicators.iloc[-1].isnull().any():
            logger.warning(f"NaN values found in indicators for {current_ltf_bar_time}. Skipping decision for this bar.")
            continue


        # Update current prices in the mock trade execution's positions
        current_close_price = ltf_data_with_indicators.iloc[-1]['close']
        trade_execution.mock_trade_executor.update_mock_positions_prices(
            {test_symbol: current_close_price},
            current_ltf_bar_time # Pass current bar time
        )
        # Also update the 'get_current_price' internal mock values (bid/ask often same as close in backtest)
        trade_execution.mock_trade_executor.current_prices_for_get_current_price = {
            test_symbol: (current_close_price, current_close_price) # bid, ask
        }
        
        # Execute trade logic for the current historical bar
        trading_strategy.manage_positions(test_symbol, current_close_price) # Pass current close price
        # is_recovery_trade_attempt is false for backtesting logic, as it's typically tied to live loss tracking
        trading_strategy.check_and_execute_trades(test_symbol, ltf_data_with_indicators, htf_data_with_indicators, False)
        
        # Record equity for drawdown calculation
        current_equity = trade_execution.mock_trade_executor.equity
        equity_history.append(current_equity)
        max_equity = max(max_equity, current_equity)
        drawdown = (max_equity - current_equity) / max_equity if max_equity > 0 else 0
        max_drawdown = max(max_drawdown, drawdown)

        logger.debug(f"Backtest progress: {current_ltf_bar_time.strftime('%Y-%m-%d %H:%M')}, Equity: {current_equity:.2f}, Drawdown: {drawdown*100:.2f}%")

    # 8. Generate Backtest Report
    logger.info("\n--- Backtesting Report ---")
    final_equity = trade_execution.mock_trade_executor.equity
    total_profit = final_equity - initial_equity
    
    closed_trades = trade_execution.mock_trade_executor.closed_trades_log

    logger.info(f"Initial Equity: {initial_equity:.2f}")
    logger.info(f"Final Equity: {final_equity:.2f}")
    logger.info(f"Total Profit/Loss: {total_profit:.2f}")
    logger.info(f"Max Drawdown: {max_drawdown*100:.2f}%")
    logger.info(f"Total Trades: {len(closed_trades)}")

    winning_trades = [t for t in closed_trades if t['profit'] > 0]
    losing_trades = [t for t in closed_trades if t['profit'] < 0]
    
    win_rate = len(winning_trades) / len(closed_trades) * 100 if closed_trades else 0
    avg_win = sum(t['profit'] for t in winning_trades) / len(winning_trades) if winning_trades else 0
    avg_loss = sum(t['profit'] for t in losing_trades) / len(losing_trades) if losing_trades else 0

    logger.info(f"Win Rate: {win_rate:.2f}%")
    logger.info(f"Average Win: {avg_win:.2f}")
    logger.info(f"Average Loss: {avg_loss:.2f}")
    
    gross_profit = sum(t['profit'] for t in winning_trades)
    gross_loss = sum(abs(t['profit']) for t in losing_trades)
    profit_factor = gross_profit / gross_loss if gross_loss else 'N/A'
    logger.info(f"Profit Factor: {profit_factor if profit_factor == 'N/A' else f'{profit_factor:.2f}'}")

    # You could add more metrics here: Sharpe Ratio, Sortino Ratio, etc.
    # Also, consider plotting the equity curve using matplotlib or plotly.

    # 9. Close Database Connection
    if db_conn:
        database.close_db(db_conn)
        logger.info("Backtesting database connection closed.")
    
    logger.info("Backtesting process complete.")

if __name__ == "__main__":
    run_backtest()