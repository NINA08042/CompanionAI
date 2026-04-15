import os
import time
import threading
from datetime import datetime, timedelta
from .logger import log_info, log_error

class TempFileCleanup:
    """
    Periodically cleans expired temporary files from registered directories.
    """
    def __init__(self, cleanup_interval=6 * 3600):  # Default: run every 6 hours.
        self.cleanup_interval = cleanup_interval
        self.running = False
        self.cleanup_thread = None
        self.temp_directories = []
    
    def add_directory(self, directory_path):
        """
        Add a temporary directory to the cleanup list.
        
        Args:
            directory_path: Path to the temporary directory.
        """
        if os.path.exists(directory_path) and os.path.isdir(directory_path):
            self.temp_directories.append(directory_path)
            log_info(f"Added temporary directory to cleanup list: {directory_path}")
        else:
            log_error(f"Temporary directory does not exist: {directory_path}")
    
    def cleanup_files(self, max_age_hours=24):
        """
        Delete expired files.
        
        Args:
            max_age_hours: Maximum retention time in hours.
        """
        try:
            log_info(f"Starting temporary-file cleanup with retention: {max_age_hours} hours")
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600
            
            total_cleaned = 0
            total_size_cleaned = 0
            
            for directory in self.temp_directories:
                if not os.path.exists(directory):
                    log_warning(f"Cleanup directory does not exist: {directory}")
                    continue
                
                cleaned_count = 0
                cleaned_size = 0
                
                for filename in os.listdir(directory):
                    file_path = os.path.join(directory, filename)
                    
                    # Only process regular files.
                    if os.path.isfile(file_path):
                        # Calculate file age.
                        file_age = current_time - os.path.getmtime(file_path)
                        
                        # Delete files that exceed the retention window.
                        if file_age > max_age_seconds:
                            try:
                                file_size = os.path.getsize(file_path)
                                os.unlink(file_path)
                                cleaned_count += 1
                                cleaned_size += file_size
                            except Exception as e:
                                log_error(f"Failed to delete file {file_path}: {str(e)}")
                
                if cleaned_count > 0:
                    log_info(
                        f"Directory {directory} cleaned {cleaned_count} files and freed "
                        f"{cleaned_size / 1024 / 1024:.2f} MB"
                    )
                
                total_cleaned += cleaned_count
            total_size_cleaned += cleaned_size
            
            if total_cleaned > 0:
                log_info(
                    f"Temporary-file cleanup finished. Removed {total_cleaned} files and freed "
                    f"{total_size_cleaned / 1024 / 1024:.2f} MB"
                )
        
        except Exception as e:
            log_error(f"An error occurred during temporary-file cleanup: {str(e)}")
    
    def _cleanup_loop(self):
        """
        Cleanup loop that runs the scheduled cleanup task.
        """
        while self.running:
            try:
                self.cleanup_files()
                
                # Wait until the next cleanup cycle.
                for _ in range(self.cleanup_interval):
                    if not self.running:
                        break
                    time.sleep(1)
            
            except Exception as e:
                log_error(f"Cleanup loop error: {str(e)}")
                time.sleep(60)  # Wait one minute before retrying after an error.
    
    def start(self):
        """
        Start the cleanup service.
        """
        if not self.running:
            self.running = True
            self.cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
            self.cleanup_thread.start()
            log_info("Temporary-file cleanup service started")
    
    def stop(self):
        """
        Stop the cleanup service.
        """
        if self.running:
            self.running = False
            if self.cleanup_thread:
                self.cleanup_thread.join(timeout=5)
            log_info("Temporary-file cleanup service stopped")

# Create the shared cleanup instance.
temp_cleanup = TempFileCleanup()

# Initialize the cleanup helper.
def initialize_cleanup():
    """
    Initialize the temporary-file cleanup helper.
    """
    # Register the temporary audio directory.
    temp_audio_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'temp_audio')
    if os.path.exists(temp_audio_dir):
        temp_cleanup.add_directory(temp_audio_dir)
    
    # Start the cleanup service.
    temp_cleanup.start()
    
    # Run one cleanup pass immediately.
    temp_cleanup.cleanup_files()

# Local warning helper used by this module.
def log_warning(message):
    """Write a warning log message."""
    from .logger import logger
    logger.warning(message)
