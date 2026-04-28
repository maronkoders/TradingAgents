"""Broker Price Action Analyst - analyzes live tick data from selected broker.

This analyst connects to a broker (Deriv, Weltrade, JustMarkets) and performs
pure price action analysis on real-time tick data for the specified chart symbol.
"""

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_language_instruction,
)
from tradingagents.dataflows.config import get_config
from tradingagents.brokers.factory import BrokerFactory
from tradingagents.agents.utils.price_action_tools import (
    TickCollector,
    analyze_price_action,
    format_analysis_report,
)


def create_broker_price_action_analyst(llm):
    """Create a broker-aware price action analyst.
    
    This analyst connects to the configured broker, subscribes to real-time
    tick data for the selected chart symbol, and performs pure price action
    analysis without traditional indicators.
    
    Args:
        llm: Language model instance
        
    Returns:
        Analyst node function for LangGraph
    """
    
    def broker_price_action_node(state):
        """Execute price action analysis via broker connection."""
        current_date = state["trade_date"]
        
        # Get broker configuration from state
        broker_provider = state.get("broker_provider", "deriv")
        chart_symbol = state.get("chart_symbol", "R_100")
        instrument_context = build_instrument_context(chart_symbol)
        
        # Get config for broker credentials
        config = get_config()
        broker_config = config.get("broker", {})
        
        # Check if broker is enabled
        if not broker_config.get("enabled", False):
            report = """
## Broker Price Action Analysis

**Status**: Broker integration disabled

To enable broker price action analysis, set:
```python
config["broker"]["enabled"] = True
config["broker"]["provider"] = "deriv"  # or other supported broker
```

The analysis will use traditional market data sources instead.
"""
            return {
                "messages": [{"role": "assistant", "content": report}],
                "broker_price_action_report": report,
                "broker_connected": False,
            }
        
        try:
            # Create broker instance
            broker = BrokerFactory.from_config(config)
            
            if not broker:
                raise ValueError("Failed to create broker instance")
            
            # Connect to broker
            if not broker.connect():
                report = f"""
## Broker Price Action Analysis: {chart_symbol}

**Status**: ❌ Failed to connect to {broker_provider}

**Provider**: {broker_provider}
**Symbol**: {chart_symbol}

Connection failed. Please check:
- API token/credentials are valid
- Broker provider is accessible
- Demo account is active
"""
                return {
                    "messages": [{"role": "assistant", "content": report}],
                    "broker_price_action_report": report,
                    "broker_connected": False,
                }
            
            try:
                # Collect tick data for 30 seconds
                duration = broker_config.get("price_action_duration", 30)
                
                report_content = f"Collecting {duration}s of tick data for {chart_symbol} from {broker_provider}..."
                
                collector = TickCollector(broker)
                ticks = collector.start_collection(chart_symbol, duration)
                
                if len(ticks) < 10:
                    report = f"""
## Broker Price Action Analysis: {chart_symbol}

**Status**: ⚠️ Insufficient tick data

**Provider**: {broker_provider}
**Symbol**: {chart_symbol}
**Ticks Collected**: {len(ticks)}

Only {len(ticks)} ticks collected. Need at least 10 for meaningful analysis.
This may indicate:
- Market is closed for this symbol
- Low liquidity period
- Connection issues
"""
                    return {
                        "messages": [{"role": "assistant", "content": report}],
                        "broker_price_action_report": report,
                        "broker_connected": True,
                    }
                
                # Analyze price action
                analysis = analyze_price_action(ticks, chart_symbol)
                
                # Format the report
                base_report = format_analysis_report(analysis)
                
                # Add broker-specific context
                full_report = f"""
## Broker Price Action Analysis: {chart_symbol}

**Provider**: {broker_provider}
**Connection**: ✅ Connected
**Data Source**: Live tick stream

{base_report}

### Broker Integration Notes
- Data collected directly from {broker_provider} WebSocket API
- Real-time tick-by-tick analysis (no aggregation delay)
- Pure price action methodology (no lagging indicators)
"""
                
                return {
                    "messages": [{"role": "assistant", "content": full_report}],
                    "broker_price_action_report": full_report,
                    "broker_connected": True,
                }
                
            finally:
                # Always disconnect
                broker.disconnect()
                
        except Exception as e:
            error_report = f"""
## Broker Price Action Analysis: {chart_symbol}

**Status**: ❌ Error during analysis

**Provider**: {broker_provider}
**Symbol**: {chart_symbol}
**Error**: {str(e)}

**Troubleshooting**:
1. Verify API token is valid
2. Check broker provider is supported
3. Ensure symbol is available on broker
4. Check network connectivity
"""
            return {
                "messages": [{"role": "assistant", "content": error_report}],
                "broker_price_action_report": error_report,
                "broker_connected": False,
            }
    
    return broker_price_action_node
