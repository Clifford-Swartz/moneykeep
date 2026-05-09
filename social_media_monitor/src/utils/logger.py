import sys
from pathlib import Path
from loguru import logger
from typing import Optional
from .config import get_config

class LoggerManager:
    """Manages application logging with Loguru."""
    
    def __init__(self):
        """Initialize logger manager."""
        self.config = get_config().get_logging_config()
        self.root_dir = Path(__file__).parent.parent.parent
        self.log_dir = self.root_dir / "logs"
        self.log_dir.mkdir(exist_ok=True)
        
        # Remove default logger
        logger.remove()

        # Force stdout/stderr to UTF-8 with replacement so non-cp1252 chars
        # (e.g. ‑ non-breaking hyphen) don't crash the loguru sink on Windows.
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding='utf-8', errors='replace')
            except (AttributeError, ValueError):
                pass

        # Configure logger
        self._setup_logger()
    
    def _setup_logger(self):
        """Configure Loguru logger based on configuration."""
        level = self.config.get('level', 'INFO')
        format_str = self.config.get(
            'format',
            "{time:YYYY-MM-DD HH:mm:ss} | {level} | {module}:{function}:{line} - {message}"
        )
        
        # Console output with color
        logger.add(
            sys.stdout,
            format=format_str,
            level=level,
            colorize=True,
            backtrace=True,
            diagnose=True
        )
        
        # File output
        log_file = self.log_dir / self.config.get('file', 'social_media_monitor.log')
        rotation = self.config.get('rotation', '10 MB')
        retention = self.config.get('retention', '30 days')
        compression = self.config.get('compression', 'zip')
        
        logger.add(
            log_file,
            format=format_str,
            level=level,
            rotation=rotation,
            retention=retention,
            compression=compression,
            backtrace=True,
            diagnose=True,
            enqueue=True  # Thread-safe logging
        )
        
        # Add error log file
        error_log_file = self.log_dir / "errors.log"
        logger.add(
            error_log_file,
            format=format_str,
            level="ERROR",
            rotation="5 MB",
            retention="60 days",
            compression=compression,
            backtrace=True,
            diagnose=True,
            enqueue=True
        )
    
    def get_logger(self, name: Optional[str] = None):
        """
        Get logger instance.
        
        Args:
            name: Logger name (for context)
        
        Returns:
            Logger instance
        """
        if name:
            return logger.bind(context=name)
        return logger


# Create singleton instance
_logger_manager = LoggerManager()

def get_logger(name: Optional[str] = None):
    """
    Get logger instance.
    
    Args:
        name: Logger name (for context)
    
    Returns:
        Logger instance
    """
    return _logger_manager.get_logger(name)


# Convenience functions for direct logging
def debug(message: str, **kwargs):
    """Log debug message."""
    logger.debug(message, **kwargs)

def info(message: str, **kwargs):
    """Log info message."""
    logger.info(message, **kwargs)

def warning(message: str, **kwargs):
    """Log warning message."""
    logger.warning(message, **kwargs)

def error(message: str, **kwargs):
    """Log error message."""
    logger.error(message, **kwargs)

def critical(message: str, **kwargs):
    """Log critical message."""
    logger.critical(message, **kwargs)

def exception(message: str, **kwargs):
    """Log exception with traceback."""
    logger.exception(message, **kwargs)