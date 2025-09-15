#!/usr/bin/env python3
import argparse
import glob
import os
import platform
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import re

def filter_proxies(files, countries=None, proxy_types=None, output_file="filtered_proxies.txt", progress_callback=None):
    """
    Filter proxies by countries and/or proxy types
    
    Args:
        files: List of input files
        countries: List of country keywords (case-insensitive)
        proxy_types: List of proxy types to filter (shadowsocks, vless, vmess)
        output_file: Output file path
        progress_callback: Optional callback for progress updates
    """
    if countries is None:
        countries = ["USA"]
    if proxy_types is None:
        proxy_types = []
    
    total_lines = 0
    kept_lines = 0
    filtered_all = []

    for i, input_file in enumerate(files):
        try:
            with open(input_file, "r", encoding="utf-8") as f:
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
            country_match = False
            if countries:
                remark = line.split("#", 1)[-1] if "#" in line else ""
                for country in countries:
                    if country.lower() in remark.lower():
                        country_match = True
                        break
            else:
                country_match = True
            
            # Check proxy type filter
            type_match = False
            if proxy_types:
                line_lower = line.lower()
                for proxy_type in proxy_types:
                    if proxy_type.lower() in line_lower:
                        # More specific matching for protocol types
                        if proxy_type.lower() == "shadowsocks" and ("ss://" in line_lower or "shadowsocks" in line_lower):
                            type_match = True
                            break
                        elif proxy_type.lower() == "vless" and "vless://" in line_lower:
                            type_match = True
                            break
                        elif proxy_type.lower() == "vmess" and "vmess://" in line_lower:
                            type_match = True
                            break
            else:
                type_match = True
            
            # Keep line if both filters match (or if filters are empty)
            if country_match and type_match:
                filtered_all.append(line + "\n" if not line.endswith("\n") else line)
                file_kept += 1

        total_lines += len(lines)
        kept_lines += file_kept

        if progress_callback:
            progress_callback(f"{input_file}: kept {file_kept} / {len(lines)}")

    # Write filtered results
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            f.writelines(filtered_all)
    except Exception as e:
        if progress_callback:
            progress_callback(f"Error writing output file: {e}")
        return False

    if progress_callback:
        progress_callback(f"\n==> Wrote {kept_lines} filtered proxies (out of {total_lines}) into {output_file}")

    return True

def open_file(filepath):
    """Open file with system default application"""
    try:
        if platform.system() == "Windows":
            os.startfile(filepath)
        elif platform.system() == "Darwin":
            subprocess.run(["open", filepath])
        else:
            subprocess.run(["xdg-open", filepath])
    except Exception as e:
        print(f"Could not open file: {e}")

class ProxyFilterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Proxy Filter Tool")
        self.root.geometry("700x600")
        
        # Variables
        self.file_pattern = tk.StringVar(value="./*.txt")
        self.output_file = tk.StringVar(value="filtered_proxies.txt")
        self.countries_var = tk.StringVar(value="USA")
        
        # Proxy type checkboxes
        self.shadowsocks_var = tk.BooleanVar()
        self.vless_var = tk.BooleanVar()
        self.vmess_var = tk.BooleanVar()
        
        self.setup_ui()
        
    def setup_ui(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # File pattern section
        ttk.Label(main_frame, text="File Pattern:").grid(row=0, column=0, sticky=tk.W, pady=5)
        pattern_frame = ttk.Frame(main_frame)
        pattern_frame.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Entry(pattern_frame, textvariable=self.file_pattern, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(pattern_frame, text="Browse", command=self.browse_files).pack(side=tk.RIGHT, padx=(5, 0))
        
        # Countries section
        ttk.Label(main_frame, text="Countries:").grid(row=1, column=0, sticky=tk.W, pady=5)
        ttk.Entry(main_frame, textvariable=self.countries_var, width=50).grid(row=1, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        ttk.Label(main_frame, text="(comma-separated, e.g., USA, UK, Germany)", font=('TkDefaultFont', 8)).grid(row=2, column=1, columnspan=2, sticky=tk.W)
        
        # Proxy types section
        ttk.Label(main_frame, text="Proxy Types:").grid(row=3, column=0, sticky=tk.W, pady=(15, 5))
        types_frame = ttk.Frame(main_frame)
        types_frame.grid(row=3, column=1, columnspan=2, sticky=tk.W, pady=(15, 5))
        
        ttk.Checkbutton(types_frame, text="Shadowsocks", variable=self.shadowsocks_var).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Checkbutton(types_frame, text="VLESS", variable=self.vless_var).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Checkbutton(types_frame, text="VMess", variable=self.vmess_var).pack(side=tk.LEFT)
        
        ttk.Label(main_frame, text="(leave all unchecked to include all types)", font=('TkDefaultFont', 8)).grid(row=4, column=1, columnspan=2, sticky=tk.W)
        
        # Output file section
        ttk.Label(main_frame, text="Output File:").grid(row=5, column=0, sticky=tk.W, pady=(15, 5))
        output_frame = ttk.Frame(main_frame)
        output_frame.grid(row=5, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=(15, 5))
        
        ttk.Entry(output_frame, textvariable=self.output_file, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(output_frame, text="Browse", command=self.browse_output).pack(side=tk.RIGHT, padx=(5, 0))
        
        # Buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=6, column=0, columnspan=3, pady=(20, 10))
        
        self.filter_button = ttk.Button(button_frame, text="Filter Proxies", command=self.start_filtering)
        self.filter_button.pack(side=tk.LEFT, padx=(0, 10))
        
        self.open_button = ttk.Button(button_frame, text="Open Output File", command=self.open_output_file, state='disabled')
        self.open_button.pack(side=tk.LEFT)
        
        # Progress area
        ttk.Label(main_frame, text="Progress:").grid(row=7, column=0, sticky=tk.W, pady=(20, 5))
        
        self.progress_text = scrolledtext.ScrolledText(main_frame, height=15, width=80)
        self.progress_text.grid(row=8, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(8, weight=1)
        
    def browse_files(self):
        files = filedialog.askopenfilenames(
            title="Select proxy files",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if files:
            # Convert to a pattern-like string for display
            if len(files) == 1:
                self.file_pattern.set(files[0])
            else:
                # Store multiple files in a way that can be processed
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
    
    def log_progress(self, message):
        """Thread-safe progress logging"""
        self.root.after(0, lambda: self.progress_text.insert(tk.END, message + "\n"))
        self.root.after(0, lambda: self.progress_text.see(tk.END))
    
    def start_filtering(self):
        # Disable button during processing
        self.filter_button.config(state='disabled')
        self.open_button.config(state='disabled')
        self.progress_text.delete(1.0, tk.END)
        
        # Start filtering in a separate thread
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
            success = filter_proxies(
                files=files,
                countries=countries,
                proxy_types=proxy_types,
                output_file=self.output_file.get(),
                progress_callback=self.log_progress
            )
            
            if success:
                self.root.after(0, lambda: self.open_button.config(state='normal'))
                self.log_progress("Filtering completed successfully!")
            else:
                self.log_progress("Filtering failed!")
                
        except Exception as e:
            self.log_progress(f"Error during filtering: {e}")
        finally:
            # Re-enable button
            self.root.after(0, lambda: self.filter_button.config(state='normal'))
    
    def open_output_file(self):
        open_file(self.output_file.get())

def main():
    parser = argparse.ArgumentParser(description="Filter proxies by countries and/or proxy types.")
    parser.add_argument("pattern", nargs='?', help="File pattern, e.g. './*.txt'")
    parser.add_argument("--filter", "-f", help="Countries to keep (comma-separated, e.g., 'USA,UK,Germany')")
    parser.add_argument("--types", "-t", help="Proxy types to keep (comma-separated: shadowsocks,vless,vmess)")
    parser.add_argument("--outfile", "-o", default="filtered_proxies.txt", help="Output file (default: filtered_proxies.txt)")
    parser.add_argument("--gui", "-g", action="store_true", help="Launch graphical interface")

    args = parser.parse_args()

    # Launch GUI if requested or if no pattern provided
    if args.gui or not args.pattern:
        root = tk.Tk()
        app = ProxyFilterGUI(root)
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

    success = filter_proxies(
        files=files,
        countries=countries,
        proxy_types=proxy_types,
        output_file=args.outfile,
        progress_callback=print
    )
    
    if success:
        open_file(args.outfile)

if __name__ == "__main__":
    main()