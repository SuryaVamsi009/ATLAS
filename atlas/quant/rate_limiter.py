"""Token-bucket rate limiter for API calls per broker.

Runbook: "One process owns each API, with a token-bucket rate limiter per broker."
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class RateLimitConfig:
    """Token-bucket configuration."""
    max_tokens: int          # Maximum bucket size
    refill_rate: float       # Tokens added per second
    initial_tokens: Optional[int] = None  # Start with this many (default: max_tokens)


class TokenBucket:
    """Thread-safe token bucket for rate limiting."""

    def __init__(self, config: RateLimitConfig):
        self.config = config
        self._tokens = config.initial_tokens if config.initial_tokens is not None else config.max_tokens
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def take(self, tokens: int = 1) -> float:
        """Take tokens from bucket, waiting if necessary.
        
        Returns:
            Time waited in seconds.
        """
        waited = 0.0
        while True:
            async with self._lock:
                now = time.monotonic()
                # Refill tokens based on elapsed time
                elapsed = now - self._last_refill
                self._tokens = min(
                    self.config.max_tokens,
                    self._tokens + elapsed * self.config.refill_rate
                )
                self._last_refill = now

                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return waited

                # Need to wait for enough tokens
                deficit = tokens - self._tokens
                wait_time = deficit / self.config.refill_rate

            await asyncio.sleep(wait_time)
            waited += wait_time

    def available(self) -> int:
        """Get currently available tokens (approximate, no lock)."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        return int(min(self.config.max_tokens, self._tokens + elapsed * self.config.refill_rate))


# Pre-configured buckets per broker (free/standard plans)
# Runbook limits:
# - Upstox: 1500 instruments, 2 connections, option chain REST ~30s between calls
# - Fyers: Data Socket 100 symbols, 1 connection, Quotes 50/req, Expired intraday 10/day

UPSTOX_WEBSOCKET = RateLimitConfig(
    max_tokens=100,        # Connection operations
    refill_rate=10.0,      # 10 per second
)

UPSTOX_REST = RateLimitConfig(
    max_tokens=10,         # Burst allowance
    refill_rate=1.0 / 30.0,  # 1 per 30 seconds (option chain)
)

FYERS_WEBSOCKET = RateLimitConfig(
    max_tokens=100,        # Subscribe operations
    refill_rate=5.0,       # 5 per second
)

FYERS_REST_QUOTES = RateLimitConfig(
    max_tokens=50,         # 50 symbols per request
    refill_rate=5.0,       # 5 per second
)

FYERS_HISTORY = RateLimitConfig(
    max_tokens=10,         # 10 intraday calls per day
    refill_rate=10.0 / 86400.0,  # 10 per day spread out
)

FYERS_HISTORY_DAILY = RateLimitConfig(
    max_tokens=100,        # Daily calls (2 years)
    refill_rate=100.0 / 86400.0,  # 100 per day
)


class RateLimiterRegistry:
    """Registry of all rate limiters for a broker."""

    def __init__(self):
        self._limiters: dict[str, TokenBucket] = {}

    def get(self, name: str, config: RateLimitConfig) -> TokenBucket:
        """Get or create a rate limiter."""
        if name not in self._limiters:
            self._limiters[name] = TokenBucket(config)
        return self._limiters[name]

    async def take(self, name: str, config: RateLimitConfig, tokens: int = 1) -> float:
        """Convenience: get limiter and take tokens."""
        limiter = self.get(name, config)
        return await limiter.take(tokens)


# Global registries (one per broker process)
upstox_limits = RateLimiterRegistry()
fyers_limits = RateLimiterRegistry()


async def demo():
    """Quick demo of rate limiting."""
    limiter = TokenBucket(UPSTOX_REST)
    
    # Try to take 5 tokens (only 10 available, refill 1/30s)
    for i in range(5):
        waited = await limiter.take(1)
        print(f"Take {i+1}: waited {waited:.3f}s, available: {limiter.available()}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(demo())