"""
Oreof Chat Bot - Un script Python pour interagir avec l'API Oreof.
"""

__title__ = "Oreof Chat Bot"
__author__ = "Paul BAYFIELD"
__version__ = "1.0.0"
__description__ = "Un script Python pour interagir avec l'API Oreof."

__headers__ = {"User-Agent": f"{__title__} v{__version__} - URCA ChatBot TER ({__author__})"}

from .client import OreofClient

__all__ = [
    "OreofClient",
]
