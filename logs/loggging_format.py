import logging
from logging.handlers import TimedRotatingFileHandler

# Set up the root logger
logging.basicConfig(level=logging.INFO)  # Set the logging level for the root logger

# Create a timed rotating file handler
file_handler = TimedRotatingFileHandler('app.log', when='midnight', interval=1, backupCount=7)
file_handler.setLevel(logging.DEBUG)  # Set level for file handler
file_handler.suffix = "%Y-%m-%d"  # Set the suffix for the log files

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)  # Set level for console handler

# Create a formatter and set it for both handlers
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Add the handlers to the logger
logger = logging.getLogger()
logger.addHandler(file_handler)
logger.addHandler(console_handler)