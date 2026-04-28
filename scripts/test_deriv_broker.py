#!/usr/bin/env python3
"""Demo script to test Deriv broker integration.

This script tests the Deriv broker connector with a demo account.
It demonstrates:
- Connection and authorization
- Account information retrieval
- Available symbols listing
- Price tick streaming
- Order placement (with confirmation)
- Position monitoring

Setup:
1. Create a Deriv account at https://app.deriv.com
2. Generate an API token from Account Settings > API Token
3. Set the DERIV_API_TOKEN environment variable or enter it when prompted
4. Run: python scripts/test_deriv_broker.py

Note: This uses demo accounts by default (virtual funds).
"""

import os
import sys
import time
from decimal import Decimal

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradingagents.brokers import DerivBroker, Order, OrderSide, OrderType


def test_deriv_connection():
    """Test basic connection to Deriv."""
    print("=" * 60)
    print("Deriv Broker Connection Test")
    print("=" * 60)
    
    # Get API token
    api_token = os.getenv("DERIV_API_TOKEN")
    if not api_token:
        print("\nNo DERIV_API_TOKEN environment variable found.")
        print("Get your API token from: https://app.deriv.com/account/api-token")
        api_token = input("\nEnter your Deriv API token: ").strip()
    
    if not api_token:
        print("Error: API token is required")
        return False
    
    # Get App ID
    app_id = os.getenv("DERIV_APP_ID")
    if not app_id:
        app_id_input = input("\nEnter your Deriv App ID (or press Enter for default 1089): ").strip()
        app_id = app_id_input if app_id_input else "1089"
    
    # Create broker instance with demo mode
    config = {
        "api_token": api_token,
        "app_id": app_id,
        "demo": True,  # Always use demo for testing
    }
    
    print(f"\nConnecting to Deriv (demo mode)...")
    broker = DerivBroker(config)
    
    # Connect
    if not broker.connect():
        print("❌ Failed to connect to Deriv")
        return False
    
    print("✅ Connected and authorized successfully")
    
    # Wait for initial data
    time.sleep(1)
    
    # Get account info
    print("\n--- Account Information ---")
    try:
        account = broker.get_account_info()
        print(f"Account ID: {account.account_id}")
        print(f"Account Type: {account.account_type}")
        print(f"Currency: {account.currency}")
        print(f"Balance: {account.balance:,.2f}")
        print(f"Equity: {account.equity:,.2f}")
        print(f"Free Margin: {account.free_margin:,.2f}")
    except Exception as e:
        print(f"⚠️ Error getting account info: {e}")
    
    # Get available symbols
    print("\n--- Available Symbols (sample) ---")
    try:
        symbols = broker.get_available_symbols()
        forex_symbols = [s for s in symbols if any(x in s for x in ["frx", "R_", "1HZ"])][:10]
        print(f"Total symbols available: {len(symbols)}")
        print(f"Sample symbols: {', '.join(forex_symbols)}")
    except Exception as e:
        print(f"⚠️ Error getting symbols: {e}")
    
    # Test tick data
    print("\n--- Price Tick Test ---")
    test_symbol = "R_100"  # Volatility 100 index
    print(f"Getting tick for {test_symbol}...")
    try:
        tick = broker.get_tick(test_symbol)
        print(f"Bid: {tick.bid}")
        print(f"Ask: {tick.ask}")
        print(f"Spread: {tick.ask - tick.bid}")
    except Exception as e:
        print(f"⚠️ Error getting tick: {e}")
    
    # Test historical data
    print("\n--- Historical Data Test ---")
    print(f"Getting 1H candles for {test_symbol}...")
    try:
        candles = broker.get_historical_candles(test_symbol, "1h", count=5)
        if candles:
            print(f"Retrieved {len(candles)} candles")
            for i, c in enumerate(candles[:3]):
                print(f"  [{i+1}] O:{c.open} H:{c.high} L:{c.low} C:{c.close} V:{c.volume}")
        else:
            print("No candles received")
    except Exception as e:
        print(f"⚠️ Error getting historical data: {e}")
    
    # Test positions
    print("\n--- Current Positions ---")
    try:
        positions = broker.get_positions()
        if positions:
            print(f"Open positions: {len(positions)}")
            for pos in positions:
                print(f"  {pos.symbol}: {pos.side.value} {pos.quantity} @ {pos.entry_price}")
        else:
            print("No open positions")
    except Exception as e:
        print(f"⚠️ Error getting positions: {e}")
    
    return broker


def test_order_placement(broker: DerivBroker):
    """Test placing an order (with user confirmation)."""
    print("\n" + "=" * 60)
    print("Order Placement Test")
    print("=" * 60)
    
    print("\n⚠️ This will place a REAL trade on your demo account.")
    print("The trade will use synthetic indices which are available 24/7.")
    
    confirm = input("\nDo you want to test order placement? (yes/no): ").lower().strip()
    if confirm not in ("yes", "y"):
        print("Order test skipped")
        return
    
    # Create a small test order
    symbol = "R_100"  # Volatility 100 index
    
    print(f"\nPlacing test market order on {symbol}...")
    
    try:
        # Get current price for reference
        tick = broker.get_tick(symbol)
        print(f"Current price: Bid={tick.bid}, Ask={tick.ask}")
        
        # Create order
        order = Order(
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("1.0"),  # Small stake
        )
        
        print(f"Order details: {order.side.value} {order.quantity} {order.symbol}")
        confirm_trade = input("Confirm trade placement? (yes/no): ").lower().strip()
        
        if confirm_trade not in ("yes", "y"):
            print("Trade cancelled")
            return
        
        # Place the order
        result = broker.place_order(order)
        
        if result.status.name == "FILLED":
            print(f"\n✅ Order placed successfully!")
            print(f"Order ID: {result.order_id}")
            print(f"Status: {result.status.name}")
            print(f"Filled Qty: {result.filled_quantity}")
            print(f"Avg Fill Price: {result.avg_fill_price}")
        else:
            print(f"\n❌ Order failed or rejected")
            print(f"Status: {result.status.name}")
            if "error" in result.metadata:
                print(f"Error: {result.metadata['error']}")
        
        # Check positions again
        time.sleep(1)
        positions = broker.get_positions()
        print(f"\nCurrent open positions: {len(positions)}")
        
        if positions:
            print("\nActive positions:")
            for pos in positions:
                print(f"  {pos.symbol}: {pos.side.value} {pos.quantity}")
                print(f"    Entry: {pos.entry_price} | Current: {pos.current_price}")
                print(f"    P&L: {pos.unrealized_pnl:+.2f}")
    
    except Exception as e:
        print(f"❌ Error placing order: {e}")
        import traceback
        traceback.print_exc()


def test_price_subscription(broker: DerivBroker):
    """Test real-time price subscription."""
    print("\n" + "=" * 60)
    print("Price Subscription Test")
    print("=" * 60)
    
    symbol = "R_100"
    print(f"\nSubscribing to {symbol} ticks...")
    
    tick_count = [0]
    
    def on_tick(tick):
        tick_count[0] += 1
        if tick_count[0] <= 5:
            print(f"  Tick {tick_count[0]}: Bid={tick.bid:.2f} Ask={tick.ask:.2f}")
    
    broker.on_price_tick(on_tick)
    broker.subscribe_ticks(symbol)
    
    print("Waiting for ticks (5 seconds)...")
    time.sleep(5)
    
    print(f"\nReceived {tick_count[0]} ticks")
    
    # Unsubscribe
    broker.unsubscribe_ticks(symbol)
    print("Unsubscribed from tick stream")


def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("TradingAgents Deriv Broker Demo Test")
    print("=" * 60)
    print("\nThis script will test your Deriv API connection and broker integration.")
    print("Make sure you have created a DEMO account and generated an API token.")
    print("\nSteps:")
    print("1. Visit https://app.deriv.com")
    print("2. Go to Account Settings > API Token")
    print("3. Generate a new token with 'Read' and 'Trade' permissions")
    print("4. Set DERIV_API_TOKEN environment variable or enter when prompted")
    
    input("\nPress Enter to continue...")
    
    # Run connection test
    broker = test_deriv_connection()
    
    if not broker:
        print("\n❌ Connection test failed. Cannot continue.")
        sys.exit(1)
    
    # Run price subscription test
    test_price_subscription(broker)
    
    # Run order placement test
    test_order_placement(broker)
    
    # Cleanup
    print("\n" + "=" * 60)
    print("Disconnecting from Deriv...")
    broker.disconnect()
    print("✅ Disconnected successfully")
    print("=" * 60)
    print("\nTest completed!")


if __name__ == "__main__":
    main()
