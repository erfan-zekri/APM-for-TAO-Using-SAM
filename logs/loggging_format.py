import logging

# Set up the root logger
logging.basicConfig(level=logging.DEBUG)  # Set the logging level for the root logger

# Create a file handler
file_handler = logging.FileHandler('app.log', mode='w')  # Append mode
file_handler.setLevel(logging.DEBUG)  # Set level for file handler

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)  # Set level for console handler

# Create a formatter and set it for both handlers
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Add the handlers to the logger
logging.getLogger().addHandler(file_handler)
logging.getLogger().addHandler(console_handler)