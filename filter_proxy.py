#!/usr/bin/env python3
import argparse
import glob
import os
import platform
import subprocess
import sys
import time
import threading
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import pyperclip
import json
# import winreg
from PIL import Image, ImageDraw

try:
    import winreg
except:
    pass

# GUI imports with fallback
try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext
    import pystray
    from pystray import MenuItem as item
    GUI_AVAILABLE = True
except ImportError:
    GUI_AVAILABLE = False
    print("Warning: GUI dependencies not available. GUI mode disabled.")

def install_requirements():
    """Install required packages if not available"""
    required_packages = ['watchdog', 'pyperclip', 'pillow', 'pystray']
    
    for package in required_packages:
        try:
            if package == 'pillow':
                __import__('PIL')
            else:
                __import__(package)
        except ImportError:
            print(f"Installing {package}...")
            try:
                subprocess.check_call([sys.executable, '-m', 'pip', 'install', package])
            except:
                print(f"Warning: Could not install {package}")

def get_config_path():
    """Get the configuration file path"""
    if platform.system() == "Windows":
        config_dir = os.path.join(os.environ.get('APPDATA', ''), 'ProxyFilter')
    else:
        config_dir = os.path.join(os.path.expanduser('~'), '.config', 'proxyfilter')
    
    os.makedirs(config_dir, exist_ok=True)
    return os.path.join(config_dir, 'config.json')

def save_config(config):
    """Save configuration to file"""
    try:
        with open(get_config_path(), 'w') as f:
            json.dump(config, f, indent=2)
    except Exception as e:
        print(f"Failed to save config: {e}")

def load_config():
    """Load configuration from file"""
    try:
        with open(get_config_path(), 'r') as f:
            return json.load(f)
    except:
        return {}

def set_autostart(enable=True):
    """Set application to start automatically with system"""
    app_name = "ProxyFilter"
    app_path = os.path.abspath(sys.argv[0])
    
    try:
        if platform.system() == "Windows":
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
                if enable:
                    winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, f'"{sys.executable}" "{app_path}" --gui --minimized')
                else:
                    winreg.DeleteValue(key, app_name)
                winreg.CloseKey(key)
                return True
            except FileNotFoundError:
                if not enable:  # Key doesn't exist, which is fine if we're disabling
                    return True
            except Exception as e:
                print(f"Windows autostart error: {e}")
                
        elif platform.system() == "Darwin":  # macOS
            plist_dir = os.path.expanduser("~/Library/LaunchAgents")
            plist_file = os.path.join(plist_dir, f"com.proxyfilter.{app_name.lower()}.plist")
            
            if enable:
                plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.proxyfilter.{app_name.lower()}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>{app_path}</string>
        <string>--gui</string>
        <string>--minimized</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>LaunchOnlyOnce</key>
    <true/>
</dict>
</plist>"""
                os.makedirs(plist_dir, exist_ok=True)
                with open(plist_file, 'w') as f:
                    f.write(plist_content)
                subprocess.run(["launchctl", "load", plist_file], check=False)
            else:
                if os.path.exists(plist_file):
                    subprocess.run(["launchctl", "unload", plist_file], check=False)
                    os.remove(plist_file)
            return True
            
        elif platform.system() == "Linux":
            desktop_dir = os.path.expanduser("~/.config/autostart")
            desktop_file = os.path.join(desktop_dir, f"{app_name}.desktop")
            
            if enable:
                desktop_content = f"""[Desktop Entry]
Type=Application
Name={app_name}
Exec={sys.executable} "{app_path}" --gui --minimized
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true"""
                os.makedirs(desktop_dir, exist_ok=True)
                with open(desktop_file, 'w') as f:
                    f.write(desktop_content)
            else:
                if os.path.exists(desktop_file):
                    os.remove(desktop_file)
            return True
            
    except Exception as e:
        print(f"Failed to set autostart: {e}")
        return False
    
    return False

def create_icon():
    """Create a system tray icon"""
    try:
        # Create a simple icon
        width = 64
        height = 64
        image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        dc = ImageDraw.Draw(image)
        
        # Draw a modern proxy icon
        # Outer circle
        dc.ellipse([4, 4, width-4, height-4], fill=(45, 55, 72), outline=(99, 102, 241), width=3)
        # Inner elements representing network/proxy
        dc.ellipse([20, 20, 44, 44], fill=(99, 102, 241))
        dc.rectangle([32, 10, 36, 54], fill=(255, 255, 255))
        dc.rectangle([10, 30, 54, 34], fill=(255, 255, 255))
        
        return image
    except:
        # Fallback: create a simple colored square
        image = Image.new('RGBA', (64, 64), (99, 102, 241, 255))
        return image

def show_notification(title, message, notification_type="info"):
    """Cross-platform notification system"""
    try:
        system = platform.system()
        
        if system == "Windows":
            try:
                import win10toast
                toaster = win10toast.ToastNotifier()
                toaster.show_toast(title, message, duration=5)
            except ImportError:
                try:
                    import tkinter.messagebox as mb
                    if notification_type == "info":
                        mb.showinfo(title, message)
                    elif notification_type == "warning":
                        mb.showwarning(title, message)
                    elif notification_type == "error":
                        mb.showerror(title, message)
                except:
                    print(f"NOTIFICATION - {title}: {message}")
                    
        elif system == "Darwin":
            script = f'display notification "{message}" with title "{title}"'
            subprocess.run(["osascript", "-e", script], check=False)
            
        elif system == "Linux":
            try:
                subprocess.run(["notify-send", title, message], check=True)
            except (subprocess.CalledProcessError, FileNotFoundError):
                print(f"NOTIFICATION - {title}: {message}")
        else:
            print(f"NOTIFICATION - {title}: {message}")
            
    except Exception as e:
        print(f"NOTIFICATION - {title}: {message}")

def copy_to_clipboard(text):
    """Copy text to clipboard with error handling"""
    try:
        pyperclip.copy(text)
        return True
    except Exception as e:
        print(f"Failed to copy to clipboard: {e}")
        return False

def filter_proxies(files, countries=None, proxy_types=None, output_file="filtered_proxies.txt", progress_callback=None):
    """Filter proxies by countries and/or proxy types"""
    if countries is None:
        countries = []
    if proxy_types is None:
        proxy_types = []
    
    total_lines = 0
    kept_lines = 0
    filtered_all = []

    for i, input_file in enumerate(files):
        try:
            with open(input_file, "r", encoding="utf-8", errors='ignore') as f:
                lines = f.readlines()
        except Exception as e:
            if progress_callback:
                progress_callback(f"Error reading {input_file}: {e}")
            continue

        file_kept = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Check country filter
            country_match = True
            if countries:
                country_match = False
                remark = line.split("#", 1)[-1] if "#" in line else ""
                for country in countries:
                    if country.lower() in remark.lower():
                        country_match = True
                        break
            
            # Check proxy type filter
            type_match = True
            if proxy_types:
                type_match = False
                line_lower = line.lower()
                for proxy_type in proxy_types:
                    if proxy_type.lower() == "shadowsocks" and ("ss://" in line_lower or "shadowsocks" in line_lower):
                        type_match = True
                        break
                    elif proxy_type.lower() == "vless" and "vless://" in line_lower:
                        type_match = True
                        break
                    elif proxy_type.lower() == "vmess" and "vmess://" in line_lower:
                        type_match = True
                        break
            
            if country_match and type_match:
                filtered_all.append(line + "\n" if not line.endswith("\n") else line)
                file_kept += 1

        total_lines += len(lines)
        kept_lines += file_kept

        if progress_callback:
            progress_callback(f"{input_file}: kept {file_kept} / {len(lines)}")

    # Write filtered results
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_file)), exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.writelines(filtered_all)
    except Exception as e:
        if progress_callback:
            progress_callback(f"Error writing output file: {e}")
        return False, 0

    if progress_callback:
        progress_callback(f"\n==> Wrote {kept_lines} filtered proxies (out of {total_lines}) into {output_file}")

    return True, kept_lines

def open_file(filepath):
    """Cross-platform file opening"""
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(filepath)
        elif system == "Darwin":
            subprocess.run(["open", filepath], check=False)
        else:
            subprocess.run(["xdg-open", filepath], check=False)
        return True
    except Exception as e:
        print(f"Could not open file: {e}")
        return False

class ProxyFileHandler(FileSystemEventHandler):
    """Handler for file system events"""
    
    def __init__(self, pattern, countries, proxy_types, output_file, notification_callback=None):
        super().__init__()
        self.pattern = pattern
        self.countries = countries
        self.proxy_types = proxy_types
        self.output_file = output_file
        self.notification_callback = notification_callback or show_notification
        self.processed_files = set()
        
    def matches_pattern(self, filepath):
        """Check if file matches the pattern"""
        filename = os.path.basename(filepath)
        pattern = self.pattern.replace('*', '').replace('?', '')
        return pattern in filename or filepath.endswith(('.txt', '.conf'))
    
    def on_created(self, event):
        if not event.is_directory and self.matches_pattern(event.src_path):
            time.sleep(1)
            self.process_file(event.src_path)
    
    def on_modified(self, event):
        if not event.is_directory and self.matches_pattern(event.src_path):
            if event.src_path not in self.processed_files:
                self.processed_files.add(event.src_path)
                threading.Timer(5.0, lambda: self.processed_files.discard(event.src_path)).start()
                
                time.sleep(1)
                self.process_file(event.src_path)
    
    def process_file(self, filepath):
        """Process a single file"""
        try:
            print(f"Processing new file: {filepath}")
            success, kept_lines = filter_proxies(
                files=[filepath],
                countries=self.countries,
                proxy_types=self.proxy_types,
                output_file=self.output_file,
                progress_callback=print
            )
            
            if success and kept_lines > 0:
                try:
                    with open(self.output_file, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    clipboard_success = copy_to_clipboard(content)
                    file_opened = open_file(self.output_file)
                    
                    message = f"Processed {filepath}\n"
                    message += f"Found {kept_lines} matching proxies\n"
                    if clipboard_success:
                        message += "✓ Copied to clipboard\n"
                    if file_opened:
                        message += "✓ Opened output file"
                    
                    self.notification_callback("Proxy Filter", message, "info")
                    
                except Exception as e:
                    print(f"Error in post-processing: {e}")
                    self.notification_callback("Proxy Filter", f"Processed file but error in post-processing: {e}", "warning")
            
            elif success and kept_lines == 0:
                self.notification_callback("Proxy Filter", f"Processed {filepath} but no matching proxies found", "info")
            else:
                self.notification_callback("Proxy Filter", f"Failed to process {filepath}", "error")
                
        except Exception as e:
            print(f"Error processing file {filepath}: {e}")
            self.notification_callback("Proxy Filter", f"Error processing {filepath}: {e}", "error")

class AutomationManager:
    """Manages the automation/background monitoring"""
    
    def __init__(self):
        self.observer = None
        self.is_running = False
        
    def start_monitoring(self, folder_path, pattern, countries, proxy_types, output_file):
        """Start monitoring a folder for new files"""
        try:
            if self.is_running:
                self.stop_monitoring()
            
            folder_path = os.path.abspath(folder_path)
            if not os.path.exists(folder_path):
                raise ValueError(f"Folder does not exist: {folder_path}")
            
            event_handler = ProxyFileHandler(pattern, countries, proxy_types, output_file)
            
            self.observer = Observer()
            self.observer.schedule(event_handler, folder_path, recursive=False)
            self.observer.start()
            self.is_running = True
            
            print(f"Started monitoring {folder_path} for pattern: {pattern}")
            show_notification("Proxy Filter", f"Started monitoring {folder_path}", "info")
            
            return True
            
        except Exception as e:
            print(f"Failed to start monitoring: {e}")
            show_notification("Proxy Filter", f"Failed to start monitoring: {e}", "error")
            return False
    
    def stop_monitoring(self):
        """Stop monitoring"""
        if self.observer and self.is_running:
            self.observer.stop()
            self.observer.join()
            self.is_running = False
            print("Stopped monitoring")

# GUI Classes (only if tkinter is available)
if GUI_AVAILABLE:
    class ModernStyle:
        """Modern styling constants"""
        # Color scheme - Modern dark theme
        BACKGROUND = "#1a1a1a"
        SURFACE = "#2d2d2d"
        PRIMARY = "#6366f1"
        SECONDARY = "#8b5cf6"
        SUCCESS = "#10b981"
        WARNING = "#f59e0b"
        ERROR = "#ef4444"
        TEXT_PRIMARY = "#ffffff"
        TEXT_SECONDARY = "#a1a1aa"
        ACCENT = "#3b82f6"
        
        # Fonts
        FONT_FAMILY = "Segoe UI"
        FONT_SIZE = 10
        FONT_SIZE_LARGE = 12
        FONT_SIZE_SMALL = 9

    class ProxyFilterGUI:
        def __init__(self, root, start_minimized=False):
            self.root = root
            self.root.title("Proxy Filter Pro")
            self.root.geometry("900x750")
            self.start_minimized = start_minimized
            
            # Configure modern styling
            self.setup_styles()
            
            # Variables
            self.file_pattern = tk.StringVar(value="./*.txt")
            self.output_file = tk.StringVar(value="filtered_proxies.txt")
            self.countries_var = tk.StringVar(value="USA")
            
            # Proxy type checkboxes
            self.shadowsocks_var = tk.BooleanVar()
            self.vless_var = tk.BooleanVar()
            self.vmess_var = tk.BooleanVar()
            
            # Automation variables
            self.auto_enabled = tk.BooleanVar()
            self.monitor_folder = tk.StringVar(value=os.getcwd())
            self.monitor_pattern = tk.StringVar(value="*.txt")
            self.autostart_var = tk.BooleanVar()
            
            self.automation_manager = AutomationManager()
            
            # Load configuration
            self.load_settings()
            
            # Setup UI
            self.setup_ui()
            
            # Setup system tray
            self.setup_tray()
            
            # Handle window events
            self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
            self.root.bind('<Unmap>', self.on_minimize)
            
            # Start minimized if requested
            if start_minimized:
                self.root.withdraw()
                
        def setup_styles(self):
            """Configure modern styling"""
            style = ttk.Style()
            
            # Configure theme
            style.theme_use('clam')
            
            # Configure colors
            style.configure('TFrame', background=ModernStyle.BACKGROUND)
            style.configure('TLabel', background=ModernStyle.BACKGROUND, foreground=ModernStyle.TEXT_PRIMARY, 
                          font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE))
            style.configure('TEntry', fieldbackground=ModernStyle.SURFACE, foreground=ModernStyle.TEXT_PRIMARY,
                          borderwidth=1, relief="solid")
            style.configure('TButton', background=ModernStyle.PRIMARY, foreground=ModernStyle.TEXT_PRIMARY,
                          borderwidth=0, relief="flat", padding=(20, 10))
            style.map('TButton', background=[('active', ModernStyle.ACCENT)])
            
            # Custom button styles
            style.configure('Success.TButton', background=ModernStyle.SUCCESS)
            style.map('Success.TButton', background=[('active', '#059669')])
            
            style.configure('Warning.TButton', background=ModernStyle.WARNING)
            style.map('Warning.TButton', background=[('active', '#d97706')])
            
            # Notebook styling
            style.configure('TNotebook', background=ModernStyle.BACKGROUND, borderwidth=0)
            style.configure('TNotebook.Tab', background=ModernStyle.SURFACE, foreground=ModernStyle.TEXT_SECONDARY,
                          padding=(20, 10), borderwidth=0)
            style.map('TNotebook.Tab', background=[('selected', ModernStyle.PRIMARY)],
                     foreground=[('selected', ModernStyle.TEXT_PRIMARY)])
            
            # Checkbutton styling
            style.configure('TCheckbutton', background=ModernStyle.BACKGROUND, foreground=ModernStyle.TEXT_PRIMARY,
                          focuscolor='none')
            
            # Configure root window
            self.root.configure(bg=ModernStyle.BACKGROUND)
            
        def setup_tray(self):
            """Setup system tray"""
            try:
                icon_image = create_icon()
                
                menu = pystray.Menu(
                    item('Show', self.show_window),
                    item('Hide', self.hide_window),
                    pystray.Menu.SEPARATOR,
                    item('Toggle Monitoring', self.toggle_monitoring_from_tray),
                    pystray.Menu.SEPARATOR,
                    item('Exit', self.quit_application)
                )
                
                self.tray_icon = pystray.Icon("ProxyFilter", icon_image, "Proxy Filter Pro", menu)
                
                # Start tray in separate thread
                tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True)
                tray_thread.start()
                
            except Exception as e:
                print(f"Failed to setup system tray: {e}")
                self.tray_icon = None
        
        def setup_ui(self):
            # Main container with padding
            main_container = tk.Frame(self.root, bg=ModernStyle.BACKGROUND)
            main_container.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
            
            # Header
            header_frame = tk.Frame(main_container, bg=ModernStyle.BACKGROUND)
            header_frame.pack(fill=tk.X, pady=(0, 20))
            
            title_label = tk.Label(header_frame, text="Proxy Filter Pro", 
                                 font=(ModernStyle.FONT_FAMILY, 20, "bold"),
                                 bg=ModernStyle.BACKGROUND, fg=ModernStyle.PRIMARY)
            title_label.pack(side=tk.LEFT)
            
            # Settings button
            settings_btn = ttk.Button(header_frame, text="⚙ Settings", command=self.show_settings)
            settings_btn.pack(side=tk.RIGHT)
            
            # Create modern notebook
            self.notebook = ttk.Notebook(main_container)
            self.notebook.pack(fill=tk.BOTH, expand=True)
            
            # Manual tab
            manual_frame = tk.Frame(self.notebook, bg=ModernStyle.BACKGROUND, padx=20, pady=20)
            self.notebook.add(manual_frame, text="🔍 Manual Filtering")
            self.setup_manual_tab(manual_frame)
            
            # Automation tab
            auto_frame = tk.Frame(self.notebook, bg=ModernStyle.BACKGROUND, padx=20, pady=20)
            self.notebook.add(auto_frame, text="🤖 Auto Monitoring")
            self.setup_automation_tab(auto_frame)
        
        def create_section(self, parent, title):
            """Create a modern section with title"""
            section_frame = tk.Frame(parent, bg=ModernStyle.SURFACE, relief="flat", bd=1)
            section_frame.pack(fill=tk.X, pady=(0, 15))
            
            # Section header
            header = tk.Frame(section_frame, bg=ModernStyle.PRIMARY, height=40)
            header.pack(fill=tk.X)
            header.pack_propagate(False)
            
            title_label = tk.Label(header, text=title, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE_LARGE, "bold"),
                                 bg=ModernStyle.PRIMARY, fg=ModernStyle.TEXT_PRIMARY)
            title_label.pack(expand=True)
            
            # Content area
            content = tk.Frame(section_frame, bg=ModernStyle.SURFACE, padx=20, pady=15)
            content.pack(fill=tk.BOTH, expand=True)
            
            return content
        
        def setup_manual_tab(self, parent):
            # File Selection Section
            file_section = self.create_section(parent, "📁 File Selection")
            
            tk.Label(file_section, text="File Pattern:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=0, column=0, sticky=tk.W, pady=5)
            
            pattern_frame = tk.Frame(file_section, bg=ModernStyle.SURFACE)
            pattern_frame.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5, padx=(10, 0))
            
            pattern_entry = ttk.Entry(pattern_frame, textvariable=self.file_pattern, width=50)
            pattern_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            
            browse_btn = ttk.Button(pattern_frame, text="📂 Browse", command=self.browse_files)
            browse_btn.pack(side=tk.RIGHT, padx=(10, 0))
            
            # Filtering Section
            filter_section = self.create_section(parent, "🌍 Filtering Options")
            
            tk.Label(filter_section, text="Countries:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=0, column=0, sticky=tk.W, pady=5)
            
            countries_entry = ttk.Entry(filter_section, textvariable=self.countries_var, width=60)
            countries_entry.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5, padx=(10, 0))
            
            tk.Label(filter_section, text="(comma-separated, e.g., USA, UK, Germany)", 
                    font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE_SMALL), 
                    bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_SECONDARY).grid(row=1, column=1, columnspan=2, sticky=tk.W, padx=(10, 0))
            
            tk.Label(filter_section, text="Proxy Types:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=2, column=0, sticky=tk.W, pady=(15, 5))
            
            types_frame = tk.Frame(filter_section, bg=ModernStyle.SURFACE)
            types_frame.grid(row=2, column=1, columnspan=2, sticky=tk.W, pady=(15, 5), padx=(10, 0))
            
            ttk.Checkbutton(types_frame, text="Shadowsocks", variable=self.shadowsocks_var).pack(side=tk.LEFT, padx=(0, 20))
            ttk.Checkbutton(types_frame, text="VLESS", variable=self.vless_var).pack(side=tk.LEFT, padx=(0, 20))
            ttk.Checkbutton(types_frame, text="VMess", variable=self.vmess_var).pack(side=tk.LEFT)
            
            # Output Section
            output_section = self.create_section(parent, "💾 Output Options")
            
            tk.Label(output_section, text="Output File:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=0, column=0, sticky=tk.W, pady=5)
            
            output_frame = tk.Frame(output_section, bg=ModernStyle.SURFACE)
            output_frame.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5, padx=(10, 0))
            
            output_entry = ttk.Entry(output_frame, textvariable=self.output_file, width=50)
            output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            
            output_btn = ttk.Button(output_frame, text="📂 Browse", command=self.browse_output)
            output_btn.pack(side=tk.RIGHT, padx=(10, 0))
            
            # Action Buttons
            button_frame = tk.Frame(output_section, bg=ModernStyle.SURFACE)
            button_frame.grid(row=1, column=0, columnspan=3, pady=(20, 0))
            
            self.filter_button = ttk.Button(button_frame, text="🚀 Filter Proxies", command=self.start_filtering, style='Success.TButton')
            self.filter_button.pack(side=tk.LEFT, padx=(0, 10))
            
            self.open_button = ttk.Button(button_frame, text="📖 Open Output", command=self.open_output_file, state='disabled')
            self.open_button.pack(side=tk.LEFT, padx=(0, 10))
            
            self.copy_button = ttk.Button(button_frame, text="📋 Copy to Clipboard", command=self.copy_output_to_clipboard, state='disabled')
            self.copy_button.pack(side=tk.LEFT)
            
            # Progress Section
            progress_section = self.create_section(parent, "📊 Progress")
            
            self.progress_text = scrolledtext.ScrolledText(progress_section, height=12, width=80,
                                                         bg=ModernStyle.BACKGROUND, fg=ModernStyle.TEXT_PRIMARY,
                                                         insertbackground=ModernStyle.TEXT_PRIMARY)
            self.progress_text.pack(fill=tk.BOTH, expand=True)
            
            # Configure grid weights
            file_section.master.columnconfigure(1, weight=1)
            filter_section.columnconfigure(1, weight=1)
            output_section.columnconfigure(1, weight=1)
        
        def setup_automation_tab(self, parent):
            # Status Section
            status_section = self.create_section(parent, "📡 Monitoring Status")
            
            status_frame = tk.Frame(status_section, bg=ModernStyle.SURFACE)
            status_frame.pack(fill=tk.X, pady=10)
            
            ttk.Checkbutton(status_frame, text="🔄 Enable Auto Monitoring", 
                           variable=self.auto_enabled, command=self.toggle_automation).pack(side=tk.LEFT)
            
            self.status_indicator = tk.Label(status_frame, text="●", font=(ModernStyle.FONT_FAMILY, 20),
                                            bg=ModernStyle.SURFACE, fg=ModernStyle.ERROR)
            self.status_indicator.pack(side=tk.RIGHT, padx=(10, 0))
            
            self.status_label = tk.Label(status_frame, text="Not monitoring", 
                                       font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE),
                                       bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_SECONDARY)
            self.status_label.pack(side=tk.RIGHT, padx=(10, 0))
            
            # Configuration Section
            config_section = self.create_section(parent, "⚙️ Configuration")
            
            tk.Label(config_section, text="Monitor Folder:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=0, column=0, sticky=tk.W, pady=5)
            
            folder_frame = tk.Frame(config_section, bg=ModernStyle.SURFACE)
            folder_frame.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5, padx=(10, 0))
            
            folder_entry = ttk.Entry(folder_frame, textvariable=self.monitor_folder, width=50)
            folder_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            
            folder_btn = ttk.Button(folder_frame, text="📂 Browse", command=self.browse_monitor_folder)
            folder_btn.pack(side=tk.RIGHT, padx=(10, 0))
            
            tk.Label(config_section, text="File Pattern:", bg=ModernStyle.SURFACE, 
                    fg=ModernStyle.TEXT_PRIMARY, font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE)).grid(row=1, column=0, sticky=tk.W, pady=5)
            
            pattern_entry = ttk.Entry(config_section, textvariable=self.monitor_pattern, width=60)
            pattern_entry.grid(row=1, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5, padx=(10, 0))
            
            # Filter settings reference
            filter_ref_section = self.create_section(parent, "🔗 Filter Settings")
            
            ref_label = tk.Label(filter_ref_section, 
                               text="Auto monitoring will use the same filter settings configured in the Manual tab:\n" +
                                    "• Countries and Proxy Types\n" +
                                    "• Output File Location\n\n" +
                                    "Configure these settings in the Manual tab first, then enable monitoring here.",
                               bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_SECONDARY,
                               font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE),
                               justify=tk.LEFT, wraplength=600)
            ref_label.pack(anchor=tk.W)
            
            # Features Section
            features_section = self.create_section(parent, "✨ Auto Features")
            
            features_text = """When a matching file is detected, the system will automatically:
            
✅ Filter proxies based on your criteria
✅ Open the output file in your default editor  
✅ Copy filtered results to clipboard
✅ Show system notifications for each action
✅ Run silently in the background"""
            
            features_label = tk.Label(features_section, text=features_text,
                                    bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_PRIMARY,
                                    font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE),
                                    justify=tk.LEFT, anchor=tk.W)
            features_label.pack(anchor=tk.W)
            
            # Configure grid weights
            config_section.columnconfigure(1, weight=1)
        
        def show_settings(self):
            """Show settings dialog"""
            settings_window = tk.Toplevel(self.root)
            settings_window.title("Settings")
            settings_window.geometry("400x300")
            settings_window.configure(bg=ModernStyle.BACKGROUND)
            settings_window.transient(self.root)
            settings_window.grab_set()
            
            # Center the window
            settings_window.geometry("+%d+%d" % (self.root.winfo_rootx() + 50, self.root.winfo_rooty() + 50))
            
            main_frame = tk.Frame(settings_window, bg=ModernStyle.BACKGROUND, padx=20, pady=20)
            main_frame.pack(fill=tk.BOTH, expand=True)
            
            # Autostart section
            autostart_section = self.create_section(main_frame, "🚀 System Integration")
            
            ttk.Checkbutton(autostart_section, text="Start with system (autostart)", 
                           variable=self.autostart_var, command=self.toggle_autostart).pack(anchor=tk.W, pady=5)
            
            info_label = tk.Label(autostart_section, 
                                text="When enabled, Proxy Filter will start automatically\nwhen your system boots up.",
                                bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_SECONDARY,
                                font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE_SMALL),
                                justify=tk.LEFT)
            info_label.pack(anchor=tk.W, pady=(0, 10))
            
            # System tray section
            tray_section = self.create_section(main_frame, "🔔 System Tray")
            
            tray_info = tk.Label(tray_section,
                               text="The application runs in the system tray when minimized.\n" +
                                    "Right-click the tray icon for quick actions:\n" +
                                    "• Show/Hide window\n" +
                                    "• Toggle monitoring\n" +
                                    "• Exit application",
                               bg=ModernStyle.SURFACE, fg=ModernStyle.TEXT_SECONDARY,
                               font=(ModernStyle.FONT_FAMILY, ModernStyle.FONT_SIZE_SMALL),
                               justify=tk.LEFT)
            tray_info.pack(anchor=tk.W)
            
            # Buttons
            button_frame = tk.Frame(main_frame, bg=ModernStyle.BACKGROUND)
            button_frame.pack(fill=tk.X, pady=(20, 0))
            
            ttk.Button(button_frame, text="Save & Close", command=lambda: [self.save_settings(), settings_window.destroy()]).pack(side=tk.RIGHT, padx=(10, 0))
            ttk.Button(button_frame, text="Cancel", command=settings_window.destroy).pack(side=tk.RIGHT)
        
        def toggle_autostart(self):
            """Toggle autostart setting"""
            try:
                success = set_autostart(self.autostart_var.get())
                if success:
                    status = "enabled" if self.autostart_var.get() else "disabled"
                    show_notification("Proxy Filter", f"Autostart {status} successfully!", "info")
                else:
                    # Revert the checkbox if it failed
                    self.autostart_var.set(not self.autostart_var.get())
                    show_notification("Proxy Filter", "Failed to change autostart setting", "error")
            except Exception as e:
                self.autostart_var.set(not self.autostart_var.get())
                show_notification("Proxy Filter", f"Autostart error: {e}", "error")
        
        def save_settings(self):
            """Save all settings to config file"""
            config = {
                'countries': self.countries_var.get(),
                'shadowsocks': self.shadowsocks_var.get(),
                'vless': self.vless_var.get(),
                'vmess': self.vmess_var.get(),
                'output_file': self.output_file.get(),
                'monitor_folder': self.monitor_folder.get(),
                'monitor_pattern': self.monitor_pattern.get(),
                'auto_enabled': self.auto_enabled.get(),
                'autostart': self.autostart_var.get()
            }
            save_config(config)
        
        def load_settings(self):
            """Load settings from config file"""
            config = load_config()
            
            self.countries_var.set(config.get('countries', 'USA'))
            self.shadowsocks_var.set(config.get('shadowsocks', False))
            self.vless_var.set(config.get('vless', False))
            self.vmess_var.set(config.get('vmess', False))
            self.output_file.set(config.get('output_file', 'filtered_proxies.txt'))
            self.monitor_folder.set(config.get('monitor_folder', os.getcwd()))
            self.monitor_pattern.set(config.get('monitor_pattern', '*.txt'))
            self.auto_enabled.set(config.get('auto_enabled', False))
            self.autostart_var.set(config.get('autostart', False))
            
            # Start monitoring if it was enabled
            if self.auto_enabled.get():
                self.root.after(1000, self.toggle_automation)  # Delay to ensure UI is ready
        
        def toggle_automation(self):
            if self.auto_enabled.get():
                countries = [c.strip() for c in self.countries_var.get().split(",")] if self.countries_var.get().strip() else []
                proxy_types = []
                if self.shadowsocks_var.get():
                    proxy_types.append("shadowsocks")
                if self.vless_var.get():
                    proxy_types.append("vless")
                if self.vmess_var.get():
                    proxy_types.append("vmess")
                
                success = self.automation_manager.start_monitoring(
                    self.monitor_folder.get(),
                    self.monitor_pattern.get(),
                    countries,
                    proxy_types,
                    self.output_file.get()
                )
                
                if success:
                    self.status_label.config(text="Monitoring active", fg=ModernStyle.SUCCESS)
                    self.status_indicator.config(fg=ModernStyle.SUCCESS)
                else:
                    self.auto_enabled.set(False)
                    self.status_label.config(text="Failed to start", fg=ModernStyle.ERROR)
                    self.status_indicator.config(fg=ModernStyle.ERROR)
            else:
                self.automation_manager.stop_monitoring()
                self.status_label.config(text="Not monitoring", fg=ModernStyle.TEXT_SECONDARY)
                self.status_indicator.config(fg=ModernStyle.ERROR)
            
            # Save settings
            self.save_settings()
        
        def toggle_monitoring_from_tray(self):
            """Toggle monitoring from system tray"""
            self.auto_enabled.set(not self.auto_enabled.get())
            self.toggle_automation()
        
        def browse_files(self):
            files = filedialog.askopenfilenames(
                title="Select proxy files",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if files:
                if len(files) == 1:
                    self.file_pattern.set(files[0])
                else:
                    self.selected_files = files
                    self.file_pattern.set(f"{len(files)} files selected")
        
        def browse_output(self):
            file_path = filedialog.asksaveasfilename(
                title="Save filtered proxies as",
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if file_path:
                self.output_file.set(file_path)
        
        def browse_monitor_folder(self):
            folder_path = filedialog.askdirectory(title="Select folder to monitor")
            if folder_path:
                self.monitor_folder.set(folder_path)
        
        def log_progress(self, message):
            """Thread-safe progress logging"""
            self.root.after(0, lambda: self.progress_text.insert(tk.END, message + "\n"))
            self.root.after(0, lambda: self.progress_text.see(tk.END))
        
        def start_filtering(self):
            self.filter_button.config(state='disabled')
            self.open_button.config(state='disabled')
            self.copy_button.config(state='disabled')
            self.progress_text.delete(1.0, tk.END)
            
            thread = threading.Thread(target=self.do_filtering)
            thread.daemon = True
            thread.start()
        
        def do_filtering(self):
            try:
                # Get files
                if hasattr(self, 'selected_files'):
                    files = self.selected_files
                else:
                    files = glob.glob(self.file_pattern.get())
                
                if not files:
                    self.log_progress("No files matched the pattern.")
                    return
                
                # Parse countries
                countries_text = self.countries_var.get().strip()
                countries = [c.strip() for c in countries_text.split(",")] if countries_text else []
                
                # Parse proxy types
                proxy_types = []
                if self.shadowsocks_var.get():
                    proxy_types.append("shadowsocks")
                if self.vless_var.get():
                    proxy_types.append("vless")
                if self.vmess_var.get():
                    proxy_types.append("vmess")
                
                # Run filtering
                success, kept_lines = filter_proxies(
                    files=files,
                    countries=countries,
                    proxy_types=proxy_types,
                    output_file=self.output_file.get(),
                    progress_callback=self.log_progress
                )
                
                if success:
                    self.root.after(0, lambda: self.open_button.config(state='normal'))
                    self.root.after(0, lambda: self.copy_button.config(state='normal'))
                    self.log_progress("✅ Filtering completed successfully!")
                    show_notification("Proxy Filter", f"Filtering completed! Found {kept_lines} matching proxies.", "info")
                else:
                    self.log_progress("❌ Filtering failed!")
                    show_notification("Proxy Filter", "Filtering failed!", "error")
                    
            except Exception as e:
                self.log_progress(f"❌ Error during filtering: {e}")
            finally:
                self.root.after(0, lambda: self.filter_button.config(state='normal'))
        
        def open_output_file(self):
            open_file(self.output_file.get())
        
        def copy_output_to_clipboard(self):
            try:
                with open(self.output_file.get(), 'r', encoding='utf-8') as f:
                    content = f.read()
                if copy_to_clipboard(content):
                    show_notification("Proxy Filter", "Content copied to clipboard!", "info")
                else:
                    show_notification("Proxy Filter", "Failed to copy to clipboard", "warning")
            except Exception as e:
                show_notification("Proxy Filter", f"Error copying to clipboard: {e}", "error")
        
        def show_window(self):
            """Show the main window"""
            self.root.deiconify()
            self.root.lift()
            self.root.attributes('-topmost', True)
            self.root.after(100, lambda: self.root.attributes('-topmost', False))
        
        def hide_window(self):
            """Hide the main window"""
            self.root.withdraw()
        
        def on_minimize(self, event):
            """Handle window minimize event"""
            if event.widget == self.root:
                self.root.withdraw()
        
        def on_closing(self):
            """Handle window closing"""
            self.save_settings()
            self.root.withdraw()  # Hide instead of closing
        
        def quit_application(self):
            """Actually quit the application"""
            if self.automation_manager.is_running:
                self.automation_manager.stop_monitoring()
            
            if self.tray_icon:
                self.tray_icon.stop()
            
            self.root.quit()
            self.root.destroy()

def main():
    # Install requirements if needed
    try:
        install_requirements()
    except Exception as e:
        print(f"Warning: Could not install requirements: {e}")

    parser = argparse.ArgumentParser(description="Filter proxies by countries and/or proxy types with automation support.")
    parser.add_argument("pattern", nargs='?', help="File pattern, e.g. './*.txt'")
    parser.add_argument("--filter", "-f", help="Countries to keep (comma-separated, e.g., 'USA,UK,Germany')")
    parser.add_argument("--types", "-t", help="Proxy types to keep (comma-separated: shadowsocks,vless,vmess)")
    parser.add_argument("--outfile", "-o", default="filtered_proxies.txt", help="Output file (default: filtered_proxies.txt)")
    parser.add_argument("--gui", "-g", action="store_true", help="Launch graphical interface")
    parser.add_argument("--auto", "-a", help="Auto-monitor folder path")
    parser.add_argument("--auto-pattern", "-p", default="*.txt", help="File pattern for auto-monitoring (default: *.txt)")
    parser.add_argument("--minimized", "-m", action="store_true", help="Start GUI minimized to system tray")

    args = parser.parse_args()

    # Auto monitoring mode
    if args.auto:
        countries = [c.strip() for c in args.filter.split(",")] if args.filter else []
        proxy_types = [t.strip() for t in args.types.split(",")] if args.types else []
        
        automation_manager = AutomationManager()
        success = automation_manager.start_monitoring(
            args.auto,
            args.auto_pattern,
            countries,
            proxy_types,
            args.outfile
        )
        
        if success:
            try:
                print("Monitoring started. Press Ctrl+C to stop...")
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                automation_manager.stop_monitoring()
                print("\nMonitoring stopped.")
        return

    # Launch GUI if requested or if no pattern provided
    if args.gui or not args.pattern:
        if not GUI_AVAILABLE:
            print("GUI not available. Install tkinter to use GUI mode.")
            return
            
        root = tk.Tk()
        app = ProxyFilterGUI(root, start_minimized=args.minimized)
        root.mainloop()
        return

    # Command line mode
    files = glob.glob(args.pattern)
    if not files:
        print("No files matched the pattern.")
        return

    # Parse countries
    countries = [c.strip() for c in args.filter.split(",")] if args.filter else []
    
    # Parse proxy types
    proxy_types = [t.strip() for t in args.types.split(",")] if args.types else []

    success, kept_lines = filter_proxies(
        files=files,
        countries=countries,
        proxy_types=proxy_types,
        output_file=args.outfile,
        progress_callback=print
    )
    
    if success and kept_lines > 0:
        # Copy to clipboard
        try:
            with open(args.outfile, 'r', encoding='utf-8') as f:
                content = f.read()
            if copy_to_clipboard(content):
                print("✓ Content copied to clipboard")
            else:
                print("✗ Failed to copy to clipboard")
        except Exception as e:
            print(f"✗ Error copying to clipboard: {e}")
        
        # Open file
        if open_file(args.outfile):
            print("✓ Output file opened")
        else:
            print("✗ Failed to open output file")
        
        show_notification("Proxy Filter", f"Processing completed! Found {kept_lines} matching proxies.", "info")

if __name__ == "__main__":
    main()