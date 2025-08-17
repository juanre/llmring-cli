# LLMRing CLI

Command-line interface for the LLMRing API.

## Installation

```bash
# Using uv
uv pip install llmring-cli

# From source
cd llmring-cli
uv sync
```

## Quick Start

```bash
# Register for API key
llmring register --email you@example.com

# List models
llmring models list

# Calculate costs
llmring cost --input 1000 --output 500

# View help
llmring --help
```