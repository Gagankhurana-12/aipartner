#!/bin/bash

# Python Backend Setup Script
# Sets up the Python Flask backend with all dependencies

set -e  # Exit on error

echo "🐍 Setting up Python Backend..."
echo "=" * 50

# Check Python version
python_version=$(python3 --version 2>&1 | awk '{print $2}' | cut -d. -f1-2)
echo "📍 Python version: $python_version"

if [ "${python_version%%.*}" -lt 3 ] || ([ "${python_version%%.*}" -eq 3 ] && [ "${python_version##*.}" -lt 8 ]); then
    echo "⚠️  Warning: Python 3.8+ recommended. Current version: $python_version"
fi

# Create virtual environment
echo "📦 Creating virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi

# Activate virtual environment
echo "🔄 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "📦 Installing Python dependencies..."
pip install -r requirements.txt

echo ""
echo "✅ Python backend setup complete!"
echo ""
echo "Next steps:"
echo "  1. Activate virtual environment: source venv/bin/activate"
echo "  2. Configure .env file with your GROQ_API_KEY"
echo "  3. Start the server: python app.py"
echo ""
echo "Optional - Enable MuseTalk (lip-sync video):"
echo "  1. Set ENABLE_MUSETALK=true in .env"
echo "  2. Install MuseTalk dependencies (see MUSETALK_SETUP.md)"
echo "  3. Download MuseTalk models (~3GB)"
echo ""
