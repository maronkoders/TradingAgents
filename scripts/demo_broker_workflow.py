#!/usr/bin/env python3
"""Demo script showing broker integration in TradingAgents workflow.

This script demonstrates how to use broker price action analysis alongside
traditional analysts in the TradingAgents framework.

Usage:
    # Use broker price action on R_100 with traditional analysts
    python scripts/demo_broker_workflow.py --broker deriv --symbol R_100
    
    # Broker-only analysis (no traditional analysts)
    python scripts/demo_broker_workflow.py --broker-only --symbol R_100
    
    # Compare broker analysis with traditional market analysis
    python scripts/demo_broker_workflow.py --compare --symbol R_100

Configuration:
    Set DERIV_API_TOKEN environment variable or configure in ~/.tradingagents/config
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.default_config import DEFAULT_CONFIG


def get_deriv_credentials():
    """Get Deriv API credentials from environment or user input."""
    api_token = os.getenv("DERIV_API_TOKEN")
    app_id = os.getenv("DERIV_APP_ID", "61554")
    
    if not api_token:
        print("\nNo DERIV_API_TOKEN environment variable found.")
        print("Get your API token from: https://app.deriv.com/account/api-token")
        api_token = input("Enter your Deriv API token: ").strip()
    
    if not api_token:
        print("Error: API token is required for broker integration")
        sys.exit(1)
    
    return api_token, app_id


def create_config_with_broker(
    broker_provider: str,
    api_token: str,
    app_id: str = "61554",
    demo: bool = True
):
    """Create configuration with broker enabled."""
    config = DEFAULT_CONFIG.copy()
    
    # Enable broker integration
    config["broker"] = {
        "enabled": True,
        "provider": broker_provider,
        "demo_mode": demo,
        "auto_execute": False,  # Manual execution for demo
        "risk_per_trade": 0.02,
        "max_position_size": 0.1,
        "price_action_duration": 30,  # Seconds of tick collection
        "credentials": {
            "deriv_api_token": api_token,
            "deriv_app_id": app_id,
        },
    }
    
    return config


def run_broker_workflow(
    broker_provider: str,
    chart_symbol: str,
    selected_analysts: list,
    config: dict,
    debug: bool = False
):
    """Run TradingAgents workflow with broker integration."""
    
    print("\n" + "=" * 70)
    print("TradingAgents with Broker Integration")
    print("=" * 70)
    print(f"Broker Provider: {broker_provider}")
    print(f"Chart Symbol: {chart_symbol}")
    print(f"Selected Analysts: {', '.join(selected_analysts)}")
    print("=" * 70)
    
    # Create graph instance
    graph = TradingAgentsGraph(
        selected_analysts=selected_analysts,
        debug=debug,
        config=config,
    )
    
    # Run analysis
    trade_date = datetime.now().strftime("%Y-%m-%d")
    company_name = chart_symbol  # Use symbol as company identifier
    
    print(f"\nRunning analysis for {company_name} on {trade_date}...")
    print("(This may take a minute, especially if collecting tick data)\n")
    
    try:
        # Pass broker parameters to propagate
        final_state, signal = graph.propagate(
            company_name=company_name,
            trade_date=trade_date,
            broker_provider=broker_provider,
            chart_symbol=chart_symbol,
        )
        
        # Print results
        print("\n" + "=" * 70)
        print("ANALYSIS RESULTS")
        print("=" * 70)
        
        # Show broker report if available
        broker_report = final_state.get("broker_price_action_report", "")
        if broker_report:
            print("\n📊 BROKER PRICE ACTION REPORT:")
            print("-" * 70)
            print(broker_report)
        
        # Show other reports
        if final_state.get("market_report"):
            print("\n📈 MARKET REPORT:")
            print("-" * 70)
            print(final_state["market_report"][:500] + "...")
        
        # Show final decision
        print("\n" + "=" * 70)
        print("FINAL TRADE DECISION")
        print("=" * 70)
        print(f"Signal: {signal}")
        print(f"\nFull Decision:\n{final_state['final_trade_decision']}")
        
        # Broker connection status
        if final_state.get("broker_connected"):
            print("\n✅ Broker Connection: Successfully connected and analyzed live tick data")
        else:
            print("\n⚠️ Broker Connection: Not connected (check API token and configuration)")
        
        return final_state, signal
        
    except Exception as e:
        print(f"\n❌ Error running workflow: {e}")
        import traceback
        traceback.print_exc()
        return None, None


def demo_broker_only(args):
    """Demo with only broker price action analyst."""
    api_token, app_id = get_deriv_credentials()
    
    config = create_config_with_broker(
        broker_provider=args.broker,
        api_token=api_token,
        app_id=app_id or args.app_id,
        demo=not args.real,
    )
    
    # Only use broker analyst
    selected_analysts = ["broker"]
    
    run_broker_workflow(
        broker_provider=args.broker,
        chart_symbol=args.symbol,
        selected_analysts=selected_analysts,
        config=config,
        debug=args.debug,
    )


def demo_mixed_analysis(args):
    """Demo with broker + traditional analysts."""
    api_token, app_id = get_deriv_credentials()
    
    config = create_config_with_broker(
        broker_provider=args.broker,
        api_token=api_token,
        app_id=app_id or args.app_id,
        demo=not args.real,
    )
    
    # Mix of broker and traditional analysts
    selected_analysts = ["broker", "market", "news"]
    
    run_broker_workflow(
        broker_provider=args.broker,
        chart_symbol=args.symbol,
        selected_analysts=selected_analysts,
        config=config,
        debug=args.debug,
    )


def demo_comparison(args):
    """Demo comparing broker analysis with traditional analysis."""
    api_token, app_id = get_deriv_credentials()
    
    print("\n" + "=" * 70)
    print("COMPARISON MODE: Broker vs Traditional Analysis")
    print("=" * 70)
    
    # First run: Broker only
    print("\n[1/2] Running BROKER price action analysis...")
    config_broker = create_config_with_broker(
        broker_provider=args.broker,
        api_token=api_token,
        app_id=app_id or args.app_id,
        demo=not args.real,
    )
    
    graph_broker = TradingAgentsGraph(
        selected_analysts=["broker"],
        config=config_broker,
    )
    
    trade_date = datetime.now().strftime("%Y-%m-%d")
    final_state_broker, signal_broker = graph_broker.propagate(
        company_name=args.symbol,
        trade_date=trade_date,
        broker_provider=args.broker,
        chart_symbol=args.symbol,
    )
    
    # Second run: Traditional market analyst only
    print("\n[2/2] Running TRADITIONAL market analysis...")
    config_traditional = DEFAULT_CONFIG.copy()
    # Disable broker for traditional run
    config_traditional["broker"] = {"enabled": False}
    
    graph_traditional = TradingAgentsGraph(
        selected_analysts=["market"],
        config=config_traditional,
    )
    
    final_state_trad, signal_trad = graph_traditional.propagate(
        company_name=args.symbol,  # Traditional analysis may need a stock ticker
        trade_date=trade_date,
    )
    
    # Compare results
    print("\n" + "=" * 70)
    print("COMPARISON RESULTS")
    print("=" * 70)
    
    print(f"\nBROKER ANALYSIS ({args.symbol}):")
    if final_state_broker.get("broker_price_action_report"):
        lines = final_state_broker["broker_price_action_report"].split("\n")
        signal_line = [l for l in lines if "Signal:" in l][:1]
        if signal_line:
            print(f"  {signal_line[0].strip()}")
    
    print(f"\nTRADITIONAL ANALYSIS ({args.symbol}):")
    print(f"  Signal: {signal_trad}")
    
    # Agreement analysis
    broker_signal = signal_broker if signal_broker else "NEUTRAL"
    trad_signal = signal_trad if signal_trad else "NEUTRAL"
    
    if ("BUY" in broker_signal and "BUY" in trad_signal) or \
       ("SELL" in broker_signal and "SELL" in trad_signal):
        print("\n✅ AGREEMENT: Both analyses align on direction")
    elif "NEUTRAL" in broker_signal or "NEUTRAL" in trad_signal:
        print("\n⚠️ MIXED: One analysis is neutral")
    else:
        print("\n❌ DISAGREEMENT: Analyses contradict each other")


def list_available_symbols(args):
    """List available symbols from Deriv."""
    api_token, app_id = get_deriv_credentials()
    
    from tradingagents.brokers import DerivBroker
    
    config = {
        "api_token": api_token,
        "app_id": app_id or args.app_id,
        "demo": not args.real,
    }
    
    print("\nConnecting to Deriv to list available symbols...")
    broker = DerivBroker(config)
    
    if not broker.connect():
        print("❌ Failed to connect")
        return
    
    try:
        symbols = broker.get_available_symbols()
        
        # Group by type
        synthetic = sorted([s for s in symbols if s.startswith(("R_", "1HZ", "JD"))])
        forex = sorted([s for s in symbols if s.startswith("frx")])
        commodities = sorted([s for s in symbols if any(x in s for x in ["OTC_", "WC_"])])
        
        print("\n" + "=" * 70)
        print("Available Symbols on Deriv")
        print("=" * 70)
        
        print(f"\n🎲 Synthetic Indices ({len(synthetic)}):")
        for s in synthetic[:20]:  # Show first 20
            print(f"  - {s}")
        if len(synthetic) > 20:
            print(f"  ... and {len(synthetic) - 20} more")
        
        print(f"\n💱 Forex ({len(forex)}):")
        for s in forex[:15]:
            print(f"  - {s}")
        if len(forex) > 15:
            print(f"  ... and {len(forex) - 15} more")
        
        if commodities:
            print(f"\n📦 Commodities ({len(commodities)}):")
            for s in commodities[:10]:
                print(f"  - {s}")
        
        print("\n💡 Popular choices for price action analysis:")
        print("  - R_100: Volatility 100 Index (high volatility)")
        print("  - R_50: Volatility 50 Index (medium volatility)")
        print("  - R_25: Volatility 25 Index (lower volatility)")
        print("  - 1HZ100V: 1-second volatility index (very fast)")
        
    finally:
        broker.disconnect()


def main():
    parser = argparse.ArgumentParser(
        description="TradingAgents Broker Integration Demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Broker-only analysis on Volatility 100
  python scripts/demo_broker_workflow.py --broker-only --symbol R_100
  
  # Mixed analysis with broker + traditional
  python scripts/demo_broker_workflow.py --mixed --symbol R_50 --broker deriv
  
  # Compare broker vs traditional
  python scripts/demo_broker_workflow.py --compare --symbol R_25
  
  # List available symbols
  python scripts/demo_broker_workflow.py --list-symbols
        """
    )
    
    parser.add_argument(
        "--broker",
        default="deriv",
        choices=["deriv", "weltrade", "justmarkets"],
        help="Broker provider to use (default: deriv)"
    )
    parser.add_argument(
        "--symbol",
        default="R_100",
        help="Chart symbol to analyze (default: R_100)"
    )
    parser.add_argument(
        "--app-id",
        default="61554",
        help="Deriv app ID (default: 61554)"
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="Use real account (default: demo)"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode with detailed output"
    )
    
    # Mode selection
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--broker-only",
        action="store_true",
        help="Run only broker price action analyst"
    )
    mode_group.add_argument(
        "--mixed",
        action="store_true",
        help="Run broker + traditional analysts (default)"
    )
    mode_group.add_argument(
        "--compare",
        action="store_true",
        help="Compare broker vs traditional analysis"
    )
    mode_group.add_argument(
        "--list-symbols",
        action="store_true",
        help="List available symbols and exit"
    )
    
    args = parser.parse_args()
    
    # Route to appropriate demo
    if args.list_symbols:
        list_available_symbols(args)
    elif args.broker_only:
        demo_broker_only(args)
    elif args.compare:
        demo_comparison(args)
    else:
        # Default: mixed analysis
        demo_mixed_analysis(args)


if __name__ == "__main__":
    main()
