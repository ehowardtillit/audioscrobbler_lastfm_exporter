#!/bin/bash

#############################################
# Last.fm Export - Quick Setup Script
#############################################

echo "================================================"
echo "Last.fm to SQLite Exporter - Setup"
echo "================================================"
echo ""

# Get current directory
CURRENT_DIR=$(pwd)

# Check Python version
echo "Checking Python version..."
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    exit 1
fi

PYTHON_VERSION=$(python3 --version)
echo "✓ Found: $PYTHON_VERSION"
echo ""

# Create virtual environment
echo "Creating virtual environment..."
if [ -d "venv" ]; then
    echo "⚠ Virtual environment already exists. Skipping creation."
else
    python3 -m venv venv
    echo "✓ Virtual environment created"
fi
echo ""

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt
echo "✓ Dependencies installed"
echo ""

# Create logs directory
mkdir -p logs
echo "✓ Created logs directory"
echo ""

# Make scripts executable
chmod +x lastfm_export.py
chmod +x run_lastfm_export.sh
echo "✓ Made scripts executable"
echo ""

# Configuration instructions
echo "================================================"
echo "Setup Complete!"
echo "================================================"
echo ""
echo "Next steps:"
echo ""
echo "1. Get your Last.fm API key from:"
echo "   https://www.last.fm/api/account/create"
echo ""
echo "2. Edit run_lastfm_export.sh and update:"
echo "   - PROJECT_DIR (set to: $CURRENT_DIR)"
echo "   - LASTFM_API_KEY"
echo "   - LASTFM_USERNAME"
echo ""
echo "3. Test the script manually:"
echo "   source run_lastfm_export.sh"
echo ""
echo "4. (Optional) Set up cron job:"
echo "   crontab -e"
echo ""
echo "   Add a line like:"
echo "   0 2 * * * $CURRENT_DIR/run_lastfm_export.sh"
echo ""
echo "   This will run daily at 2:00 AM"
echo ""
echo "================================================"
echo ""

# Offer to edit the wrapper script
read -p "Would you like to edit run_lastfm_export.sh now? (y/n) " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    ${EDITOR:-nano} run_lastfm_export.sh
fi

echo ""
echo "Setup script completed!"
