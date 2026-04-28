#!/usr/bin/env python3
"""Test script for the Price Action Analysis tool.

This script tests the pure price action analysis on tick data from Deriv.
It collects real-time ticks and performs microstructure analysis.

Usage:
    python scripts/test_price_action.py
    
    # Or with specific symbol and duration:
    python scripts/test_price_action.py --symbol R_100 --duration 60
    
    # List available synthetic indices:
    python scripts/test_price_action.py --list-symbols

Environment Variables:
    DERIV_API_TOKEN - Your Deriv API token (required)
    DERIV_APP_ID - Your Deriv app ID (default: 61554)
"""

import argparse
import os
import sys
import time
from decimal import Decimal

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradingagents.brokers import DerivBroker
from tradingagents.agents.utils.price_action_tools import (
    TickCollector,
    analyze_price_action,
    format_analysis_report,
    run_price_action_analysis,
)


def get_credentials():
    """Get Deriv API credentials."""
    api_token = os.getenv("DERIV_API_TOKEN")
    app_id = os.getenv("DERIV_APP_ID", "61554")
    
    if not api_token:
        print("No DERIV_API_TOKEN environment variable found.")
        print("Get your API token from: https://app.deriv.com/account/api-token")
        api_token = input("\nEnter your Deriv API token: ").strip()
    
    if not api_token:
        print("Error: API token is required")
        sys.exit(1)
    
    return api_token, app_id


def list_synthetic_indices(broker):
    """List available synthetic indices from Deriv."""
    print("\n" + "=" * 60)
    print("Available Synthetic Indices")
    print("=" * 60)
    
    symbols = broker.get_available_symbols()
    
    # Filter for synthetic indices
    synthetic = [s for s in symbols if s.startswith(("R_", "1HZ", "JD"))]
    forex = [s for s in symbols if s.startswith("frx")][:10]
    
    print("\nSynthetic Indices (Volatility & Jump Indices):")
    for symbol in sorted(synthetic):
        print(f"  - {symbol}")
    
    print("\nSample Forex Pairs:")
    for symbol in sorted(forex):
        print(f"  - {symbol}")
    
    return synthetic


def test_price_action_analysis(broker, symbol: str, duration: int):
    """Run a single price action analysis test."""
    print("\n" + "=" * 60)
    print(f"Price Action Analysis Test: {symbol}")
    print("=" * 60)
    
    print(f"\nCollecting tick data for {duration} seconds...")
    print("(Please wait, analyzing market microstructure in real-time)")
    
    # Run analysis
    analysis = run_price_action_analysis(broker, symbol, duration)
    
    # Print results
    print("\n" + format_analysis_report(analysis))
    
    return analysis


def test_multiple_durations(broker, symbol: str):
    """Test analysis at different time scales."""
    print("\n" + "=" * 60)
    print(f"Multi-Timeframe Analysis: {symbol}")
    print("=" * 60)
    
    durations = [10, 30, 60]
    results = []
    
    for duration in durations:
        print(f"\n--- Testing {duration}s collection ---")
        analysis = run_price_action_analysis(broker, symbol, duration)
        results.append((duration, analysis))
        
        print(f"Duration: {duration}s | Ticks: {analysis.tick_count}")
        print(f"Signal: {analysis.signal} (confidence: {analysis.confidence:.0%})")
        print(f"Trend: {analysis.trend} | Pressure: {analysis.pressure}")
        time.sleep(2)  # Brief pause between tests
    
    # Summary
    print("\n" + "=" * 60)
    print("Summary Across Timeframes")
    print("=" * 60)
    print(f"{'Duration':<12} {'Ticks':<8} {'Signal':<15} {'Confidence':<12} {'Trend'}")
    print("-" * 60)
    for duration, analysis in results:
        print(f"{duration}s{'':<10} {analysis.tick_count:<8} {analysis.signal:<15} "
              f"{analysis.confidence:.0%}{'':<6} {analysis.trend}")


def test_continuous_analysis(broker, symbol: str, iterations: int = 5):
    """Run continuous analysis to detect market regime changes."""
    print("\n" + "=" * 60)
    print(f"Continuous Analysis: {symbol}")
    print("=" * 60)
    print(f"Running {iterations} consecutive analyses (15s each)...")
    
    signals = []
    
    for i in range(iterations):
        print(f"\n--- Analysis {i+1}/{iterations} ---")
        analysis = run_price_action_analysis(broker, symbol, 15)
        signals.append(analysis.signal)
        
        print(f"Signal: {analysis.signal} | Confidence: {analysis.confidence:.0%} | "
              f"Pressure: {analysis.pressure} | Trend: {analysis.trend}")
        
        if i < iterations - 1:
            print("Waiting 2s before next collection...")
            time.sleep(2)
    
    # Signal stability analysis
    print("\n" + "=" * 60)
    print("Signal Stability Analysis")
    print("=" * 60)
    
    from collections import Counter
    signal_counts = Counter(signals)
    
    print(f"Signal distribution over {iterations} samples:")
    for signal, count in signal_counts.most_common():
        pct = count / len(signals) * 100
        print(f"  {signal}: {count}/{len(signals)} ({pct:.0f}%)")
    
    # Determine consensus
    most_common = signal_counts.most_common(1)[0]
    if most_common[1] >= iterations * 0.6:
        print(f"\nConsensus: {most_common[0]} (appeared in {most_common[1]}/{iterations} samples)")
    else:
        print(f"\nNo clear consensus - market is mixed or changing")


def compare_symbols(broker, symbols: list, duration: int = 30):
    """Compare price action across multiple symbols."""
    print("\n" + "=" * 60)
    print("Multi-Symbol Comparison")
    print("=" * 60)
    
    results = []
    
    for symbol in symbols:
        print(f"\nAnalyzing {symbol}...")
        analysis = run_price_action_analysis(broker, symbol, duration)
        results.append((symbol, analysis))
        print(f"  Signal: {analysis.signal} | Confidence: {analysis.confidence:.0%}")
        time.sleep(1)
    
    # Comparison table
    print("\n" + "=" * 60)
    print("Comparison Results")
    print("=" * 60)
    print(f"{'Symbol':<15} {'Signal':<15} {'Confidence':<12} {'Trend':<10} {'Pressure'}")
    print("-" * 70)
    
    for symbol, analysis in results:
        print(f"{symbol:<15} {analysis.signal:<15} {analysis.confidence:.0%}{'':<6} "
              f"{analysis.trend:<10} {analysis.pressure}")
    
    # Identify strongest opportunities
    bullish = [(s, a) for s, a in results if "BUY" in a.signal and a.confidence > 0.5]
    bearish = [(s, a) for s, a in results if "SELL" in a.signal and a.confidence > 0.5]
    
    if bullish:
        print(f"\nBullish opportunities: {', '.join(s for s, _ in bullish)}")
    if bearish:
        print(f"Bearish opportunities: {', '.join(s for s, _ in bearish)}")


def main():
    parser = argparse.ArgumentParser(
        description="Test Price Action Analysis tool with Deriv tick data"
    )
    parser.add_argument(
        "--symbol",
        default="R_100",
        help="Symbol to analyze (default: R_100)"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=30,
        help="Collection duration in seconds (default: 30)"
    )
    parser.add_argument(
        "--list-symbols",
        action="store_true",
        help="List available synthetic indices and exit"
    )
    parser.add_argument(
        "--multi-timeframe",
        action="store_true",
        help="Test multiple timeframes"
    )
    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Run continuous analysis for regime detection"
    )
    parser.add_argument(
        "--compare",
        nargs="+",
        help="Compare multiple symbols (space-separated)"
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=5,
        help="Iterations for continuous mode (default: 5)"
    )
    
    args = parser.parse_args()
    
    # Get credentials
    api_token, app_id = get_credentials()
    
    # Initialize broker
    config = {
        "api_token": api_token,
        "app_id": app_id,
        "demo": True,
    }
    
    print("\n" + "=" * 60)
    print("TradingAgents Price Action Analysis Test")
    print("=" * 60)
    print(f"Connecting to Deriv (demo mode, app_id={app_id})...")
    
    broker = DerivBroker(config)
    if not broker.connect():
        print("❌ Failed to connect to Deriv")
        sys.exit(1)
    
    print("✅ Connected successfully")
    time.sleep(1)  # Wait for initial data
    
    try:
        # Just list symbols and exit
        if args.list_symbols:
            list_synthetic_indices(broker)
            return
        
        # Multi-symbol comparison
        if args.compare:
            compare_symbols(broker, args.compare, args.duration)
            return
        
        # Multi-timeframe test
        if args.multi_timeframe:
            test_multiple_durations(broker, args.symbol)
            return
        
        # Continuous analysis
        if args.continuous:
            test_continuous_analysis(broker, args.symbol, args.iterations)
            return
        
        # Single analysis (default)
        analysis = test_price_action_analysis(broker, args.symbol, args.duration)
        
        # Additional insights
        print("\n" + "=" * 60)
        print("Key Takeaways")
        print("=" * 60)
        
        if analysis.signal in ["STRONG_BUY", "BUY"]:
            print(f"🟢 BULLISH bias detected on {args.symbol}")
            print(f"   Confidence: {analysis.confidence:.0%}")
            print(f"   Consider: Long positions with stop below {analysis.session_low:.2f}")
        elif analysis.signal in ["STRONG_SELL", "SELL"]:
            print(f"🔴 BEARISH bias detected on {args.symbol}")
            print(f"   Confidence: {analysis.confidence:.0%}")
            print(f"   Consider: Short positions with stop above {analysis.session_high:.2f}")
        else:
            print(f"⚪ NEUTRAL/Mixed signals on {args.symbol}")
            print(f"   Confidence: {analysis.confidence:.0%}")
            print(f"   Consider: Staying flat or waiting for clearer direction")
        
        # Risk context
        print(f"\nRisk Context:")
        print(f"  - Current volatility: {analysis.volatility:.6f}")
        print(f"  - Session range: {analysis.price_range:.2f} points")
        print(f"  - Distance from VWAP: {analysis.vwap_distance:+.2f}")
        
    finally:
        print("\n" + "=" * 60)
        print("Disconnecting from Deriv...")
        broker.disconnect()
        print("✅ Disconnected successfully")
        print("=" * 60)


if __name__ == "__main__":
    main()
