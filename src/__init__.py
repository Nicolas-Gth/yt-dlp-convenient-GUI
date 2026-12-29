"""
Libretto - Source package.

A library manager for your audio collection, with a secondary download tab
powered by yt-dlp and Soulseek.

Architecture:
- main.py: Application entry point
- config.py: Configuration and constants
- models/: Data structures and models
- views/: User interface components
- controllers/: Business logic and application control
- utils/: Helper functions and utilities
"""

__author__ = "Nicolas-Gth"
__description__ = "Audio library manager with yt-dlp and Soulseek downloads"

# Main application entry point
from .main import main

__all__ = ['main']
