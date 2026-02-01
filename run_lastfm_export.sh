#!/bin/bash

#############################################
# Last.fm Export Cron Wrapper Script
# 
# This script is designed to be run by cron
# It sets up the environment and executes
# the Last.fm export script
#############################################

# CONFIGURATION - EDIT THESE VALUES
PROJECT_DIR="/home/piluso/bin/audioscrobbler_lastfm_exporter"  # Change to your actual path
VENV_DIR="$PROJECT_DIR/venv"
SCRIPT="$PROJECT_DIR/lastfm_export.py"
LOG_FILE="$PROJECT_DIR/logs/lastfm_export.log"
ENV_FILE="$PROJECT_DIR/.env"

# Load environment variables from .env file if it exists
if [ -f "$ENV_FILE" ]; then
    set -a  # automatically export all variables
    source "$ENV_FILE"
    set +a
else
    echo "WARNING: .env file not found at $ENV_FILE"
    echo "Please copy .env.example to .env and fill in your credentials"
fi

# Set default DB path if not in .env
export LASTFM_DB_PATH="${LASTFM_DB_PATH:-$PROJECT_DIR/lastfm_data.db}"

#############################################
# No need to edit below this line
#############################################

# Create log directory if it doesn't exist
mkdir -p "$PROJECT_DIR/logs"

# Create a visual separator in log
echo "================================================" >> "$LOG_FILE"
echo "Starting Last.fm export" >> "$LOG_FILE"
echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOG_FILE"
echo "User: $LASTFM_USERNAME" >> "$LOG_FILE"
echo "================================================" >> "$LOG_FILE"

# Change to project directory
cd "$PROJECT_DIR" || {
    echo "ERROR: Failed to change to project directory: $PROJECT_DIR" >> "$LOG_FILE"
    exit 1
}

# Check if virtual environment exists
if [ ! -d "$VENV_DIR" ]; then
    echo "ERROR: Virtual environment not found at $VENV_DIR" >> "$LOG_FILE"
    echo "Please run: python3 -m venv $VENV_DIR" >> "$LOG_FILE"
    exit 1
fi

# Check if script exists
if [ ! -f "$SCRIPT" ]; then
    echo "ERROR: Script not found at $SCRIPT" >> "$LOG_FILE"
    exit 1
fi

# Activate virtual environment and run script
source "$VENV_DIR/bin/activate" || {
    echo "ERROR: Failed to activate virtual environment" >> "$LOG_FILE"
    exit 1
}

# Run the Python script and capture output
python "$SCRIPT" >> "$LOG_FILE" 2>&1
EXIT_CODE=$?

# Deactivate virtual environment
deactivate

# Log completion with exit code
echo "------------------------------------------------" >> "$LOG_FILE"
if [ $EXIT_CODE -eq 0 ]; then
    echo "✓ Export completed successfully" >> "$LOG_FILE"
else
    echo "✗ Export failed with exit code: $EXIT_CODE" >> "$LOG_FILE"
fi
echo "Finished: $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOG_FILE"
echo "" >> "$LOG_FILE"

# Optional: Keep only last 30 days of logs
find "$PROJECT_DIR/logs" -name "*.log" -type f -mtime +30 -delete 2>/dev/null

exit $EXIT_CODE
