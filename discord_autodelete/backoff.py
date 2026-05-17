import asyncio
import logging
import random
from dataclasses import dataclass
from typing import Any, Optional

import discord


@dataclass
class BackoffConfig:
    """Configuration for exponential backoff retry strategy."""
    base_delay: float = 1.0  # Initial delay in seconds
    max_delay: float = 60.0  # Maximum delay in seconds
    max_attempts: int = 5    # Maximum number of retry attempts
    jitter_percent: float = 10.0  # Random jitter ±percentage


async def backoff_retry(
    coro,
    config: BackoffConfig,
    logger: Optional[logging.Logger] = None,
) -> Any:
    """
    Execute a coroutine with exponential backoff on Discord rate limit errors.
    
    Retries on HTTP 429 (rate limit) errors with exponential backoff:
    delay = base_delay × (2^attempt) with optional jitter
    
    Non-retryable errors (Forbidden, NotFound) fail immediately.
    Other errors are not retried.
    
    Args:
        coro: The coroutine to execute
        config: BackoffConfig with retry parameters
        logger: Optional logger for retry attempts
        
    Returns:
        The result of the successful coroutine execution
        
    Raises:
        The last exception if all retries are exhausted
    """
    last_exception = None
    
    for attempt in range(config.max_attempts):
        try:
            return await coro
        except discord.HTTPException as e:
            # Check if it's a rate limit error (HTTP 429)
            if e.status != 429:
                # Not a rate limit error, don't retry
                raise
                
            last_exception = e
            
            if attempt < config.max_attempts - 1:
                # Calculate exponential backoff: base_delay * (2 ^ attempt)
                delay = config.base_delay * (2 ** attempt)
                delay = min(delay, config.max_delay)  # Cap at max_delay
                
                # Add jitter: ±jitter_percent
                jitter_factor = 1.0 + random.uniform(
                    -config.jitter_percent / 100.0,
                    config.jitter_percent / 100.0
                )
                delay *= jitter_factor
                
                if logger:
                    logger.warning(
                        f"Discord rate limit (429) hit. Retry {attempt + 1}/{config.max_attempts} "
                        f"after {delay:.2f}s. Error: {e.text}"
                    )
                
                await asyncio.sleep(delay)
                # Recreate the coroutine for retry
                coro = coro.__class__(*coro._args) if hasattr(coro, '_args') else coro
            else:
                if logger:
                    logger.error(
                        f"Discord rate limit (429) retry exhausted after {config.max_attempts} attempts. "
                        f"Error: {e.text}"
                    )
                raise
        except (discord.Forbidden, discord.NotFound) as e:
            # These errors shouldn't be retried
            raise
    
    # Shouldn't reach here, but just in case
    if last_exception:
        raise last_exception
