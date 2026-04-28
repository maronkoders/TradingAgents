"""Broker factory for creating broker instances from configuration.

Supports multiple broker providers:
- deriv: Deriv.com WebSocket API
- weltrade: Weltrade MT5 via zeroMQ
- justmarkets: JustMarkets MT4/MT5 via zeroMQ
"""

from typing import Dict, Any, Optional
from tradingagents.brokers.base import BaseBroker
from tradingagents.brokers.deriv import DerivBroker


class BrokerFactory:
    """Factory for creating broker instances from configuration."""
    
    _brokers: Dict[str, BaseBroker] = {}
    
    @classmethod
    def create_broker(
        cls,
        provider: str,
        config: Dict[str, Any],
        credentials: Optional[Dict[str, str]] = None
    ) -> BaseBroker:
        """Create a broker instance for the specified provider.
        
        Args:
            provider: Broker provider name ('deriv', 'weltrade', 'justmarkets')
            config: Broker configuration dictionary
            credentials: Optional credentials override
            
        Returns:
            Configured broker instance
            
        Raises:
            ValueError: If provider is not supported
        """
        provider = provider.lower()
        
        # Merge credentials into config
        broker_config = {
            **config,
            **(credentials or {}),
        }
        
        if provider == "deriv":
            # Map credential keys to DerivBroker expected format
            deriv_config = {
                "api_token": broker_config.get("deriv_api_token") or broker_config.get("api_token"),
                "app_id": broker_config.get("deriv_app_id", "1089"),
                "demo": broker_config.get("demo_mode", True),
            }
            
            if not deriv_config["api_token"]:
                raise ValueError(
                    "Deriv API token is required. "
                    "Set it in config['credentials']['deriv_api_token'] "
                    "or DERIV_API_TOKEN environment variable."
                )
            
            return DerivBroker(deriv_config)
        
        elif provider == "weltrade":
            raise NotImplementedError(
                "Weltrade broker integration is not yet implemented. "
                "Planned: MT5 zeroMQ integration."
            )
        
        elif provider == "justmarkets":
            raise NotImplementedError(
                "JustMarkets broker integration is not yet implemented. "
                "Planned: MT4/MT5 zeroMQ integration."
            )
        
        else:
            raise ValueError(
                f"Unsupported broker provider: {provider}. "
                f"Supported: deriv, weltrade, justmarkets"
            )
    
    @classmethod
    def get_or_create_broker(
        cls,
        provider: str,
        config: Dict[str, Any],
        credentials: Optional[Dict[str, str]] = None
    ) -> BaseBroker:
        """Get existing broker or create new one.
        
        Uses provider name as cache key for singleton-like behavior.
        """
        cache_key = f"{provider}:{config.get('demo_mode', True)}"
        
        if cache_key not in cls._brokers:
            cls._brokers[cache_key] = cls.create_broker(provider, config, credentials)
        
        return cls._brokers[cache_key]
    
    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> Optional[BaseBroker]:
        """Create broker from full config dict.
        
        Args:
            config: Full TradingAgents config with 'broker' section
            
        Returns:
            Broker instance if enabled, None otherwise
        """
        broker_config = config.get("broker", {})
        
        if not broker_config.get("enabled", False):
            return None
        
        provider = broker_config.get("provider", "deriv")
        credentials = broker_config.get("credentials", {})
        
        return cls.create_broker(
            provider=provider,
            config=broker_config,
            credentials=credentials
        )
    
    @classmethod
    def clear_cache(cls):
        """Clear broker cache."""
        # Disconnect all cached brokers
        for broker in cls._brokers.values():
            try:
                broker.disconnect()
            except Exception:
                pass
        cls._brokers.clear()


def get_broker_from_config(config: Dict[str, Any]) -> Optional[BaseBroker]:
    """Convenience function to get broker from config."""
    return BrokerFactory.from_config(config)
