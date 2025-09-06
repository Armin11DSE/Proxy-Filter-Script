Proxy Filter Script
===================

A simple Python script to filter and merge proxy configurations (e.g., from Nekoray .txt files).
It scans one or more input files, keeps only the lines whose REMARK part (the text after "#")
contains a given keyword (such as "USA" or "🇺🇸"), and writes the results into a single output file.

This prevents false matches inside the encoded proxy strings.

------------------------------------------------------------

Features
------------------------------------------------------------

- Filter proxies by keyword (default: "USA")
- Accepts glob patterns (e.g., ./proxies/*.txt)
- Case-insensitive filtering
- Only checks the remark part (after "#")
- Merges results from multiple files into one output
- Automatically opens the output file after finishing

------------------------------------------------------------

Requirements
------------------------------------------------------------

- Python 3.7+
- Works on Linux, macOS, and Windows

------------------------------------------------------------

Usage Examples
------------------------------------------------------------

1. Basic usage:
   python filter_proxy.py "./*.txt"

   Reads all .txt files in the current directory,
   keeps only proxies containing "USA" in the remark,
   saves results into "filtered_proxies.txt",
   and opens the file automatically.

2. Custom filter:
   python filter_proxy.py "./*.txt" -f "🇺🇸"

3. Custom output file:
   python filter_proxy.py "./*.txt" -f "United States" -o us_only.txt

------------------------------------------------------------

Example
------------------------------------------------------------

Input file (proxies.txt):
  vless://...#🇫🇷 France-1
  vless://...#🇺🇸 US-1
  vless://...#🇺🇸 US-2

Command:
  python filter_proxy.py proxies.txt -f "🇺🇸"

Output file (us_only.txt):
  vless://...#🇺🇸 US-1
  vless://...#🇺🇸 US-2

------------------------------------------------------------

Notes
------------------------------------------------------------

- Filtering is case-insensitive.
- Duplicates are kept (to remove duplicates, you can extend the script using set()).
- File auto-opening is supported:
  - Windows → os.startfile
  - macOS  → open
  - Linux  → xdg-open
