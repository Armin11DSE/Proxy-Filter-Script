use std::fs;
use std::path::Path;
use regex::Regex;
use anyhow::{Result, Context};

#[derive(Clone, Debug)]
pub struct FilterOptions {
    pub countries: Vec<String>,
    pub proxy_types: Vec<String>,
    pub output_file: String,
}

pub struct ProxyFilter {
    shadowsocks_regex: Regex,
    vless_regex: Regex,
    vmess_regex: Regex,
}

impl ProxyFilter {
    pub fn new() -> Self {
        Self {
            shadowsocks_regex: Regex::new(r"(?i)ss://|shadowsocks").unwrap(),
            vless_regex: Regex::new(r"(?i)vless://").unwrap(),
            vmess_regex: Regex::new(r"(?i)vmess://").unwrap(),
        }
    }

    pub async fn filter_files<F>(
        &self,
        files: Vec<String>,
        options: FilterOptions,
        mut progress_callback: F,
    ) -> Result<(usize, usize)>
    where
        F: FnMut(String, f32),
    {
        let mut total_lines = 0;
        let mut kept_lines = 0;
        let mut filtered_all = Vec::new();

        progress_callback("Starting proxy filtering...".to_string(), 0.0);

        for (i, input_file) in files.iter().enumerate() {
            let file_progress = (i as f32) / (files.len() as f32);
            progress_callback(
                format!("Processing file: {}", input_file),
                file_progress * 0.8, // Reserve 20% for writing
            );

            let content = fs::read_to_string(input_file)
                .with_context(|| format!("Failed to read file: {}", input_file))?;

            let lines: Vec<&str> = content.lines().collect();
            total_lines += lines.len();
            let mut file_kept = 0;

            for line in &lines {
                let line = line.trim();
                if line.is_empty() {
                    continue;
                }

                if self.matches_filters(line, &options) {
                    filtered_all.push(format!("{}\n", line));
                    file_kept += 1;
                    kept_lines += 1;
                }
            }

            progress_callback(
                format!("{}: kept {} / {}", input_file, file_kept, lines.len()),
                file_progress * 0.8,
            );
        }

        progress_callback("Writing filtered results...".to_string(), 0.8);

        // Create output directory if it doesn't exist
        if let Some(parent) = Path::new(&options.output_file).parent() {
            fs::create_dir_all(parent)
                .with_context(|| format!("Failed to create output directory: {:?}", parent))?;
        }

        // Write filtered results
        fs::write(&options.output_file, filtered_all.join(""))
            .with_context(|| format!("Failed to write output file: {}", options.output_file))?;

        progress_callback(
            format!(
                "Filtering complete! Wrote {} filtered proxies (out of {}) to {}",
                kept_lines, total_lines, options.output_file
            ),
            1.0,
        );

        Ok((kept_lines, total_lines))
    }

    fn matches_filters(&self, line: &str, options: &FilterOptions) -> bool {
        // Check country filter
        let country_match = if options.countries.is_empty() {
            true
        } else {
            let remark = if let Some(pos) = line.find('#') {
                &line[pos..]
            } else {
                ""
            };

            options.countries.iter().any(|country| {
                remark.to_lowercase().contains(&country.to_lowercase())
            })
        };

        // Check proxy type filter
        let type_match = if options.proxy_types.is_empty() {
            true
        } else {
            let line_lower = line.to_lowercase();
            options.proxy_types.iter().any(|proxy_type| {
                match proxy_type.to_lowercase().as_str() {
                    "shadowsocks" => self.shadowsocks_regex.is_match(&line_lower),
                    "vless" => self.vless_regex.is_match(&line_lower),
                    "vmess" => self.vmess_regex.is_match(&line_lower),
                    _ => false,
                }
            })
        };

        country_match && type_match
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_proxy_type_matching() {
        let filter = ProxyFilter::new();
        
        let shadowsocks_line = "ss://YWVzLTI1Ni1nY206ZTRGQ1dyZ3BramkzUVk@example.com:9101#US";
        let vless_line = "vless://uuid@example.com:443?encryption=none&security=tls&sni=example.com&type=ws&host=example.com&path=%2Fws#US";
        let vmess_line = "vmess://eyJ2IjoiMiIsInBzIjoiVVMiLCJhZGQiOiJleGFtcGxlLmNvbSIsInBvcnQiOiI0NDMifQ==";
        
        let options = FilterOptions {
            countries: vec![],
            proxy_types: vec!["shadowsocks".to_string()],
            output_file: "test.txt".to_string(),
        };
        
        assert!(filter.matches_filters(shadowsocks_line, &options));
        assert!(!filter.matches_filters(vless_line, &options));
        assert!(!filter.matches_filters(vmess_line, &options));
    }

    #[test]
    fn test_country_matching() {
        let filter = ProxyFilter::new();
        
        let us_line = "ss://test@example.com:9101#United States";
        let uk_line = "ss://test@example.com:9101#United Kingdom";
        
        let options = FilterOptions {
            countries: vec!["United States".to_string()],
            proxy_types: vec![],
            output_file: "test.txt".to_string(),
        };
        
        assert!(filter.matches_filters(us_line, &options));
        assert!(!filter.matches_filters(uk_line, &options));
    }
}
