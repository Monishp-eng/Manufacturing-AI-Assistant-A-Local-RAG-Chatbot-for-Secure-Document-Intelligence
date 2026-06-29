#!/bin/bash
# Manufacturing RAG Chatbot - Quick Start Script

set -e

echo "🏭 Manufacturing RAG Chatbot - Quick Start"
echo "=========================================="
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Check prerequisites
echo "Checking prerequisites..."

if ! command -v python3 &> /dev/null; then
    echo -e "${RED}❌ Python 3.11+ is required${NC}"
    exit 1
fi

if ! command -v node &> /dev/null; then
    echo -e "${RED}❌ Node.js 20+ is required${NC}"
    exit 1
fi

if ! command -v docker &> /dev/null; then
    echo -e "${YELLOW}⚠️  Docker not found. Local installation will proceed.${NC}"
    USE_DOCKER=false
else
    USE_DOCKER=true
fi

echo -e "${GREEN}✓ All prerequisites found${NC}"
echo ""

# Setup environment
if [ ! -f .env ]; then
    echo "Creating .env file..."
    cp .env.example .env
    echo -e "${YELLOW}⚠️  Please edit .env with your API keys${NC}"
    echo "   - GEMINI_API_KEY or OPENAI_API_KEY"
    echo ""
    read -p "Press Enter after configuring .env..."
fi

# Choose installation method
echo "Installation Methods:"
echo "1. Docker Compose (Recommended)"
echo "2. Local Development"
read -p "Choose installation method (1-2): " METHOD

if [ "$METHOD" = "1" ]; then
    if [ "$USE_DOCKER" = false ]; then
        echo -e "${RED}❌ Docker is required for this method${NC}"
        exit 1
    fi

    echo ""
    echo "Starting with Docker Compose..."
    docker-compose up --build

elif [ "$METHOD" = "2" ]; then
    echo ""
    echo "Setting up local development environment..."

    # Backend setup
    echo ""
    echo "Setting up backend..."
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt

    # Frontend setup
    echo ""
    echo "Setting up frontend..."
    cd frontend
    npm install
    cd ..

    echo ""
    echo -e "${GREEN}✓ Setup complete!${NC}"
    echo ""
    echo "To start the chatbot:"
    echo "1. Terminal 1 (Backend):"
    echo "   source venv/bin/activate"
    echo "   python backend/main.py"
    echo ""
    echo "2. Terminal 2 (Frontend):"
    echo "   cd frontend"
    echo "   npm run dev"
    echo ""
    echo "Then visit:"
    echo "- Frontend: http://localhost:5173"
    echo "- Backend API: http://localhost:8000"
    echo "- API Docs: http://localhost:8000/docs"

else
    echo -e "${RED}Invalid option${NC}"
    exit 1
fi
