#!/usr/bin/env python3
import argparse
import glob
import os
import platform
import subprocess

def filter_proxies(files, keyword="USA", output_file="filtered_proxies.txt"):
    total_lines = 0
    kept_lines = 0
    filtered_all = []

    for input_file in files:
        with open(input_file, "r", encoding="utf-8") as f:
            lines = f.readlines()

        for line in lines:
            remark = line.split("#", 1)[-1] if "#" in line else ""
            if keyword.lower() in remark.lower():
                filtered_all.append(line)

        total_lines += len(lines)
        kept_lines += len([l for l in lines if keyword.lower() in (l.split("#", 1)[-1].lower() if "#" in l else "")])

        print(f"{input_file}: kept {kept_lines} / {total_lines}")

    with open(output_file, "w", encoding="utf-8") as f:
        f.writelines(filtered_all)

    print(f"\n==> Wrote {kept_lines} filtered proxies (out of {total_lines}) into {output_file}")

    # open the file automatically
    if platform.system() == "Windows":
        os.startfile(output_file)
    elif platform.system() == "Darwin":
        subprocess.run(["open", output_file])
    else:
        subprocess.run(["xdg-open", output_file])

def main():
    parser = argparse.ArgumentParser(description="Filter proxies by keyword into one file.")
    parser.add_argument("pattern", help="File pattern, e.g. './*.txt'")
    parser.add_argument("--filter", "-f", default="USA", help="Keyword to keep (default: 'USA')")
    parser.add_argument("--outfile", "-o", default="filtered_proxies.txt", help="Output file (default: filtered_proxies.txt)")

    args = parser.parse_args()

    files = glob.glob(args.pattern)
    if not files:
        print("No files matched the pattern.")
        return

    filter_proxies(files, args.filter, args.outfile)

if __name__ == "__main__":
    main()
