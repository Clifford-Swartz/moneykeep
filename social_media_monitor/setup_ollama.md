# Setting Up Ollama for Local LLM Analysis

This guide will help you set up Ollama to run LLMs locally for analyzing social media content.

## Installation

### Windows
1. Download Ollama from [https://ollama.ai/download/windows](https://ollama.ai/download/windows)
2. Run the installer
3. Open a new terminal and verify: `ollama --version`

### macOS
```bash
curl -fsSL https://ollama.ai/install.sh | sh
```

### Linux
```bash
curl -fsSL https://ollama.ai/install.sh | sh
```

## Starting Ollama

Start the Ollama service:
```bash
ollama serve
```

This will start the API server on `http://localhost:11434`

## Downloading Models

### Recommended Models for Electronics Analysis

1. **Llama 2** (General purpose, good for summaries)
   ```bash
   ollama pull llama2
   ```

2. **Mistral** (Faster, good balance of speed and quality)
   ```bash
   ollama pull mistral
   ```

3. **CodeLlama** (Better for technical/code discussions)
   ```bash
   ollama pull codellama
   ```

4. **Phi-2** (Small and fast, good for quick analysis)
   ```bash
   ollama pull phi
   ```

### Model Sizes and Requirements

| Model | Size | RAM Required | Best For |
|-------|------|--------------|----------|
| Llama2 7B | 3.8GB | 8GB | Detailed analysis, summaries |
| Mistral 7B | 4.1GB | 8GB | Fast, accurate analysis |
| CodeLlama 7B | 3.8GB | 8GB | Technical discussions |
| Phi-2 2.7B | 1.7GB | 4GB | Quick analysis, low resource |

## Configuration in the Project

Update your `config/config.yaml`:

```yaml
llm:
  provider: "ollama"
  base_url: "http://localhost:11434"
  model: "llama2"  # or mistral, codellama, phi
  temperature: 0.7
  max_tokens: 1000
  
  # Analysis settings
  analysis_types:
    - summary
    - sentiment
    - technical
    - business_insights
    - problem_solution
    - trend_analysis
  
  # Batch processing
  batch_size: 10
  concurrent_requests: 2
```

## Testing the Setup

1. Check if Ollama is running:
   ```bash
   curl http://localhost:11434/api/tags
   ```

2. Test a model:
   ```bash
   ollama run llama2 "Explain what an Arduino is in one sentence."
   ```

3. Run the analyzer example:
   ```bash
   python examples/llm_analyzer_example.py
   ```

## Performance Optimization

### GPU Acceleration (NVIDIA)
Ollama automatically uses GPU if available. Check GPU usage:
```bash
nvidia-smi
```

### CPU-Only Mode
If you want to force CPU usage:
```bash
OLLAMA_NUM_GPU=0 ollama serve
```

### Memory Management
Limit memory usage:
```bash
OLLAMA_MAX_LOADED_MODELS=1 ollama serve
```

### Response Caching
The LLM analyzer includes caching for repeated queries. Configure in `config.yaml`:
```yaml
llm:
  cache:
    enabled: true
    ttl: 3600  # Cache for 1 hour
    max_size: 100  # Maximum cached responses
```

## Troubleshooting

### Connection Refused
If you get "connection refused" errors:
1. Check if Ollama is running: `ps aux | grep ollama`
2. Restart Ollama: `ollama serve`
3. Check firewall settings

### Out of Memory
If models fail to load:
1. Try a smaller model (phi instead of llama2)
2. Close other applications
3. Increase swap space

### Slow Response Times
1. Use a smaller model
2. Reduce max_tokens in config
3. Enable GPU acceleration
4. Reduce batch size

## Using Different Models for Different Tasks

You can configure different models for different analysis types:

```python
from src.analyzers.llm_analyzer import LLMAnalyzer, AnalysisType

# Use fast model for sentiment
sentiment_analyzer = LLMAnalyzer(model="phi")

# Use comprehensive model for technical analysis
technical_analyzer = LLMAnalyzer(model="codellama")

# Use balanced model for summaries
summary_analyzer = LLMAnalyzer(model="mistral")
```

## API Endpoints

Ollama provides several useful endpoints:

- `GET /api/tags` - List available models
- `POST /api/generate` - Generate text
- `POST /api/embeddings` - Generate embeddings
- `GET /api/ps` - List running models

## Alternative LLM Providers

If you prefer cloud-based LLMs, you can modify the analyzer to use:

1. **OpenAI API** (requires API key)
2. **Anthropic Claude** (requires API key)
3. **Google PaLM** (requires API key)
4. **Hugging Face Inference API** (free tier available)

To use these, modify the `_call_ollama` method in `llm_analyzer.py`.

## Best Practices

1. **Model Selection**: Use smaller models for real-time analysis, larger for batch processing
2. **Prompt Engineering**: Customize prompts in `PromptTemplates` class for your domain
3. **Rate Limiting**: Implement delays between requests to avoid overloading
4. **Error Handling**: Always have fallbacks for when LLM fails
5. **Result Validation**: Verify LLM outputs match expected format
6. **Cost Management**: Monitor token usage and processing time

## Example Workflow

```python
# 1. Start Ollama
# ollama serve

# 2. Initialize analyzer
from src.analyzers.llm_analyzer import LLMAnalyzer
analyzer = LLMAnalyzer(model="mistral")

# 3. Process scraped content
from src.scrapers.reddit_scraper import RedditScraper
scraper = RedditScraper()
scraper.scrape_and_save_subreddit("electronics", limit=10)

# 4. Analyze with LLM
results = analyzer.batch_analyze(
    platform_name="Reddit",
    limit=10,
    analysis_types=[AnalysisType.SUMMARY, AnalysisType.TECHNICAL]
)

# 5. Generate report
report = analyzer.generate_report(output_format="markdown")
```