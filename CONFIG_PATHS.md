# Configuration File Locations

The LLMRing CLI stores configuration files in these directories:

## macOS & Linux
- **Config**: `~/.config/llmring/config.json`
- **Data**: `~/.config/llmring/`

## Windows
- **Config**: `C:\Users\<username>\AppData\Local\llmring\config.json`
- **Data**: `C:\Users\<username>\AppData\Local\llmring\`

## Environment Variables (All Platforms)

Environment variables override config file settings:

```bash
export LLMRING_API_URL=https://api.llmring.ai
export LLMRING_API_KEY=llmr_your_key_here
```

## Legacy Migration

The CLI will automatically migrate configuration from old locations on first use:
- From `~/.llmring/` to `~/.config/llmring/`
- On macOS, also from `~/Library/Application Support/llmring/` if it exists

## Security Recommendations

### Unix-like Systems (macOS/Linux)
```bash
# Restrict permissions to user only
chmod 700 ~/.config/llmring
chmod 600 ~/.config/llmring/config.json
```

### Windows
- The AppData folder is already user-restricted by default
- Consider encrypting the folder if storing sensitive data

## Finding Your Config

To see where your configuration is stored:

```bash
llmring config list
```

This will show:
- Current configuration values
- Config file location
- Platform information

## Manual Editing

You can manually edit the config file:

```json
{
  "api_url": "https://api.llmring.ai",
  "api_key": "llmr_your_key_here",
  "default_provider": "openai"
}
```

## Backup

To backup your configuration:

### macOS & Linux
```bash
cp ~/.config/llmring/config.json ~/llmring-backup.json
```

### Windows
```powershell
Copy-Item "$env:LOCALAPPDATA\llmring\config.json" -Destination "$env:USERPROFILE\llmring-backup.json"
```