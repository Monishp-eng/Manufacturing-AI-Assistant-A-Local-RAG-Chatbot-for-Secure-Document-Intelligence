# Manufacturing RAG Chatbot - Contribution Guidelines

## How to Contribute

We welcome contributions! Here are guidelines for contributing to the Manufacturing RAG Chatbot.

### Getting Started

1. Fork the repository
2. Clone your fork: `git clone https://github.com/YOUR_USERNAME/manufacturing-rag.git`
3. Create a feature branch: `git checkout -b feature/your-feature`
4. Make your changes
5. Test your changes
6. Commit: `git commit -m 'Add your feature'`
7. Push: `git push origin feature/your-feature`
8. Create a Pull Request

### Code Standards

- **Python**: Follow PEP 8, use type hints
- **JavaScript/React**: Follow ESLint config
- **Documentation**: Update docs for new features
- **Tests**: Add tests for new functionality

### Commit Messages

```
[CATEGORY] Brief description

Detailed explanation of changes if needed.

- Change 1
- Change 2

Fixes #ISSUE_NUMBER
```

Categories: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`

### Pull Request Process

1. Update README.md if needed
2. Add/update tests
3. Verify all tests pass: `pytest tests/ -v`
4. Ensure code follows style guidelines
5. Link related issues

### Feature Requests

1. Check if feature already exists
2. Create issue with detailed description
3. Include use cases and examples
4. Tag with `enhancement` label

### Bug Reports

1. Describe the bug clearly
2. Include steps to reproduce
3. Provide expected vs actual behavior
4. Include environment details
5. Attach logs if relevant

### Code Review

All PRs require review before merging. Reviewers check:
- Code quality
- Test coverage
- Documentation
- Performance
- Security

### Development Setup

```bash
# Clone repo
git clone https://github.com/YOUR_USERNAME/manufacturing-rag.git
cd manufacturing-rag

# Setup backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Setup frontend
cd frontend
npm install
cd ..

# Run tests
pytest tests/ -v

# Start development servers
# Terminal 1:
python backend/main.py

# Terminal 2:
cd frontend
npm run dev
```

### Areas for Contribution

- Bug fixes
- Performance improvements
- Documentation
- Additional LLM providers
- Enhanced evaluation metrics
- Multilingual support
- UI/UX improvements
- Cloud deployment options
- Advanced RAG techniques
- Integration with other systems

### Code of Conduct

- Be respectful
- Provide constructive feedback
- No harassment or discrimination
- Help others learn
- Give credit where due

### Questions?

- Open an issue for questions
- Check existing issues first
- Join discussions
- Contact maintainers

Thank you for contributing!
