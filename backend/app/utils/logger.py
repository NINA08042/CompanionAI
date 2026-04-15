import logging
import os
from datetime import datetime

# Ensure that the log directory exists.
log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'logs')
os.makedirs(log_dir, exist_ok=True)

# Build the log file name.
log_filename = os.path.join(log_dir, f'chatbot_{datetime.now().strftime("%Y%m%d")}.log')

# Configure the logger.
logger = logging.getLogger('chatbot')
logger.setLevel(logging.INFO)

# Create the file handler.
file_handler = logging.FileHandler(log_filename, encoding='utf-8')
file_handler.setLevel(logging.INFO)

# Create the console handler.
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.WARNING)

# Configure the log format.
formatter = logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Attach handlers to the logger.
logger.addHandler(file_handler)
logger.addHandler(console_handler)

def log_info(message):
    """Write an info log message."""
    logger.info(message)

def log_error(message, exc_info=False):
    """Write an error log message."""
    logger.error(message, exc_info=exc_info)

def log_warning(message):
    """Write a warning log message."""
    logger.warning(message)

def log_debug(message):
    """Write a debug log message."""
    logger.debug(message)
