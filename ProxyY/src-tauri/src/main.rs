use tauri::{
    menu::{Menu, MenuBuilder, MenuItemBuilder, PredefinedMenuItem},
    tray::{MouseButton, TrayIconBuilder, TrayIconEvent},
    Manager, WindowEvent, AppHandle, Emitter, Wry
};
use tauri_plugin_autostart::MacosLauncher;
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use tokio::time::{sleep, Duration};
use notify::{Watcher, RecursiveMode, Event, EventKind};
use std::path::{Path, PathBuf};
use std::fs;
use regex::Regex;

mod proxy_filter;
mod file_watcher;
mod config;

use proxy_filter::{ProxyFilter, FilterOptions};
use file_watcher::FileWatcher;
use config::AppConfig;

#[derive(Clone, serde::Serialize)]
struct FilterProgress {
    message: String,
    progress: f32,
}

#[derive(Clone, serde::Serialize)]
struct FilterResult {
    success: bool,
    kept_lines: usize,
    total_lines: usize,
    output_file: String,
}

type FileWatchers = Arc<Mutex<HashMap<String, FileWatcher>>>;

#[tauri::command]
async fn filter_proxies(
    files: Vec<String>,
    countries: Vec<String>,
    proxy_types: Vec<String>,
    output_file: String,
    app: AppHandle,
) -> Result<FilterResult, String> {
    let filter = ProxyFilter::new();
    let options = FilterOptions {
        countries,
        proxy_types,
        output_file: output_file.clone(),
    };
    
    // Progress callback
    let progress_callback = |message: String, progress: f32| {
        let _ = app.emit("filter-progress", FilterProgress {
            message,
            progress,
        });
    };
    
    match filter.filter_files(files, options, progress_callback).await {
        Ok((kept_lines, total_lines)) => Ok(FilterResult {
            success: true,
            kept_lines,
            total_lines,
            output_file,
        }),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
async fn start_file_monitoring(
    folder_path: String,
    pattern: String,
    countries: Vec<String>,
    proxy_types: Vec<String>,
    output_file: String,
    watchers: tauri::State<'_, FileWatchers>,
    app: AppHandle,
) -> Result<String, String> {
    let watcher_id = uuid::Uuid::new_v4().to_string();
    
    let filter_options = FilterOptions {
        countries,
        proxy_types,
        output_file,
    };
    
    let file_watcher = FileWatcher::new(
        folder_path,
        pattern,
        filter_options,
        app.clone(),
    ).map_err(|e| e.to_string())?;
    
    watchers.lock().unwrap().insert(watcher_id.clone(), file_watcher);
    
    let _ = app.emit("monitoring-started", watcher_id.clone());
    
    Ok(watcher_id)
}

#[tauri::command]
async fn stop_file_monitoring(
    watcher_id: String,
    watchers: tauri::State<'_, FileWatchers>,
    app: AppHandle,
) -> Result<(), String> {
    if let Some(_watcher) = watchers.lock().unwrap().remove(&watcher_id) {
        let _ = app.emit("monitoring-stopped", watcher_id);
        Ok(())
    } else {
        Err("Watcher not found".to_string())
    }
}

#[tauri::command]
async fn save_config(config: AppConfig) -> Result<(), String> {
    config.save().map_err(|e| e.to_string())
}

#[tauri::command]
async fn load_config() -> Result<AppConfig, String> {
    AppConfig::load().map_err(|e| e.to_string())
}

#[tauri::command]
async fn open_file_external(file_path: String) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        std::process::Command::new("cmd")
            .args(["/C", "start", "", &file_path])
            .spawn()
            .map_err(|e| e.to_string())?;
    }
    
    #[cfg(target_os = "macos")]
    {
        std::process::Command::new("open")
            .arg(&file_path)
            .spawn()
            .map_err(|e| e.to_string())?;
    }
    
    #[cfg(target_os = "linux")]
    {
        std::process::Command::new("xdg-open")
            .arg(&file_path)
            .spawn()
            .map_err(|e| e.to_string())?;
    }
    
    Ok(())
}

#[tauri::command]
async fn show_notification_native(title: String, body: String) -> Result<(), String> {
    // This will be handled by the frontend using the notification plugin
    Ok(())
}

fn create_tray_menu(app: &AppHandle) -> Menu<Wry> {
    MenuBuilder::new(app)
        .items(&[
            &MenuItemBuilder::with_id("show", "Show")
                .build(app)
                .unwrap(),
            &MenuItemBuilder::with_id("hide", "Hide")
                .build(app)
                .unwrap(),
            &PredefinedMenuItem::separator(app).unwrap(),
            &MenuItemBuilder::with_id("toggle_monitoring", "Toggle Monitoring")
                .build(app)
                .unwrap(),
            &PredefinedMenuItem::separator(app).unwrap(),
            &MenuItemBuilder::with_id("quit", "Quit")
                .build(app)
                .unwrap(),
        ])
        .build()
        .unwrap()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            Some(vec!["--minimized"])
        ))
        .plugin(tauri_plugin_clipboard_manager::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_os::init())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .manage(FileWatchers::default())
        .invoke_handler(tauri::generate_handler![
            filter_proxies,
            start_file_monitoring,
            stop_file_monitoring,
            save_config,
            load_config,
            open_file_external,
            show_notification_native
        ])
        .setup(|app| {
            // Create system tray
            let tray_menu = create_tray_menu(app.handle());
            let _tray = TrayIconBuilder::with_id("main-tray")
                .menu(&tray_menu)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "show" => {
                        let window = app.get_webview_window("main").unwrap();
                        window.show().unwrap();
                        window.set_focus().unwrap();
                    }
                    "hide" => {
                        let window = app.get_webview_window("main").unwrap();
                        window.hide().unwrap();
                    }
                    "toggle_monitoring" => {
                        let _ = app.emit("toggle-monitoring-from-tray", ());
                    }
                    "quit" => {
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        ..
                    } = event
                    {
                        let app = tray.app_handle();
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                    }
                })
                .build(app)?;

            // Handle window events
            let window = app.get_webview_window("main").unwrap();
            let window_clone = window.clone();
            window.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    // Prevent default close and hide window instead
                    api.prevent_close();
                    let _ = window_clone.hide();
                }
            });

            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

fn main() {
    run();
}
