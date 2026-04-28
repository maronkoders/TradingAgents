"""Broker integration module for TradingAgents.

This module provides connectors for various brokers including:
- Deriv (REST API + WebSocket)
- Weltrade (MT5 via zeroMQ)
- JustMarkets (MT4/MT5 via zeroMQ)
"""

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
from tradingagents.brokers.deriv import DerivBroker
from tradingagents.brokers.factory import BrokerFactory, get_broker_from_config

__all__ = [
    "BaseBroker",
    "Order",
    "OrderType",
    "OrderSide",
    "OrderStatus",
    "Position",
    "AccountInfo",
    "Tick",
    "Candle",
    "DerivBroker",
    "BrokerFactory",
    "get_broker_from_config",
]
