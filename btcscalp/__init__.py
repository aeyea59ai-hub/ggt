"""btcscalp - a small, auditable intraday backtesting toolkit for BTC perpetuals.

The package is intentionally dependency-light (numpy / pandas / PyYAML) so that the
whole pipeline - data -> features -> rules -> trades -> report - can be read and
verified by a human or by an LLM.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
