"""LLMRing CLI - Command line interface for LLMRing API."""

import os
import json
from pathlib import Path
from typing import Optional
from datetime import datetime
import platform

import click
import httpx
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.syntax import Syntax
from rich import print as rprint
from dotenv import load_dotenv
from tabulate import tabulate
from platformdirs import user_config_dir, user_data_dir

# Load environment variables
load_dotenv()

console = Console()

# Configuration paths
# Use ~/.config/llmring on Unix-like systems (macOS, Linux)
# Use AppData on Windows
APP_NAME = "llmring"

if platform.system() == "Windows":
    # Windows: Use standard AppData location
    CONFIG_DIR = Path(user_config_dir(APP_NAME, APP_NAME))
else:
    # macOS and Linux: Use ~/.config/llmring for consistency
    CONFIG_DIR = Path.home() / ".config" / APP_NAME

# Data directory (for cache, logs, etc. if needed)
DATA_DIR = CONFIG_DIR

# Legacy support - check old locations
LEGACY_DIRS = [
    Path.home() / ".llmring",  # Old dotfile location
]

# On macOS, also check the Application Support location in case someone used platformdirs before
if platform.system() == "Darwin":
    LEGACY_DIRS.append(Path.home() / "Library" / "Application Support" / APP_NAME)

# Migrate from legacy location if needed
for legacy_dir in LEGACY_DIRS:
    if legacy_dir.exists() and not CONFIG_DIR.exists():
        console.print(f"[yellow]Migrating config from {legacy_dir} to {CONFIG_DIR}[/yellow]")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        import shutil
        for file in legacy_dir.glob("*"):
            if file.is_file():
                shutil.copy2(file, CONFIG_DIR / file.name)
        break  # Only migrate from the first found legacy directory

CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULT_API_URL = "http://localhost:8000"


class Config:
    """Manage CLI configuration."""
    
    def __init__(self):
        self.config_dir = CONFIG_DIR
        self.config_file = CONFIG_FILE
        self.config = self.load()
    
    def load(self) -> dict:
        """Load configuration from file."""
        if self.config_file.exists():
            with open(self.config_file) as f:
                return json.load(f)
        return {}
    
    def save(self):
        """Save configuration to file."""
        self.config_dir.mkdir(exist_ok=True)
        with open(self.config_file, "w") as f:
            json.dump(self.config, f, indent=2)
    
    def get(self, key: str, default=None):
        """Get configuration value."""
        # Check environment variable first
        env_key = f"LLMRING_{key.upper()}"
        if env_key in os.environ:
            return os.environ[env_key]
        return self.config.get(key, default)
    
    def set(self, key: str, value):
        """Set configuration value."""
        self.config[key] = value
        self.save()


class APIClient:
    """Client for LLMRing API."""
    
    def __init__(self, api_url: str, api_key: Optional[str] = None):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.client = httpx.Client(timeout=30.0)
    
    def _headers(self) -> dict:
        """Get request headers."""
        headers = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers
    
    def register(self, email: str, organization: Optional[str] = None) -> dict:
        """Register for an API key."""
        response = self.client.post(
            f"{self.api_url}/api/v1/register",
            json={"email": email, "organization": organization}
        )
        response.raise_for_status()
        return response.json()
    
    def get_registry(self, version: Optional[str] = None, 
                    providers: Optional[str] = None,
                    capabilities: Optional[str] = None) -> dict:
        """Get model registry."""
        params = {}
        if version:
            params["version"] = version
        if providers:
            params["providers"] = providers
        if capabilities:
            params["capabilities"] = capabilities
        
        response = self.client.get(
            f"{self.api_url}/registry.json",
            params=params,
            headers=self._headers()
        )
        response.raise_for_status()
        return response.json()
    
    def get_changelog(self, since: Optional[str] = None, limit: int = 10) -> dict:
        """Get registry changelog."""
        params = {"limit": limit}
        if since:
            params["since"] = since
        
        response = self.client.get(
            f"{self.api_url}/registry/changelog",
            params=params,
            headers=self._headers()
        )
        response.raise_for_status()
        return response.json()
    
    def log_usage(self, model: str, provider: str, 
                  input_tokens: int, output_tokens: int,
                  cached_input_tokens: int = 0,
                  latency_ms: Optional[int] = None,
                  origin: Optional[str] = None) -> dict:
        """Log usage."""
        data = {
            "model": model,
            "provider": provider,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cached_input_tokens": cached_input_tokens
        }
        if latency_ms:
            data["latency_ms"] = latency_ms
        if origin:
            data["origin"] = origin
        
        response = self.client.post(
            f"{self.api_url}/api/v1/log",
            json=data,
            headers=self._headers()
        )
        response.raise_for_status()
        return response.json()
    
    def get_usage_stats(self, start_date: Optional[str] = None,
                        end_date: Optional[str] = None,
                        model: Optional[str] = None,
                        origin: Optional[str] = None) -> dict:
        """Get usage statistics."""
        params = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if model:
            params["model"] = model
        if origin:
            params["origin"] = origin
        
        response = self.client.get(
            f"{self.api_url}/api/v1/stats",
            params=params,
            headers=self._headers()
        )
        response.raise_for_status()
        return response.json()
    
    def health_check(self) -> dict:
        """Check API health."""
        response = self.client.get(f"{self.api_url}/health")
        response.raise_for_status()
        return response.json()


# Initialize configuration
config = Config()


@click.group()
@click.option("--api-url", default=None, help="API URL (overrides config)")
@click.option("--api-key", default=None, help="API key (overrides config)")
@click.pass_context
def cli(ctx, api_url, api_key):
    """LLMRing CLI - Manage LLM models and usage tracking."""
    # Set up context
    ctx.ensure_object(dict)
    ctx.obj["api_url"] = api_url or config.get("api_url", DEFAULT_API_URL)
    ctx.obj["api_key"] = api_key or config.get("api_key")


@cli.group()
def config_cmd():
    """Manage CLI configuration."""
    pass


@config_cmd.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key, value):
    """Set a configuration value."""
    config.set(key, value)
    console.print(f"✅ Set {key} = {value}", style="green")


@config_cmd.command("get")
@click.argument("key")
def config_get(key):
    """Get a configuration value."""
    value = config.get(key)
    if value:
        console.print(f"{key}: {value}")
    else:
        console.print(f"❌ {key} not set", style="red")


@config_cmd.command("list")
def config_list():
    """List all configuration values."""
    console.print(Panel(f"LLMRing CLI Configuration\n[dim]Config location: {CONFIG_FILE}[/dim]", style="bold"))
    
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Key")
    table.add_column("Value")
    table.add_column("Source")
    
    # Check common keys
    keys = ["api_url", "api_key", "default_provider"]
    for key in keys:
        env_key = f"LLMRING_{key.upper()}"
        if env_key in os.environ:
            table.add_row(key, os.environ[env_key], "environment")
        elif key in config.config:
            value = config.config[key]
            if key == "api_key" and value:
                # Mask API key
                value = f"{value[:10]}...{value[-4:]}"
            table.add_row(key, value, "config file")
    
    console.print(table)
    
    # Show platform info
    console.print(f"\n[dim]Platform: {platform.system()}[/dim]")
    console.print(f"[dim]Config directory: {CONFIG_DIR}[/dim]")
    console.print(f"[dim]Data directory: {DATA_DIR}[/dim]")


@cli.command()
@click.option("--email", "-e", required=True, help="Email address")
@click.option("--organization", "-o", help="Organization name")
@click.pass_context
def register(ctx, email, organization):
    """Register for an API key."""
    client = APIClient(ctx.obj["api_url"])
    
    with console.status("Registering..."):
        try:
            result = client.register(email, organization)
            
            # Save API key to config
            config.set("api_key", result["api_key"])
            
            # Display result
            console.print(Panel(
                f"[bold green]✅ Registration successful![/bold green]\n\n"
                f"[bold]API Key:[/bold] {result['api_key']}\n"
                f"[bold]Tier:[/bold] {result['tier']}\n\n"
                f"[yellow]⚠️  Save this API key securely! It won't be shown again.[/yellow]\n\n"
                f"The API key has been saved to:\n{CONFIG_FILE}",
                title="Registration Complete",
                style="green"
            ))
            
            # Show limits
            if "limits" in result:
                limits = result["limits"]
                table = Table(title="Your Tier Limits", show_header=True)
                table.add_column("Limit", style="cyan")
                table.add_column("Value", style="white")
                
                for key, value in limits.items():
                    table.add_row(key.replace("_", " ").title(), str(value))
                
                console.print(table)
            
        except httpx.HTTPStatusError as e:
            console.print(f"❌ Registration failed: {e.response.text}", style="red")
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@cli.group()
def models():
    """Manage and explore LLM models."""
    pass


@models.command("list")
@click.option("--provider", "-p", help="Filter by provider")
@click.option("--capability", "-c", help="Filter by capability")
@click.option("--max-price", type=float, help="Max input price per million tokens")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
@click.pass_context
def models_list(ctx, provider, capability, max_price, as_json):
    """List available models."""
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status("Fetching models..."):
        try:
            registry = client.get_registry(
                providers=provider,
                capabilities=capability
            )
            
            models = registry.get("models", {})
            
            # Filter by price if specified
            if max_price:
                models = {
                    k: v for k, v in models.items()
                    if v.get("dollars_per_million_tokens_input", float("inf")) <= max_price
                }
            
            if as_json:
                print(json.dumps(models, indent=2))
            else:
                # Create table
                table = Table(title=f"LLM Models (Registry v{registry.get('version', 'unknown')})")
                table.add_column("Model", style="cyan", no_wrap=True)
                table.add_column("Provider", style="magenta")
                table.add_column("Context", justify="right")
                table.add_column("Input $/M", justify="right", style="green")
                table.add_column("Output $/M", justify="right", style="green")
                table.add_column("Capabilities", style="yellow")
                
                for model_id, model in sorted(models.items()):
                    capabilities = []
                    if model.get("supports_vision"):
                        capabilities.append("👁️")
                    if model.get("supports_function_calling"):
                        capabilities.append("🔧")
                    if model.get("supports_json_mode"):
                        capabilities.append("📋")
                    
                    table.add_row(
                        model_id,
                        model.get("provider", ""),
                        f"{model.get('max_context', 0):,}" if model.get('max_context') else "?",
                        f"${float(model.get('dollars_per_million_tokens_input', 0)):.2f}" if model.get('dollars_per_million_tokens_input') else "?",
                        f"${float(model.get('dollars_per_million_tokens_output', 0)):.2f}" if model.get('dollars_per_million_tokens_output') else "?",
                        " ".join(capabilities)
                    )
                
                console.print(table)
                console.print(f"\n[dim]Total models: {len(models)}[/dim]")
                
        except httpx.HTTPStatusError as e:
            console.print(f"❌ Failed to fetch models: {e.response.text}", style="red")
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@models.command("get")
@click.argument("model_id")
@click.pass_context
def models_get(ctx, model_id):
    """Get details for a specific model."""
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status(f"Fetching {model_id}..."):
        try:
            registry = client.get_registry()
            models = registry.get("models", {})
            
            if model_id not in models:
                console.print(f"❌ Model '{model_id}' not found", style="red")
                return
            
            model = models[model_id]
            
            # Display model details
            console.print(Panel(
                f"[bold]{model_id}[/bold]\n"
                f"{model.get('description', 'No description')}",
                title="Model Information",
                style="cyan"
            ))
            
            # Details table
            table = Table(show_header=False)
            table.add_column("Property", style="bold")
            table.add_column("Value")
            
            table.add_row("Provider", model.get("provider", "Unknown"))
            table.add_row("Display Name", model.get("display_name", model_id))
            table.add_row("Max Context", f"{model.get('max_context', 0):,} tokens" if model.get('max_context') else "Unknown")
            table.add_row("Max Output", f"{model.get('max_output_tokens', 0):,} tokens" if model.get('max_output_tokens') else "Unknown")
            table.add_row("Input Price", f"${float(model.get('dollars_per_million_tokens_input', 0)):.2f}/M tokens" if model.get('dollars_per_million_tokens_input') else "Unknown")
            table.add_row("Output Price", f"${float(model.get('dollars_per_million_tokens_output', 0)):.2f}/M tokens" if model.get('dollars_per_million_tokens_output') else "Unknown")
            
            # Capabilities
            caps = []
            if model.get("supports_vision"):
                caps.append("✅ Vision")
            if model.get("supports_function_calling"):
                caps.append("✅ Function Calling")
            if model.get("supports_json_mode"):
                caps.append("✅ JSON Mode")
            if model.get("supports_parallel_tool_calls"):
                caps.append("✅ Parallel Tools")
            
            if caps:
                table.add_row("Capabilities", " | ".join(caps))
            
            if model.get("created_at"):
                table.add_row("Added", model["created_at"])
            if model.get("updated_at"):
                table.add_row("Updated", model["updated_at"])
            
            console.print(table)
            
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@models.command("compare")
@click.argument("model_ids", nargs=-1, required=True)
@click.pass_context
def models_compare(ctx, model_ids):
    """Compare multiple models."""
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status("Fetching models..."):
        try:
            registry = client.get_registry()
            models = registry.get("models", {})
            
            # Get requested models
            compare_models = {}
            for model_id in model_ids:
                if model_id in models:
                    compare_models[model_id] = models[model_id]
                else:
                    console.print(f"⚠️  Model '{model_id}' not found", style="yellow")
            
            if not compare_models:
                console.print("❌ No valid models to compare", style="red")
                return
            
            # Create comparison table
            table = Table(title="Model Comparison")
            table.add_column("Property", style="bold")
            
            for model_id in compare_models:
                table.add_column(model_id, style="cyan")
            
            # Add rows
            props = [
                ("Provider", "provider"),
                ("Context", "max_context"),
                ("Max Output", "max_output_tokens"),
                ("Input $/M", "dollars_per_million_tokens_input"),
                ("Output $/M", "dollars_per_million_tokens_output"),
                ("Vision", "supports_vision"),
                ("Functions", "supports_function_calling"),
                ("JSON Mode", "supports_json_mode"),
            ]
            
            for prop_name, prop_key in props:
                row = [prop_name]
                for model_id, model in compare_models.items():
                    value = model.get(prop_key)
                    
                    if prop_key == "max_context" and value:
                        row.append(f"{value:,}")
                    elif prop_key == "max_output_tokens" and value:
                        row.append(f"{value:,}")
                    elif prop_key.startswith("dollars_") and value:
                        row.append(f"${float(value):.2f}")
                    elif prop_key.startswith("supports_"):
                        row.append("✅" if value else "❌")
                    else:
                        row.append(str(value) if value is not None else "?")
                
                table.add_row(*row)
            
            console.print(table)
            
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@cli.command()
@click.option("--since", "-s", help="Show changes since version (YYYY.MM.DD)")
@click.option("--limit", "-l", default=10, help="Number of versions to show")
@click.pass_context
def changelog(ctx, since, limit):
    """View registry changelog."""
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status("Fetching changelog..."):
        try:
            result = client.get_changelog(since=since, limit=limit)
            changes = result.get("changes", [])
            
            if not changes:
                console.print("No changes found", style="dim")
                return
            
            for version_changes in changes:
                version = version_changes["version"]
                date = version_changes["date"]
                
                console.print(Panel(
                    f"[bold]Version {version}[/bold] - {date}",
                    style="cyan"
                ))
                
                for change in version_changes["changes"]:
                    change_type = change["type"]
                    model = change.get("model", "")
                    
                    if change_type == "new_model":
                        console.print(f"  🆕 [green]Added:[/green] {model}")
                    elif change_type == "price_change":
                        field = change.get("field", "").replace("_", " ")
                        old = change.get("old", "?")
                        new = change.get("new", "?")
                        console.print(f"  💰 [yellow]Price change:[/yellow] {model} - {field}: ${old} → ${new}")
                    elif change_type == "deprecation":
                        console.print(f"  ⚠️  [red]Deprecated:[/red] {model}")
                    else:
                        notes = change.get("notes", "")
                        console.print(f"  📝 {model}: {notes}")
                
                console.print()
            
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@cli.group()
def usage():
    """Track and view usage statistics."""
    pass


@usage.command("log")
@click.option("--model", "-m", required=True, help="Model name")
@click.option("--provider", "-p", required=True, help="Provider (openai, anthropic, etc)")
@click.option("--input", "input_tokens", type=int, required=True, help="Input tokens")
@click.option("--output", "output_tokens", type=int, required=True, help="Output tokens")
@click.option("--cached", "cached_tokens", type=int, default=0, help="Cached input tokens")
@click.option("--latency", type=int, help="Latency in milliseconds")
@click.option("--origin", "-o", help="Origin application")
@click.pass_context
def usage_log(ctx, model, provider, input_tokens, output_tokens, cached_tokens, latency, origin):
    """Log usage for billing."""
    if not ctx.obj["api_key"]:
        console.print("❌ API key required. Run 'llmring register' or set LLMRING_API_KEY", style="red")
        return
    
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    try:
        result = client.log_usage(
            model=model,
            provider=provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=cached_tokens,
            latency_ms=latency,
            origin=origin
        )
        
        console.print(f"✅ Usage logged successfully", style="green")
        if "cost" in result:
            console.print(f"   Cost: ${result['cost']:.6f}")
        if "log_id" in result:
            console.print(f"   Log ID: {result['log_id']}")
        
    except Exception as e:
        console.print(f"❌ Error: {e}", style="red")


@usage.command("stats")
@click.option("--start", "start_date", help="Start date (YYYY-MM-DD)")
@click.option("--end", "end_date", help="End date (YYYY-MM-DD)")
@click.option("--model", help="Filter by model")
@click.option("--origin", help="Filter by origin")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
@click.pass_context
def usage_stats(ctx, start_date, end_date, model, origin, as_json):
    """View usage statistics."""
    if not ctx.obj["api_key"]:
        console.print("❌ API key required. Run 'llmring register' or set LLMRING_API_KEY", style="red")
        return
    
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status("Fetching usage stats..."):
        try:
            stats = client.get_usage_stats(
                start_date=start_date,
                end_date=end_date,
                model=model,
                origin=origin
            )
            
            if as_json:
                print(json.dumps(stats, indent=2))
            else:
                # Display period
                if "period" in stats:
                    period = stats["period"]
                    console.print(Panel(
                        f"[bold]Usage Statistics[/bold]\n"
                        f"Period: {period.get('start', 'N/A')} to {period.get('end', 'N/A')}",
                        style="cyan"
                    ))
                
                # Overall stats
                table = Table(title="Overall Usage", show_header=True)
                table.add_column("Metric", style="bold")
                table.add_column("Value", justify="right")
                
                table.add_row("Total Logs", f"{stats.get('total_logs', 0):,}")
                table.add_row("Input Tokens", f"{stats.get('total_input_tokens', 0):,}")
                table.add_row("Output Tokens", f"{stats.get('total_output_tokens', 0):,}")
                table.add_row("Total Cost", f"${stats.get('total_cost', 0):.2f}")
                
                console.print(table)
                
                # By model breakdown
                if "by_model" in stats and stats["by_model"]:
                    model_table = Table(title="Usage by Model", show_header=True)
                    model_table.add_column("Model", style="cyan")
                    model_table.add_column("Logs", justify="right")
                    model_table.add_column("Input Tokens", justify="right")
                    model_table.add_column("Output Tokens", justify="right")
                    model_table.add_column("Cost", justify="right", style="green")
                    
                    for model_name, model_stats in stats["by_model"].items():
                        model_table.add_row(
                            model_name,
                            f"{model_stats.get('logs', 0):,}",
                            f"{model_stats.get('input_tokens', 0):,}",
                            f"{model_stats.get('output_tokens', 0):,}",
                            f"${model_stats.get('cost', 0):.2f}"
                        )
                    
                    console.print(model_table)
                
                # By origin breakdown
                if "by_origin" in stats and stats["by_origin"]:
                    origin_table = Table(title="Usage by Application", show_header=True)
                    origin_table.add_column("Application", style="magenta")
                    origin_table.add_column("Logs", justify="right")
                    origin_table.add_column("Cost", justify="right", style="green")
                    
                    for origin_name, origin_stats in stats["by_origin"].items():
                        origin_table.add_row(
                            origin_name,
                            f"{origin_stats.get('logs', 0):,}",
                            f"${origin_stats.get('cost', 0):.2f}"
                        )
                    
                    console.print(origin_table)
            
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@cli.command()
@click.option("--input", "input_tokens", type=int, required=True, help="Input tokens")
@click.option("--output", "output_tokens", type=int, required=True, help="Output tokens")
@click.option("--model", "-m", help="Specific model to calculate for")
@click.option("--cached", type=int, default=0, help="Cached input tokens")
@click.pass_context
def cost(ctx, input_tokens, output_tokens, model, cached):
    """Calculate cost for token usage."""
    client = APIClient(ctx.obj["api_url"], ctx.obj["api_key"])
    
    with console.status("Calculating costs..."):
        try:
            registry = client.get_registry()
            models = registry.get("models", {})
            
            if model:
                # Calculate for specific model
                if model not in models:
                    console.print(f"❌ Model '{model}' not found", style="red")
                    return
                
                model_data = models[model]
                input_price = float(model_data.get("dollars_per_million_tokens_input", 0))
                output_price = float(model_data.get("dollars_per_million_tokens_output", 0))
                
                # Calculate cost
                billable_input = input_tokens - cached
                input_cost = (billable_input * input_price) / 1_000_000
                output_cost = (output_tokens * output_price) / 1_000_000
                total_cost = input_cost + output_cost
                
                console.print(Panel(
                    f"[bold]{model}[/bold]\n\n"
                    f"Input tokens: {input_tokens:,} ({cached:,} cached)\n"
                    f"Output tokens: {output_tokens:,}\n\n"
                    f"Input cost: ${input_cost:.6f}\n"
                    f"Output cost: ${output_cost:.6f}\n"
                    f"[bold green]Total cost: ${total_cost:.6f}[/bold green]",
                    title="Cost Calculation",
                    style="cyan"
                ))
                
            else:
                # Calculate for all models
                costs = []
                for model_id, model_data in models.items():
                    input_price = model_data.get("dollars_per_million_tokens_input")
                    output_price = model_data.get("dollars_per_million_tokens_output")
                    if input_price:
                        input_price = float(input_price)
                    if output_price:
                        output_price = float(output_price)
                    
                    if input_price is None or output_price is None:
                        continue
                    
                    billable_input = input_tokens - cached
                    total_cost = (billable_input * input_price + output_tokens * output_price) / 1_000_000
                    
                    costs.append({
                        "model": model_id,
                        "provider": model_data.get("provider", ""),
                        "cost": total_cost
                    })
                
                # Sort by cost
                costs.sort(key=lambda x: x["cost"])
                
                # Display table
                table = Table(title=f"Cost Comparison ({input_tokens:,} in, {output_tokens:,} out)")
                table.add_column("Model", style="cyan")
                table.add_column("Provider", style="magenta")
                table.add_column("Cost", justify="right", style="green")
                
                for item in costs[:20]:  # Show top 20
                    table.add_row(
                        item["model"],
                        item["provider"],
                        f"${item['cost']:.6f}"
                    )
                
                console.print(table)
                
                if cached > 0:
                    console.print(f"\n[dim]Note: {cached:,} cached input tokens not billed[/dim]")
                
        except Exception as e:
            console.print(f"❌ Error: {e}", style="red")


@cli.command()
@click.pass_context
def health(ctx):
    """Check API health status."""
    client = APIClient(ctx.obj["api_url"])
    
    with console.status("Checking API health..."):
        try:
            result = client.health_check()
            
            status = result.get("status", "unknown")
            if status == "healthy":
                style = "green"
                icon = "✅"
            elif status == "degraded":
                style = "yellow"
                icon = "⚠️"
            else:
                style = "red"
                icon = "❌"
            
            console.print(Panel(
                f"{icon} [bold {style}]Status: {status}[/bold {style}]\n\n"
                f"Version: {result.get('version', 'unknown')}\n"
                f"Database: {result.get('database', 'unknown')}\n"
                f"Redis: {result.get('redis', 'unknown')}",
                title="API Health",
                style=style
            ))
            
        except Exception as e:
            console.print(f"❌ API is not responding: {e}", style="red")


@cli.command()
@click.pass_context
def quickstart(ctx):
    """Show quickstart guide."""
    guide = """
[bold cyan]LLMRing CLI Quickstart Guide[/bold cyan]

[bold]1. Register for an API key:[/bold]
   $ llmring register --email you@example.com

[bold]2. Configure the CLI:[/bold]
   $ llmring config set api_url https://api.llmring.ai
   $ llmring config set api_key llmr_your_key_here

[bold]3. Explore models:[/bold]
   $ llmring models list
   $ llmring models list --provider openai
   $ llmring models get gpt-4o-mini

[bold]4. Calculate costs:[/bold]
   $ llmring cost --input 1000 --output 500 --model gpt-4o-mini

[bold]5. Log usage:[/bold]
   $ llmring usage log -m gpt-4o-mini -p openai --input 1000 --output 500

[bold]6. View statistics:[/bold]
   $ llmring usage stats
   $ llmring usage stats --start 2024-01-01 --end 2024-01-31

[bold]7. Check changelog:[/bold]
   $ llmring changelog --limit 5

[bold]Environment Variables:[/bold]
   LLMRING_API_URL - API base URL
   LLMRING_API_KEY - Your API key

[bold]For more help:[/bold]
   $ llmring --help
   $ llmring <command> --help
    """
    
    console.print(Panel(guide, style="cyan"))


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()