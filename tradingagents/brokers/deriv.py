"""Deriv broker connector for TradingAgents.

Implements trading via Deriv's WebSocket API for real-time data
and order execution. Supports both demo and real accounts.

API Documentation: https://developers.deriv.com/

Setup:
1. Create account at https://app.deriv.com
2. Generate API token from Account Settings > API Token
3. Use demo token for testing (funds are virtual)
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Callable
import uuid

import requests
import websocket

from tradingagents.brokers.base import (
    BaseBroker,
    Order,
    OrderType,
    OrderSide,
    OrderStatus,
    Position,
    AccountInfo,
    Tick,
    Candle,
)

logger = logging.getLogger(__name__)


class DerivBroker(BaseBroker):
    """Deriv.com broker implementation using WebSocket API.
    
    Supports forex, commodities, indices, stocks, and synthetic indices.
    Uses WebSocket for real-time data and order execution.
    
    Args:
        config: Dictionary containing:
            - api_token: Deriv API token (required)
            - app_id: Deriv app ID (optional, default: 1089)
            - demo: Use demo account (default: True)
            - endpoint: WebSocket endpoint (optional)
    """
    
    DERIV_WS_URL = "wss://ws.derivws.com/websockets/v3"
    DERIV_REST_URL = "https://api.deriv.com/v2"
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        
        self.api_token = config.get("api_token") or config.get("DERIV_API_TOKEN")
        self.app_id = config.get("app_id", "1089")
        self.demo_mode = config.get("demo", True)
        
        if not self.api_token:
            raise ValueError("Deriv API token is required. Get one from app.deriv.com")
        
        self._ws: Optional[websocket.WebSocketApp] = None
        self._ws_thread: Optional[threading.Thread] = None
        self._req_id = 0
        self._pending_requests: Dict[int, Callable] = {}
        self._authorized = False
        self._account_info: Optional[AccountInfo] = None
        self._positions: Dict[str, Position] = {}
        self._orders: Dict[str, Order] = {}
        self._symbols: List[str] = []
        self._tick_data: Dict[str, Tick] = {}
        self._lock = threading.Lock()
        
        # WebSocket callbacks
        self._ws_callbacks: Dict[str, Callable] = {}
        
    def _get_req_id(self) -> int:
        """Generate unique request ID (must be integer for Deriv API)."""
        self._req_id += 1
        return self._req_id
    
    def connect(self) -> bool:
        """Establish WebSocket connection to Deriv and authorize.
        
        Returns:
            True if connection and authorization successful.
        """
        try:
            ws_url = f"{self.DERIV_WS_URL}?app_id={self.app_id}"
            
            logger.info(f"Connecting to Deriv WebSocket (demo={self.demo_mode})...")
            
            self._ws = websocket.WebSocketApp(
                ws_url,
                on_open=self._on_ws_open,
                on_message=self._on_ws_message,
                on_error=self._on_ws_error,
                on_close=self._on_ws_close,
            )
            
            # Run WebSocket in separate thread
            self._ws_thread = threading.Thread(target=self._ws.run_forever, daemon=True)
            self._ws_thread.start()
            
            # Wait for connection and authorization
            timeout = 10
            start = time.time()
            while time.time() - start < timeout:
                if self._authorized:
                    self._connected = True
                    logger.info("Deriv connection established and authorized")
                    # Load available symbols
                    self._load_symbols()
                    return True
                time.sleep(0.1)
            
            logger.error("Deriv connection timeout")
            return False
            
        except Exception as e:
            logger.error(f"Failed to connect to Deriv: {e}")
            return False
    
    def disconnect(self) -> None:
        """Close WebSocket connection."""
        self._connected = False
        self._authorized = False
        
        if self._ws:
            try:
                self._ws.close()
            except Exception as e:
                logger.error(f"Error closing WebSocket: {e}")
        
        if self._ws_thread and self._ws_thread.is_alive():
            self._ws_thread.join(timeout=2)
        
        logger.info("Deriv connection closed")
    
    def _on_ws_open(self, ws):
        """Handle WebSocket open event - send authorization."""
        logger.info("WebSocket connected, sending authorization...")
        auth_msg = {
            "authorize": self.api_token,
            "req_id": self._get_req_id()
        }
        ws.send(json.dumps(auth_msg))
    
    def _on_ws_message(self, ws, message):
        """Handle incoming WebSocket messages."""
        try:
            data = json.loads(message)
            
            # Handle errors
            if "error" in data:
                logger.error(f"Deriv API error: {data['error']}")
                self._handle_error_response(data)
                return
            
            # Handle authorization response
            if "authorize" in data:
                self._handle_authorize(data["authorize"])
                return
            
            # Handle balance updates
            if "balance" in data:
                self._handle_balance(data["balance"])
                return
            
            # Handle tick data
            if "tick" in data:
                self._handle_tick(data["tick"])
                return
            
            # Handle proposal/open contract
            if "buy" in data:
                self._handle_buy_response(data)
                return
            
            # Handle proposal stream
            if "proposal" in data:
                self._handle_proposal(data["proposal"])
                return
            
            # Handle portfolio/positions
            if "portfolio" in data:
                self._handle_portfolio(data["portfolio"])
                return
            
            # Handle transaction statements
            if "statement" in data:
                self._handle_statement(data["statement"])
                return
            
            # Handle active symbols
            if "active_symbols" in data:
                self._handle_active_symbols(data["active_symbols"])
                return
            
            # Handle forget/unsubscribe responses
            if "forget" in data or "forget_all" in data:
                return
            
            # Handle pong
            if "pong" in data:
                return
            
            # Handle ping from server
            if "ping" in data:
                ws.send(json.dumps({"pong": True}))
                return
            
            logger.debug(f"Unhandled message: {data}")
            
        except Exception as e:
            logger.error(f"Error processing WebSocket message: {e}")
    
    def _on_ws_error(self, ws, error):
        """Handle WebSocket errors."""
        logger.error(f"Deriv WebSocket error: {error}")
        self._connected = False
    
    def _on_ws_close(self, ws, close_status_code, close_msg):
        """Handle WebSocket close event."""
        logger.info(f"Deriv WebSocket closed: {close_status_code} - {close_msg}")
        self._connected = False
        self._authorized = False
    
    def _send_request(self, request: Dict[str, Any], callback: Optional[Callable] = None) -> int:
        """Send request via WebSocket.
        
        Args:
            request: Request dictionary.
            callback: Optional callback for response.
            
        Returns:
            Request ID.
        """
        req_id = self._get_req_id()
        request["req_id"] = req_id
        
        if callback:
            self._pending_requests[req_id] = callback
        
        if self._ws and self._connected:
            self._ws.send(json.dumps(request))
        else:
            raise ConnectionError("WebSocket not connected")
        
        return req_id
    
    def _handle_error_response(self, data: Dict):
        """Handle error responses from API."""
        req_id = data.get("req_id", "")
        if req_id in self._pending_requests:
            callback = self._pending_requests.pop(req_id)
            if callback:
                callback(None, data.get("error"))
    
    def _handle_authorize(self, auth_data: Dict):
        """Handle authorization response."""
        if "email" in auth_data:
            self._authorized = True
            logger.info(f"Authorized as {auth_data['email']}")
            # Subscribe to balance updates
            self._subscribe_balance()
        else:
            logger.error(f"Authorization failed: {auth_data}")
    
    def _subscribe_balance(self):
        """Subscribe to balance updates."""
        self._send_request({
            "balance": 1,
            "subscribe": 1
        })
    
    def _handle_balance(self, balance_data: Dict):
        """Handle balance update."""
        try:
            with self._lock:
                self._account_info = AccountInfo(
                    balance=Decimal(str(balance_data.get("balance", 0))),
                    equity=Decimal(str(balance_data.get("balance", 0))),  # Deriv uses balance as equity
                    margin=Decimal(str(balance_data.get("margin", 0))),
                    free_margin=Decimal(str(balance_data.get("balance", 0))),
                    currency=balance_data.get("currency", "USD"),
                    account_id=balance_data.get("loginid"),
                    account_type="demo" if self.demo_mode else "real"
                )
        except Exception as e:
            logger.error(f"Error handling balance: {e}")
    
    def _handle_tick(self, tick_data: Dict):
        """Handle price tick update."""
        try:
            symbol = tick_data.get("symbol", "")
            tick = Tick(
                symbol=symbol,
                bid=Decimal(str(tick_data.get("bid", 0))),
                ask=Decimal(str(tick_data.get("ask", 0))),
                timestamp=datetime.utcnow(),
                volume=Decimal(str(tick_data.get("volume", 0)))
            )
            with self._lock:
                self._tick_data[symbol] = tick
            self._notify_price_tick(tick)
        except Exception as e:
            logger.error(f"Error handling tick: {e}")
    
    def _handle_buy_response(self, data: Dict):
        """Handle buy/contract response."""
        req_id = data.get("req_id", "")
        if req_id in self._pending_requests:
            callback = self._pending_requests.pop(req_id)
            callback(data.get("buy"), None)
    
    def _handle_proposal(self, proposal_data: Dict):
        """Handle proposal response."""
        req_id = proposal_data.get("req_id", "")
        if req_id in self._pending_requests:
            callback = self._pending_requests.pop(req_id)
            callback(proposal_data, None)
    
    def _handle_portfolio(self, portfolio_data: Dict):
        """Handle portfolio/positions data."""
        try:
            contracts = portfolio_data.get("contracts", [])
            with self._lock:
                self._positions = {}
                for contract in contracts:
                    # Map Deriv contract to Position
                    symbol = contract.get("symbol", "")
                    is_buy = contract.get("is_buy", True)
                    position = Position(
                        symbol=symbol,
                        side=OrderSide.BUY if is_buy else OrderSide.SELL,
                        quantity=Decimal(str(contract.get("lot_size", 1))),
                        entry_price=Decimal(str(contract.get("entry_price", 0))),
                        current_price=Decimal(str(contract.get("current_price", 0))),
                        unrealized_pnl=Decimal(str(contract.get("profit", 0))),
                        position_id=str(contract.get("id", "")),
                        open_time=datetime.fromtimestamp(contract.get("purchase_time", 0))
                    )
                    self._positions[symbol] = position
        except Exception as e:
            logger.error(f"Error handling portfolio: {e}")
    
    def _handle_statement(self, statement_data: Dict):
        """Handle transaction statement."""
        pass  # Implement if needed for order tracking
    
    def _handle_active_symbols(self, symbols_data: List[Dict]):
        """Handle active symbols list."""
        self._symbols = [s.get("symbol", "") for s in symbols_data]
        logger.info(f"Loaded {len(self._symbols)} available symbols")
    
    def _load_symbols(self):
        """Load available trading symbols."""
        self._send_request({
            "active_symbols": "brief",
            "product_type": "basic"
        })
    
    def get_account_info(self) -> AccountInfo:
        """Get current account information."""
        # Request fresh balance
        self._send_request({"balance": 1})
        time.sleep(0.5)  # Wait for response
        
        with self._lock:
            if self._account_info:
                return self._account_info
            
        # Return default if not yet received
        return AccountInfo(
            balance=Decimal("0"),
            equity=Decimal("0"),
            margin=Decimal("0"),
            free_margin=Decimal("0"),
            currency="USD",
            account_type="demo" if self.demo_mode else "real"
        )
    
    def get_positions(self) -> List[Position]:
        """Get all open positions."""
        # Request portfolio update
        self._send_request({"portfolio": 1})
        time.sleep(0.5)
        
        with self._lock:
            return list(self._positions.values())
    
    def place_order(self, order: Order) -> Order:
        """Place a new order on Deriv.
        
        Deriv uses a proposal-based system:
        1. Request proposal for the trade
        2. Execute buy using proposal ID
        """
        if not self._authorized:
            raise ConnectionError("Not authorized")
        
        try:
            # Build parameters based on order type
            contract_type = self._map_order_to_contract_type(order)
            
            # Get current price for limit/stop orders
            price = order.price or order.stop_price
            
            proposal_request = {
                "proposal": 1,
                "symbol": order.symbol,
                "contract_type": contract_type,
                "currency": "USD",
                "amount": float(order.quantity),
                "basis": "stake",  # or "payout"
            }
            
            # Add duration for non-market orders
            if order.order_type == OrderType.MARKET:
                proposal_request["duration"] = 1
                proposal_request["duration_unit"] = "m"
            
            # Send proposal request and wait for response
            response_event = threading.Event()
            proposal_result = [None]
            error_result = [None]
            
            def proposal_callback(data, error):
                proposal_result[0] = data
                error_result[0] = error
                response_event.set()
            
            self._send_request(proposal_request, proposal_callback)
            response_event.wait(timeout=5)
            
            if error_result[0]:
                order.status = OrderStatus.REJECTED
                order.metadata["error"] = str(error_result[0])
                return order
            
            proposal = proposal_result[0]
            if not proposal or "id" not in proposal:
                order.status = OrderStatus.REJECTED
                return order
            
            # Execute the trade using proposal
            buy_request = {
                "buy": proposal["id"],
                "price": float(proposal.get("ask_price", 0))
            }
            
            buy_event = threading.Event()
            buy_result = [None]
            buy_error = [None]
            
            def buy_callback(data, error):
                buy_result[0] = data
                buy_error[0] = error
                buy_event.set()
            
            self._send_request(buy_request, buy_callback)
            buy_event.wait(timeout=5)
            
            if buy_error[0]:
                order.status = OrderStatus.REJECTED
                order.metadata["error"] = str(buy_error[0])
                return order
            
            buy_data = buy_result[0]
            if buy_data:
                order.order_id = str(buy_data.get("contract_id", ""))
                order.status = OrderStatus.FILLED
                order.filled_quantity = order.quantity
                order.avg_fill_price = Decimal(str(buy_data.get("buy_price", 0)))
                order.created_at = datetime.utcnow()
                
                # Store in orders cache
                with self._lock:
                    self._orders[order.order_id] = order
                
                logger.info(f"Order placed: {order.order_id} - {order.symbol} {order.side.value}")
            else:
                order.status = OrderStatus.REJECTED
            
            return order
            
        except Exception as e:
            logger.error(f"Error placing order: {e}")
            order.status = OrderStatus.REJECTED
            order.metadata["error"] = str(e)
            return order
    
    def _map_order_to_contract_type(self, order: Order) -> str:
        """Map order side/type to Deriv contract type."""
        # Deriv contract types
        if order.side == OrderSide.BUY:
            return "CALL"  # Rise
        else:
            return "PUT"  # Fall
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel a pending order (if supported by contract type).
        
        Note: Many Deriv contracts cannot be cancelled once bought.
        Early close may be available for some trades.
        """
        try:
            self._send_request({
                "sell": order_id,
                "price": 0  # Market sell
            })
            return True
        except Exception as e:
            logger.error(f"Error cancelling order: {e}")
            return False
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order details by ID."""
        with self._lock:
            return self._orders.get(order_id)
    
    def get_historical_candles(
        self,
        symbol: str,
        timeframe: str,
        count: int = 100,
        since: Optional[datetime] = None
    ) -> List[Candle]:
        """Get historical tick data."""
        try:
            # Convert timeframe to Deriv format
            granularity = self._timeframe_to_seconds(timeframe)
            
            request = {
                "ticks_history": symbol,
                "adjust_start_time": 1,
                "count": count,
                "end": "latest",
                "granularity": granularity,
                "style": "candles"
            }
            
            response_event = threading.Event()
            result = [None]
            
            def callback(data, error):
                result[0] = data
                response_event.set()
            
            self._send_request(request, callback)
            response_event.wait(timeout=10)
            
            if result[0] and "candles" in result[0]:
                candles = []
                for c in result[0]["candles"]:
                    candle = Candle(
                        symbol=symbol,
                        timeframe=timeframe,
                        open=Decimal(str(c.get("open", 0))),
                        high=Decimal(str(c.get("high", 0))),
                        low=Decimal(str(c.get("low", 0))),
                        close=Decimal(str(c.get("close", 0))),
                        volume=Decimal(str(c.get("volume", 0))),
                        timestamp=datetime.fromtimestamp(c.get("epoch", 0))
                    )
                    candles.append(candle)
                return candles
            
            return []
            
        except Exception as e:
            logger.error(f"Error getting historical data: {e}")
            return []
    
    def _timeframe_to_seconds(self, timeframe: str) -> int:
        """Convert timeframe string to seconds."""
        mapping = {
            "1m": 60,
            "5m": 300,
            "15m": 900,
            "30m": 1800,
            "1h": 3600,
            "4h": 14400,
            "1d": 86400,
        }
        return mapping.get(timeframe, 3600)
    
    def get_tick(self, symbol: str) -> Tick:
        """Get current price for symbol."""
        # Subscribe to tick stream
        self._send_request({
            "ticks": symbol,
            "subscribe": 1
        })
        
        # Wait for tick data
        timeout = 5
        start = time.time()
        while time.time() - start < timeout:
            with self._lock:
                if symbol in self._tick_data:
                    return self._tick_data[symbol]
            time.sleep(0.1)
        
        # Return empty tick if timeout
        return Tick(
            symbol=symbol,
            bid=Decimal("0"),
            ask=Decimal("0"),
            timestamp=datetime.utcnow()
        )
    
    def get_available_symbols(self) -> List[str]:
        """Get list of tradable symbols."""
        if not self._symbols:
            self._load_symbols()
            time.sleep(1)  # Wait for response
        return self._symbols.copy()
    
    def subscribe_ticks(self, symbol: str) -> None:
        """Subscribe to real-time ticks for a symbol."""
        self._send_request({
            "ticks": symbol,
            "subscribe": 1
        })
    
    def unsubscribe_ticks(self, symbol: str) -> None:
        """Unsubscribe from tick stream."""
        self._send_request({
            "forget": symbol
        })
