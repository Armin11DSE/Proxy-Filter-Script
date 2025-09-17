use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use notify::{Watcher, RecursiveMode, Event, EventKind, RecommendedWatcher};
use tokio::sync::mpsc;
use tauri::{AppHandle, Emitter};
use anyhow::{Result, Context};
use crate::proxy_filter::{ProxyFilter, FilterOptions};

#[derive(Clone, serde::Serialize)]
struct FileProcessedEvent {
    file_path: String,
    kept_lines: usize,
    total_lines: usize,
    success: bool,
    message: String,
}

pub struct FileWatcher {
    _watcher: RecommendedWatcher,
    processed_files: Arc<Mutex<HashMap<PathBuf, SystemTime>>>,
}

impl FileWatcher {
    pub fn new(
        folder_path: String,
        pattern: String,
        filter_options: FilterOptions,
        app: AppHandle,
    ) -> Result<Self> {
        let (tx, mut rx) = mpsc::unbounded_channel();
        let processed_files = Arc::new(Mutex::new(HashMap::new()));
        let processed_files_clone = processed_files.clone();

        let folder_path_buf = PathBuf::from(&folder_path);
        if !folder_path_buf.exists() {
            return Err(anyhow::anyhow!("Folder does not exist: {}", folder_path));
        }

        // Create file system watcher
        let mut watcher = notify::recommended_watcher(move |result| {
            match result {
                Ok(event) => {
                    if let Err(_) = tx.send(event) {
                        eprintln!("Failed to send file event");
                    }
                }
                Err(e) => eprintln!("Watch error: {:?}", e),
            }
        })?;

        watcher.watch(&folder_path_buf, RecursiveMode::NonRecursive)
            .with_context(|| format!("Failed to watch folder: {}", folder_path))?;

        // Spawn task to handle file events
        let app_clone = app.clone();
        let pattern_clone = pattern.clone();
        let filter_options_clone = filter_options.clone();
        
        tokio::spawn(async move {
            let filter = ProxyFilter::new();
            
            while let Some(event) = rx.recv().await {
                if let Err(e) = Self::handle_file_event(
                    &event,
                    &pattern_clone,
                    &filter_options_clone,
                    &filter,
                    &app_clone,
                    &processed_files_clone,
                ).await {
                    eprintln!("Error handling file event: {}", e);
                }
            }
        });

        Ok(Self {
            _watcher: watcher,
            processed_files,
        })
    }

    async fn handle_file_event(
        event: &Event,
        pattern: &str,
        filter_options: &FilterOptions,
        filter: &ProxyFilter,
        app: &AppHandle,
        processed_files: &Arc<Mutex<HashMap<PathBuf, SystemTime>>>,
    ) -> Result<()> {
        match &event.kind {
            EventKind::Create(_) | EventKind::Modify(_) => {
                for path in &event.paths {
                    if Self::matches_pattern(path, pattern) {
                        // Prevent duplicate processing
                        let now = SystemTime::now();
                        let should_process = {
                            let mut processed = processed_files.lock().unwrap();
                            if let Some(last_processed) = processed.get(path) {
                                now.duration_since(*last_processed)
                                    .unwrap_or(Duration::from_secs(0)) > Duration::from_secs(5)
                            } else {
                                true
                            }
                        };

                        if should_process {
                            processed_files.lock().unwrap().insert(path.clone(), now);
                            
                            // Small delay to ensure file write is complete
                            tokio::time::sleep(Duration::from_secs(1)).await;
                            
                            Self::process_file(path, filter_options, filter, app).await?;
                        }
                    }
                }
            }
            _ => {}
        }
        
        Ok(())
    }

    fn matches_pattern(path: &Path, pattern: &str) -> bool {
        let filename = path.file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("");

        // Simple pattern matching - could be enhanced with glob crate
        let pattern_clean = pattern.replace("*", "").replace("?", "");
        
        if pattern_clean.is_empty() {
            return true;
        }

        filename.contains(&pattern_clean) || 
        path.extension().and_then(|ext| ext.to_str()) == Some("txt") ||
        path.extension().and_then(|ext| ext.to_str()) == Some("conf")
    }

    async fn process_file(
        file_path: &Path,
        filter_options: &FilterOptions,
        filter: &ProxyFilter,
        app: &AppHandle,
    ) -> Result<()> {
        let file_path_str = file_path.to_string_lossy().to_string();
        
        println!("Processing new file: {}", file_path_str);

        let progress_callback = |message: String, _: f32| {
            println!("{}", message);
        };

        match filter.filter_files(
            vec![file_path_str.clone()], 
            filter_options.clone(), 
            progress_callback
        ).await {
            Ok((kept_lines, total_lines)) => {
                let event = FileProcessedEvent {
                    file_path: file_path_str.clone(),
                    kept_lines,
                    total_lines,
                    success: true,
                    message: if kept_lines > 0 {
                        format!("Processed {} - found {} matching proxies", 
                               file_path.file_name().unwrap_or_default().to_string_lossy(), 
                               kept_lines)
                    } else {
                        format!("Processed {} - no matching proxies found", 
                               file_path.file_name().unwrap_or_default().to_string_lossy())
                    },
                };

                let _ = app.emit("file-processed", &event);

                if kept_lines > 0 {
                    // Try to read the output file and copy to clipboard
                    if let Ok(content) = std::fs::read_to_string(&filter_options.output_file) {
                        let _ = app.emit("copy-to-clipboard", content);
                    }

                    // Try to open the output file
                    let _ = app.emit("open-output-file", &filter_options.output_file);
                }
            }
            Err(e) => {
                let event = FileProcessedEvent {
                    file_path: file_path_str,
                    kept_lines: 0,
                    total_lines: 0,
                    success: false,
                    message: format!("Error processing file: {}", e),
                };

                let _ = app.emit("file-processed", &event);
            }
        }

        Ok(())
    }
}
