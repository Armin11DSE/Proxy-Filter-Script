use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use anyhow::{Result, Context};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AppConfig {
    pub countries: String,
    pub shadowsocks: bool,
    pub vless: bool,
    pub vmess: bool,
    pub output_file: String,
    pub monitor_folder: String,
    pub monitor_pattern: String,
    pub auto_enabled: bool,
    pub autostart: bool,
    pub file_pattern: String,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            countries: "USA".to_string(),
            shadowsocks: false,
            vless: false,
            vmess: false,
            output_file: "filtered_proxies.txt".to_string(),
            monitor_folder: std::env::current_dir()
                .unwrap_or_default()
                .to_string_lossy()
                .to_string(),
            monitor_pattern: "*.txt".to_string(),
            auto_enabled: false,
            autostart: false,
            file_pattern: "./*.txt".to_string(),
        }
    }
}

impl AppConfig {
    fn get_config_path() -> Result<PathBuf> {
        let config_dir = if cfg!(target_os = "windows") {
            dirs::config_dir()
                .context("Failed to get config directory")?
                .join("ProxyFilter")
        } else {
            dirs::home_dir()
                .context("Failed to get home directory")?
                .join(".config")
                .join("proxyfilter")
        };

        fs::create_dir_all(&config_dir)
            .context("Failed to create config directory")?;

        Ok(config_dir.join("config.json"))
    }

    pub fn save(&self) -> Result<()> {
        let config_path = Self::get_config_path()?;
        let json = serde_json::to_string_pretty(self)
            .context("Failed to serialize config")?;
        
        fs::write(&config_path, json)
            .with_context(|| format!("Failed to write config to {:?}", config_path))?;
        
        Ok(())
    }

    pub fn load() -> Result<Self> {
        let config_path = Self::get_config_path()?;
        
        if !config_path.exists() {
            let default_config = Self::default();
            default_config.save()?;
            return Ok(default_config);
        }

        let json = fs::read_to_string(&config_path)
            .with_context(|| format!("Failed to read config from {:?}", config_path))?;
        
        let config: Self = serde_json::from_str(&json)
            .context("Failed to deserialize config")?;
        
        Ok(config)
    }
}
