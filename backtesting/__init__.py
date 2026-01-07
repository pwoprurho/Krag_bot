import logging
import pandas as pd
from datetime import datetime
import MetaTrader5 as mt5 # Import MT5 to reference its constants like ORDER_TYPE_BUY/SELL

logger = logging.getLogger(__name__)

class MockMT5Connection:
    """Mocks the MT5 connection initialization and shutdown."""
    def __init__(self):
        self._is_initialized = False

    def initialize(self, path=None, portable_path=None, timeout=10):
        logger.info("Mock MT5 initialized.")
        self._is_initialized = True
        return True

    def shutdown(self):
        logger.info("Mock MT5 shut down.")
        self._is_initialized = False

    def is_connected(self):
        return self._is_initialized

# Global instance for mocking
mock_mt5_connector = MockMT5Connection()

class MockTradeExecution:
    """
    Mocks MetaTrader5 trading operations for backtesting.
    Tracks simulated equity and positions.
    """
    def __init__(self, initial_equity: float = 10000.0):
        self.equity = initial_equity
        self.balance = initial_equity
        self.positions = {} # {position_id: {symbol, type, entry_price, volume, sl, tp, open_time, current_price}}
        self.order_counter = 0
        self.closed_trades_log = [] # Store details of closed trades for reporting
        self.current_prices_for_get_current_price = {} # {symbol: (bid, ask)} - used by get_current_price

    def initialize(self, path=None, portable_path=None, timeout=10):
        return mock_mt5_connector.initialize(path, portable_path, timeout)

    def shutdown(self):
        mock_mt5_connector.shutdown()

    def is_connected(self):
        return mock_mt5_connector.is_connected()

    def get_symbol_info(self, symbol: str):
        # Mock symbol info. For a real backtest, this might come from historical data metadata.
        # For simplicity, returning common forex properties.
        # This is important for calculating PnL correctly.
        return type('obj', (object,), {
            'point': 0.00001, # Example for 5-digit forex
            'digits': 5,
            'volume_min': 0.01,
            'volume_step': 0.01,
            'volume_max': 100.0,
            'trade_contract_size': 100000.0 # 1 standard lot = 100,000 units
        })()

    def get_current_price(self, symbol: str):
        """
        Returns bid/ask prices based on the last updated prices from the backtest loop.
        """
        return self.current_prices_for_get_current_price.get(symbol, (1.0, 1.0)) # Default if not set


    def get_account_info(self):
        return {
            "login": 123456,
            "balance": self.balance,
            "equity": self.equity,
            "profit": self.equity - self.balance,
            "margin": 0.0,
            "free_margin": self.equity,
            "currency": "USD",
            "leverage": 500
        }

    def send_order(self, symbol: str, order_type: str, volume: float, price: float = None,
                   stop_loss: float = 0.0, take_profit: float = 0.0, deviation: int = 0,
                   magic_number: int = 0, comment: str = "MockBotTrade"):
        self.order_counter += 1
        position_id = self.order_counter # Mock position ID

        # Determine entry price based on order type (bid for sell, ask for buy)
        # In backtesting with CSV, we use the close price of the bar for simplicity as bid/ask
        bid, ask = self.get_current_price(symbol)
        entry_price = ask if order_type == "BUY" else bid

        self.positions[position_id] = {
            'position_id': position_id,
            'symbol': symbol,
            'position_type': order_type,
            'entry_price': entry_price,
            'volume': volume,
            'open_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), # This will be updated by backtest loop to actual bar time
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'magic_number': magic_number,
            'comment': comment,
            'current_price': entry_price # This will be updated by backtest loop
        }
        logger.info(f"[MOCK] Order Sent: {order_type} {volume} {symbol} @ {entry_price:.5f} SL:{stop_loss:.5f} TP:{take_profit:.5f}")
        
        # Mock MT5 result structure
        return type('obj', (object,), {
            'retcode': 10009, # TRADE_RETCODE_DONE
            'order': position_id,
            'volume': volume,
            'price': entry_price,
            'comment': comment,
            'deal': position_id # Simulate deal ID same as order ID
        })()

    def modify_position(self, position_id: int, symbol: str, new_sl: float = 0.0, new_tp: float = 0.0, magic_number: int = 0):
        if position_id in self.positions:
            pos = self.positions[position_id]
            pos['stop_loss'] = new_sl
            pos['take_profit'] = new_tp
            logger.info(f"[MOCK] Position Modified: {position_id} SL:{new_sl:.5f} TP:{new_tp:.5f}")
            return type('obj', (object,), {'retcode': 10009}) # TRADE_RETCODE_DONE
        logger.warning(f"[MOCK] Attempted to modify non-existent position: {position_id}")
        return type('obj', (object,), {'retcode': 10016}) # Request rejected

    def close_position(self, position_id: int, symbol: str, volume: float, position_type: str, magic_number: int = 0):
        if position_id in self.positions:
            pos = self.positions.pop(position_id)
            close_price = pos['current_price'] # Use the last known price from update_mock_positions_prices

            profit = 0.0
            # Calculate PnL in USD based on volume and contract size
            contract_size = self.get_symbol_info(symbol).trade_contract_size
            
            if position_type == 'BUY':
                profit = (close_price - pos['entry_price']) * pos['volume'] * contract_size
            else: # SELL
                profit = (pos['entry_price'] - close_price) * pos['volume'] * contract_size
            
            # Simulate spread/commission for a more realistic backtest
            # For simplicity, we'll just use raw profit for now.
            
            self.equity += profit
            self.balance = self.equity # Balance updates on closed trades
            
            closed_data = {
                'position_id': position_id,
                'symbol': symbol,
                'position_type': position_type,
                'entry_price': pos['entry_price'],
                'exit_price': close_price,
                'volume': volume,
                'open_time': pos['open_time'],
                'close_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), # Will be updated by backtest loop to actual bar time
                'profit': profit,
                'status': 'CLOSED_PROFIT' if profit > 0 else ('CLOSED_LOSS' if profit < 0 else 'CLOSED_BREAKEVEN'),
                'close_reason': 'Simulated Close'
            }
            self.closed_trades_log.append(closed_data)
            logger.info(f"[MOCK] Position Closed: {position_id} {symbol} PnL: {profit:.2f} Equity: {self.equity:.2f}")

            return type('obj', (object,), {
                'retcode': 10009, # TRADE_RETCODE_DONE
                'deal': position_id, # Simulate deal ID
                'price': close_price
            })()
        logger.warning(f"[MOCK] Attempted to close non-existent position: {position_id}")
        return type('obj', (object,), {'retcode': 10016})

    def get_open_positions_mt5(self, symbol=None):
        """
        Mimics mt5.positions_get() output for managing positions.
        Returns a list of objects with relevant position attributes.
        """
        mt5_positions = []
        for pos_id, data in self.positions.items():
            if symbol is None or data['symbol'] == symbol:
                # Mock MT5 position object structure
                position_obj = type('obj', (object,), {
                    'ticket': data['position_id'],
                    'symbol': data['symbol'],
                    'type': mt5.POSITION_TYPE_BUY if data['position_type'] == 'BUY' else mt5.POSITION_TYPE_SELL,
                    'volume': data['volume'],
                    'price_open': data['entry_price'],
                    'sl': data['stop_loss'],
                    'tp': data['take_profit'],
                    'time_msc': int(datetime.strptime(data['open_time'], '%Y-%m-%d %H:%M:%S').timestamp() * 1000), # Unix timestamp in ms
                    'price_current': data['current_price'] # Updated by backtest loop
                })()
                mt5_positions.append(position_obj)
        return mt5_positions

    def update_mock_positions_prices(self, current_prices: dict, current_time: datetime):
        """
        Updates the 'current_price' for all open mock positions and their open_time/close_time.
        `current_prices` should be {symbol: price}
        `current_time` is the timestamp of the current historical bar.
        """
        for pos_id, pos_data in self.positions.items():
            if pos_data['symbol'] in current_prices:
                pos_data['current_price'] = current_prices[pos_data['symbol']]
                # For open_time, if it's the first bar a position opens, update it.
                # For close_time in closed_trades_log, it should be updated to current_time as well.
                # Simplification: in send_order and close_position, datetime.now() should be current_time.
                # For backtest fidelity, open_time and close_time must be precise.
                
# Create an instance of the mock trade execution for global use
# We will initialize this in run_backtest.py with the correct initial equity from config
mock_trade_executor = None # Initialize as None, will be set in run_backtest.py