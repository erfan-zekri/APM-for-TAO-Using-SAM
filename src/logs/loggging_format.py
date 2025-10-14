import logging
from logging.handlers import TimedRotatingFileHandler
import time

class DailyNamedFileHandler(TimedRotatingFileHandler):
    def __init__(self, base_filename_prefix, when='midnight', interval=1, backupCount=7):
        # Construct the filename with today's date
        date_str = time.strftime("%Y-%m-%d")
        filename = f"{base_filename_prefix}_{date_str}.log"
        self.base_filename_prefix = base_filename_prefix
        super().__init__(filename, when=when, interval=interval, backupCount=backupCount)
        self.suffix = "%Y-%m-%d"

    def doRollover(self):
        """
        Rotate to a new dated file.
        """
        self.stream.close()
        currentTime = int(time.time())
        new_log_filename = f"{self.base_filename_prefix}_{time.strftime(self.suffix, time.localtime(currentTime))}.log"

        self.baseFilename = self.rotation_filename(new_log_filename)
        self.stream = self._open()
        self.rolloverAt = self.computeRollover(currentTime)


def set_logging_format():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # Remove any existing handlers (in case this function is called multiple times)
    if logger.hasHandlers():
        logger.handlers.clear()

    # Create file handler that writes to app_YYYY-MM-DD.log directly
    file_handler = DailyNamedFileHandler('app', when='midnight', interval=1, backupCount=7)
    file_handler.setLevel(logging.DEBUG)

    # Create a console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)  # Set level for console handler

    # Create a formatter and set it for both handlers
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # Add the handlers to the logger
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)