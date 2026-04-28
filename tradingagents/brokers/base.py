"""Base broker abstraction for TradingAgents.

All broker implementations must inherit from BaseBroker and implement
the abstract methods for account management, market data, and order execution.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum, auto
from typing import Any, Dict, List, Optional, Callable
import logging

logger = logging.getLogger(__name__)


class OrderSide(Enum):
    """Order direction."""
    BUY = "buy"
    SELL = "sell"


class OrderType(Enum):
    """Order execution types."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderStatus(Enum):
    """Order lifecycle states."""
    PENDING = auto()
    OPEN = auto()
    FILLED = auto()
    PARTIALLY_FILLED = auto()
    CANCELLED = auto()
    REJECTED = auto()
    EXPIRED = auto()


@dataclass
class Position:
    """Represents an open trading position."""
    symbol: str
    side: OrderSide
    quantity: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    leverage: Optional[float] = None
    open_time: Optional[datetime] = None
    position_id: Optional[str] = None
    
    @property
    def market_value(self) -> Decimal:
        """Calculate current market value of position."""
        return self.quantity * self.current_price


@dataclass
class Order:
    """Represents a trading order."""
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    order_id: Optional[str] = None
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: Decimal = field(default_factory=lambda: Decimal("0"))
    avg_fill_price: Optional[Decimal] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AccountInfo:
    """Account balance and equity information."""
    balance: Decimal
    equity: Decimal
    margin: Decimal
    free_margin: Decimal
    margin_level: Optional[float] = None
    currency: str = "USD"
    account_id: Optional[str] = None
    account_type: Optional[str] = None  # demo/real


@dataclass
class Tick:
    """Price tick data."""
    symbol: str
    bid: Decimal
    ask: Decimal
    timestamp: datetime
    volume: Optional[Decimal] = None


@dataclass
class Candle:
    """OHLCV candlestick data."""
    symbol: str
    timeframe: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    timestamp: datetime


class BaseBroker(ABC):
    """Abstract base class for broker implementations.
    
    All broker connectors must implement these methods to ensure
    compatibility with the TradingAgents execution framework.
    """
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._connected = False
        self._price_callbacks: List[Callable[[Tick], None]] = []
        self._order_callbacks: List[Callable[[Order], None]] = []
        
    @property
    def is_connected(self) -> bool:
        """Check if broker connection is active."""
        return self._connected
    
    @abstractmethod
    def connect(self) -> bool:
        """Establish connection to broker.
        
        Returns:
            True if connection successful, False otherwise.
        """
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """Close connection to broker."""
        pass
    
    @abstractmethod
    def get_account_info(self) -> AccountInfo:
        """Get current account information.
        
        Returns:
            AccountInfo with balance, equity, margin details.
        """
        pass
    
    @abstractmethod
    def get_positions(self) -> List[Position]:
        """Get all open positions.
        
        Returns:
            List of currently open positions.
        """
        pass
    
    @abstractmethod
    def place_order(self, order: Order) -> Order:
        """Submit a new order.
        
        Args:
            order: Order to place.
            
        Returns:
            Updated order with broker-assigned order_id and status.
        """
        pass
    
    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an existing pending order.
        
        Args:
            order_id: Broker's order identifier.
            
        Returns:
            True if cancellation successful, False otherwise.
        """
        pass
    
    @abstractmethod
    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order details by ID.
        
        Args:
            order_id: Broker's order identifier.
            
        Returns:
            Order object or None if not found.
        """
        pass
    
    @abstractmethod
    def get_historical_candles(
        self,
        symbol: str,
        timeframe: str,
        count: int = 100,
        since: Optional[datetime] = None
    ) -> List[Candle]:
        """Retrieve historical price data.
        
        Args:
            symbol: Trading instrument symbol.
            timeframe: Candle timeframe (e.g., '1m', '5m', '1h', '1d').
            count: Number of candles to retrieve.
            since: Start time for historical data.
            
        Returns:
            List of Candle objects.
        """
        pass
    
    @abstractmethod
    def get_tick(self, symbol: str) -> Tick:
        """Get current price quote for symbol.
        
        Args:
            symbol: Trading instrument symbol.
            
        Returns:
            Current bid/ask prices.
        """
        pass
    
    @abstractmethod
    def get_available_symbols(self) -> List[str]:
        """Get list of tradable instruments.
        
        Returns:
            List of available trading symbols.
        """
        pass
    
    def on_price_tick(self, callback: Callable[[Tick], None]) -> None:
        """Register callback for price tick updates.
        
        Args:
            callback: Function to call with Tick data.
        """
        self._price_callbacks.append(callback)
    
    def on_order_update(self, callback: Callable[[Order], None]) -> None:
        """Register callback for order status updates.
        
        Args:
            callback: Function to call with Order updates.
        """
        self._order_callbacks.append(callback)
    
    def _notify_price_tick(self, tick: Tick) -> None:
        """Notify all price tick subscribers."""
        for callback in self._price_callbacks:
            try:
                callback(tick)
            except Exception as e:
                logger.error(f"Price callback error: {e}")
    
    def _notify_order_update(self, order: Order) -> None:
        """Notify all order update subscribers."""
        for callback in self._order_callbacks:
            try:
                callback(order)
            except Exception as e:
                logger.error(f"Order callback error: {e}")
    
    def close_position(self, symbol: str) -> Optional[Order]:
        """Close an existing position by symbol.
        
        Convenience method that creates a market order
        opposite to the current position.
        
        Args:
            symbol: Position symbol to close.
            
        Returns:
            Closing order or None if no position exists.
        """
        positions = [p for p in self.get_positions() if p.symbol == symbol]
        if not positions:
            logger.warning(f"No position found for {symbol}")
            return None
            
        position = positions[0]
        close_side = OrderSide.SELL if position.side == OrderSide.BUY else OrderSide.BUY
        
        order = Order(
            symbol=symbol,
            side=close_side,
            order_type=OrderType.MARKET,
            quantity=position.quantity,
        )
        return self.place_order(order)
