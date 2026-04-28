"""Price action analysis tools for tick data from Deriv.

Pure price action analysis without traditional indicators.
Focuses on market microstructure, momentum, and order flow.
"""

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional

import pandas as pd
import numpy as np
from langchain_core.tools import tool
from typing import Annotated


@dataclass
class TickData:
    """Container for tick data with analysis."""
    price: float
    timestamp: datetime
    bid: float = 0.0
    ask: float = 0.0
    spread: float = 0.0


@dataclass
class PriceActionAnalysis:
    """Results of price action analysis."""
    symbol: str
    duration_seconds: int
    tick_count: int
    
    # Market Structure
    price_range: float = 0.0
    volatility: float = 0.0
    trend: str = "NEUTRAL"
    trend_strength: float = 0.0
    
    # Momentum
    momentum: float = 0.0
    acceleration: float = 0.0
    velocity: float = 0.0
    
    # Pressure Analysis
    pressure: str = "NEUTRAL"
    pressure_ratio: float = 0.5
    up_ticks: int = 0
    down_ticks: int = 0
    
    # Key Levels
    session_high: float = 0.0
    session_low: float = 0.0
    vwap: float = 0.0
    current_price: float = 0.0
    vwap_distance: float = 0.0
    
    # Microstructure
    consecutive_direction: str = "NONE"
    consecutive_count: int = 0
    avg_tick_size: float = 0.0
    
    # Signal
    signal: str = "NEUTRAL"
    confidence: float = 0.0
    reasoning: str = ""


class TickCollector:
    """Collects and buffers tick data from Deriv broker."""
    
    def __init__(self, broker):
        self.broker = broker
        self.ticks: List[TickData] = []
        self._lock = threading.Lock()
        self._callback_id: Optional[str] = None
        
    def start_collection(self, symbol: str, duration_seconds: int) -> List[TickData]:
        """Collect ticks for specified duration."""
        self.ticks = []
        
        # Subscribe to ticks
        self.broker.subscribe_ticks(symbol)
        
        # Register callback
        def on_tick(tick):
            with self._lock:
                self.ticks.append(TickData(
                    price=float((tick.bid + tick.ask) / 2),
                    timestamp=tick.timestamp,
                    bid=float(tick.bid),
                    ask=float(tick.ask),
                    spread=float(tick.ask - tick.bid)
                ))
        
        self.broker.on_price_tick(on_tick)
        
        # Wait for collection
        time.sleep(duration_seconds)
        
        # Unsubscribe
        self.broker.unsubscribe_ticks(symbol)
        
        with self._lock:
            return self.ticks.copy()


def analyze_price_action(ticks: List[TickData], symbol: str) -> PriceActionAnalysis:
    """Perform pure price action analysis on collected ticks."""
    
    if len(ticks) < 10:
        return PriceActionAnalysis(
            symbol=symbol,
            duration_seconds=0,
            tick_count=len(ticks),
            reasoning="Insufficient tick data for analysis (need at least 10 ticks)"
        )
    
    # Extract price series
    prices = np.array([t.price for t in ticks])
    timestamps = [t.timestamp for t in ticks]
    duration = (timestamps[-1] - timestamps[0]).total_seconds() if len(timestamps) > 1 else 1
    
    # Basic metrics
    session_high = float(np.max(prices))
    session_low = float(np.min(prices))
    price_range = session_high - session_low
    current_price = float(prices[-1])
    
    # Calculate returns (price changes)
    returns = np.diff(prices)
    
    # Volatility (standard deviation of returns)
    volatility = float(np.std(returns)) if len(returns) > 0 else 0.0
    
    # Trend analysis using linear regression
    x = np.arange(len(prices))
    if len(prices) > 1:
        slope, intercept = np.polyfit(x, prices, 1)
        # Normalize slope by average price to get relative trend
        avg_price = np.mean(prices)
        trend_strength = abs(slope) / (avg_price + 1e-10) * 1000  # Scale for readability
        
        if slope > 0.0001 * avg_price:
            trend = "UP"
        elif slope < -0.0001 * avg_price:
            trend = "DOWN"
        else:
            trend = "SIDEWAYS"
    else:
        slope = 0
        trend = "NEUTRAL"
        trend_strength = 0
    
    # Momentum (average return)
    momentum = float(np.mean(returns)) if len(returns) > 0 else 0.0
    
    # Acceleration (change in momentum)
    if len(returns) > 2:
        accel = float(np.mean(np.diff(returns)))
    else:
        accel = 0.0
    
    # Velocity (ticks per second)
    velocity = len(ticks) / max(duration, 1)
    
    # VWAP (simplified - using mean as approximation)
    vwap = float(np.mean(prices))
    vwap_distance = current_price - vwap
    
    # Pressure analysis (upticks vs downticks)
    up_ticks = int(np.sum(returns > 0))
    down_ticks = int(np.sum(returns < 0))
    total_moves = up_ticks + down_ticks
    
    if total_moves > 0:
        if up_ticks > down_ticks:
            pressure = "BULLISH"
            pressure_ratio = up_ticks / total_moves
        elif down_ticks > up_ticks:
            pressure = "BEARISH"
            pressure_ratio = down_ticks / total_moves
        else:
            pressure = "NEUTRAL"
            pressure_ratio = 0.5
    else:
        pressure = "NEUTRAL"
        pressure_ratio = 0.5
    
    # Consecutive moves analysis
    max_consecutive = _analyze_consecutive_moves(returns)
    cons_dir = max_consecutive[0] if max_consecutive[0] in ["UP", "DOWN"] else "NONE"
    cons_count = max_consecutive[1]
    
    # Average tick size
    avg_tick_size = float(np.mean(np.abs(returns))) if len(returns) > 0 else 0.0
    
    # Signal generation
    signal, confidence, reasoning = _generate_signal(
        trend=trend,
        trend_strength=trend_strength,
        pressure=pressure,
        pressure_ratio=pressure_ratio,
        momentum=momentum,
        volatility=volatility,
        cons_dir=cons_dir,
        cons_count=cons_count,
        vwap_distance=vwap_distance,
        vwap=vwap
    )
    
    return PriceActionAnalysis(
        symbol=symbol,
        duration_seconds=int(duration),
        tick_count=len(ticks),
        price_range=price_range,
        volatility=volatility,
        trend=trend,
        trend_strength=trend_strength,
        momentum=momentum,
        acceleration=accel,
        velocity=velocity,
        pressure=pressure,
        pressure_ratio=pressure_ratio,
        up_ticks=up_ticks,
        down_ticks=down_ticks,
        session_high=session_high,
        session_low=session_low,
        vwap=vwap,
        current_price=current_price,
        vwap_distance=vwap_distance,
        consecutive_direction=cons_dir,
        consecutive_count=cons_count,
        avg_tick_size=avg_tick_size,
        signal=signal,
        confidence=confidence,
        reasoning=reasoning
    )


def _analyze_consecutive_moves(returns: np.ndarray) -> tuple:
    """Find longest consecutive directional move."""
    if len(returns) == 0:
        return ("NONE", 0)
    
    max_up = 0
    max_down = 0
    current_up = 0
    current_down = 0
    
    for r in returns:
        if r > 0:
            current_up += 1
            current_down = 0
            max_up = max(max_up, current_up)
        elif r < 0:
            current_down += 1
            current_up = 0
            max_down = max(max_down, current_down)
        else:
            current_up = 0
            current_down = 0
    
    if max_up > max_down:
        return ("UP", max_up)
    elif max_down > max_up:
        return ("DOWN", max_down)
    else:
        return ("NONE", max(1, max_up))


def _generate_signal(
    trend: str,
    trend_strength: float,
    pressure: str,
    pressure_ratio: float,
    momentum: float,
    volatility: float,
    cons_dir: str,
    cons_count: int,
    vwap_distance: float,
    vwap: float
) -> tuple:
    """Generate trading signal from analysis components."""
    
    factors = []
    score = 0
    max_score = 0
    
    # Trend alignment (weight: 2)
    max_score += 2
    if trend == "UP":
        score += 2
        factors.append("uptrend")
    elif trend == "DOWN":
        score -= 2
        factors.append("downtrend")
    
    # Pressure alignment (weight: 2)
    max_score += 2
    if pressure == "BULLISH":
        score += 2 * pressure_ratio
        factors.append(f"bullish pressure ({pressure_ratio:.0%})")
    elif pressure == "BEARISH":
        score -= 2 * pressure_ratio
        factors.append(f"bearish pressure ({pressure_ratio:.0%})")
    
    # Momentum check (weight: 1)
    if abs(momentum) > volatility * 0.5:
        max_score += 1
        if momentum > 0:
            score += 1
            factors.append("positive momentum")
        else:
            score -= 1
            factors.append("negative momentum")
    
    # Consecutive moves (weight: 1)
    if cons_count >= 5:
        max_score += 1
        if cons_dir == "UP":
            score += 1
            factors.append(f"{cons_count} consecutive up moves")
        elif cons_dir == "DOWN":
            score -= 1
            factors.append(f"{cons_count} consecutive down moves")
    
    # VWAP deviation (weight: 1)
    vwap_pct = abs(vwap_distance) / vwap if vwap > 0 else 0
    if vwap_pct > 0.001:  # 0.1% deviation
        max_score += 1
        if vwap_distance > 0:
            score += 1
            factors.append("price above VWAP")
        else:
            score -= 1
            factors.append("price below VWAP")
    
    # Calculate confidence (0-100%)
    confidence = min(abs(score) / max(max_score, 1), 1.0)
    
    # Determine signal
    if score >= 3:
        signal = "STRONG_BUY"
    elif score >= 1.5:
        signal = "BUY"
    elif score <= -3:
        signal = "STRONG_SELL"
    elif score <= -1.5:
        signal = "SELL"
    else:
        signal = "NEUTRAL"
    
    # Build reasoning
    if factors:
        reasoning = f"Signal based on: {', '.join(factors)}. "
        reasoning += f"Overall score: {score:+.1f}/{max_score} (confidence: {confidence:.0%})"
    else:
        reasoning = "No clear directional factors detected. Market appears balanced."
    
    return signal, confidence, reasoning


def format_analysis_report(analysis: PriceActionAnalysis) -> str:
    """Format analysis as markdown report."""
    return f"""
## Price Action Analysis: {analysis.symbol}

**Collection Period**: {analysis.duration_seconds}s | **Ticks Collected**: {analysis.tick_count}

### Market Structure
| Metric | Value |
|--------|-------|
| Price Range | {analysis.price_range:.5f} |
| Volatility (std) | {analysis.volatility:.6f} |
| Trend Direction | {analysis.trend} |
| Trend Strength | {analysis.trend_strength:.3f} |

### Momentum & Velocity
| Metric | Value |
|--------|-------|
| Momentum | {analysis.momentum:+.6f} |
| Acceleration | {analysis.acceleration:+.6f} |
| Tick Velocity | {analysis.velocity:.1f} ticks/sec |
| Avg Tick Size | {analysis.avg_tick_size:.6f} |

### Key Levels
| Level | Value |
|-------|-------|
| Session High | {analysis.session_high:.5f} |
| Session Low | {analysis.session_low:.5f} |
| VWAP | {analysis.vwap:.5f} |
| Current Price | {analysis.current_price:.5f} |
| Distance from VWAP | {analysis.vwap_distance:+.5f} |

### Order Flow Pressure
| Metric | Value |
|--------|-------|
| Pressure Direction | {analysis.pressure} |
| Pressure Ratio | {analysis.pressure_ratio:.1%} |
| Up Ticks | {analysis.up_ticks} |
| Down Ticks | {analysis.down_ticks} |

### Microstructure
| Metric | Value |
|--------|-------|
| Consecutive Direction | {analysis.consecutive_direction} |
| Consecutive Count | {analysis.consecutive_count} |

### Signal
**Signal**: {analysis.signal}
**Confidence**: {analysis.confidence:.0%}

**Reasoning**: {analysis.reasoning}
"""


@tool
def get_price_action_analysis(
    symbol: Annotated[str, "The trading symbol (e.g., 'R_100' for Volatility 100 Index)"],
    duration_seconds: Annotated[int, "Duration to collect tick data in seconds"] = 30,
    broker_config: Annotated[Optional[str], "JSON string with broker config (api_token, app_id)"] = None,
) -> str:
    """
    Analyze pure price action on tick data from Deriv.
    
    Collects real-time tick data and performs microstructure analysis without
    traditional indicators. Returns directional signals based on:
    - Market structure and trend
    - Momentum and acceleration
    - Order flow pressure (uptick/downtick ratio)
    - Key levels (VWAP, session high/low)
    - Consecutive move patterns
    
    Use this for understanding immediate market direction on synthetic indices.
    """
    try:
        # Import here to avoid circular dependencies
        from tradingagents.brokers import DerivBroker
        
        # Parse broker config if provided
        config = {}
        if broker_config:
            try:
                config = json.loads(broker_config)
            except json.JSONDecodeError:
                return "Error: Invalid broker_config JSON"
        
        # Ensure required config
        if "api_token" not in config:
            import os
            config["api_token"] = os.getenv("DERIV_API_TOKEN", "")
        
        if "app_id" not in config:
            config["app_id"] = os.getenv("DERIV_APP_ID", "61554")
        
        config["demo"] = True  # Always use demo for safety
        
        if not config.get("api_token"):
            return "Error: DERIV_API_TOKEN not provided. Set it in environment or pass in broker_config."
        
        # Initialize broker
        broker = DerivBroker(config)
        if not broker.connect():
            return "Error: Failed to connect to Deriv API"
        
        try:
            # Collect ticks
            collector = TickCollector(broker)
            ticks = collector.start_collection(symbol, duration_seconds)
            
            if len(ticks) < 5:
                return f"Error: Only collected {len(ticks)} ticks. Need at least 5 for analysis."
            
            # Analyze
            analysis = analyze_price_action(ticks, symbol)
            
            # Format report
            return format_analysis_report(analysis)
            
        finally:
            broker.disconnect()
            
    except Exception as e:
        return f"Error in price action analysis: {str(e)}"


# Standalone analysis function for programmatic use
def run_price_action_analysis(
    broker,
    symbol: str,
    duration_seconds: int = 30
) -> PriceActionAnalysis:
    """Run price action analysis with an existing broker connection."""
    collector = TickCollector(broker)
    ticks = collector.start_collection(symbol, duration_seconds)
    return analyze_price_action(ticks, symbol)
