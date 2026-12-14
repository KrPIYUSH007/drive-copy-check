"""Compare a local folder with a Google Drive metadata export."""

import argparse
import hashlib
import json
import re
import threading
from collections import Counter
from pathlib import Path


def read_manifest(path):
    return parse_manifest(path.read_text(encoding="utf-8-sig"))


def parse_manifest(log):
    records = {}
    declared = None
    for line in log.splitlines():
        if "Total files:" in line:
            match = re.search(r"Total files:\s*(\d+)\s*$", line)
            if match:
                declared = int(match[1])
        start = line.find('{"path":')
        if start < 0:
            continue
        entry, _ = json.JSONDecoder().raw_decode(line[start:])
        name = entry["path"]
        if not isinstance(name, str):
            raise ValueError("The manifest includes an invalid path.")
        parts = name.split("/")
        if any(not p or p in (".", "..") or ":" in p or "\\" in p for p in parts):
            raise ValueError(f"Invalid Drive path: {name}")
        if name in records:
            raise ValueError(f"Duplicate Drive path: {name}")
        records[name] = entry
    if declared is None or not records or len(records) != declared:
        raise ValueError("The export is empty or incomplete. Include the 'Total files' line.")
    return records


def compare(root, records, progress=lambda done, total: None):
    # Refuse to treat unreadable directories or reparse points as empty folders.
    def walk_error(error):
        raise error

    local = {}
    if root.is_file():
        local[root.name] = root
        folders = ()
    else:
        folders = root.walk(on_error=walk_error)
    if root.is_symlink() or getattr(root.lstat(), "st_file_attributes", 0) & 1024:
        raise ValueError(f"Linked or redirected item requires manual review: {root}")
    for folder, directories, files in folders:
        for name in directories + files:
            item = folder / name
            info = item.lstat()
            if item.is_symlink() or getattr(info, "st_file_attributes", 0) & 1024:
                raise ValueError(f"Linked or redirected item requires manual review: {item}")
        for name in files:
            item = folder / name
            if not item.is_file():
                raise ValueError(f"Unsupported local item: {item}")
            local[item.relative_to(root).as_posix()] = item
    counts = Counter()
    problems = []
    verified_bytes = 0
    for index, (name, item) in enumerate(sorted(local.items()), 1):
        before = item.stat()
        remote = records.get(name)
        if remote is None:
            outcome = "Missing on Drive"
        elif remote.get("bytes") is None or not re.fullmatch(
            r"[a-fA-F0-9]{32}", str(remote.get("md5"))
        ):
            outcome = "Metadata unavailable"
        elif before.st_size != int(remote["bytes"]):
            outcome = "Different byte size"
        else:
            with item.open("rb") as stream:
                checksum = hashlib.file_digest(stream, "md5").hexdigest()
            after = item.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                outcome = "Changed during verification"
            elif checksum != remote["md5"].lower():
                outcome = "Different checksum"
            else:
                outcome = "Verified"
                verified_bytes += before.st_size
        counts[outcome] += 1
        if outcome != "Verified":
            problems.append(f"{outcome} | {name}")
        progress(index, len(local))
    drive_only = sorted(records.keys() - local.keys())
    okay = bool(local) and counts["Verified"] == len(local)
    summary = [
        "All local files verified." if okay else "Local folder requires review. Keep your files.",
        f"Local files: {len(local):,}    Drive files: {len(records):,}",
        f"Verified: {counts['Verified']:,}    Verified space: {verified_bytes / 1024**3:.2f} GiB",
    ]
    summary.extend(f"{kind}: {count:,}" for kind, count in sorted(counts.items()) if kind != "Verified")
    if drive_only:
        summary.append(f"Drive-only files: {len(drive_only):,}")
    if okay:
        summary.append("If this folder is synced to Drive, deleting it may also delete the cloud copy.")
    return okay, "\n".join(summary + ([""] + problems if problems else []))


def gui():
    import queue
    import tkinter as tk
    from tkinter import filedialog, ttk

    window = tk.Tk()
    window.title("Drive Copy Check")
    window.geometry("740x500")
    window.minsize(560, 390)
    main = ttk.Frame(window, padding=22)
    main.pack(fill="both", expand=True)
    ttk.Label(main, text="Drive Copy Check", font=("Segoe UI", 21, "bold")).pack(anchor="w")
    ttk.Label(main, text="Verify a local folder against a Google Drive metadata export.").pack(anchor="w", pady=(4, 16))
    folder = tk.StringVar()
    manifest = tk.StringVar()
    pasted_log = ""
    for title, variable, chooser in (
        ("Local file or folder", folder, filedialog.askdirectory),
        ("Drive execution log", manifest, filedialog.askopenfilename),
    ):
        ttk.Label(main, text=title).pack(anchor="w")
        row = ttk.Frame(main)
        row.pack(fill="x", pady=(3, 12))
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)

        def browse(variable=variable, chooser=chooser):
            selection = chooser()
            if selection:
                variable.set(selection)

        ttk.Button(row, text="Folder…" if variable is folder else "Browse…", command=browse).pack(side="left", padx=(8, 0))
        if variable is folder:
            ttk.Button(row, text="File…", command=lambda: select_file(folder)).pack(side="left", padx=(5, 0))
        else:
            ttk.Button(row, text="Paste log…", command=lambda: show_paste()).pack(side="left", padx=(5, 0))

    def show_paste():
        dialog = tk.Toplevel(window)
        dialog.title("Paste Google Drive execution log")
        dialog.geometry("660x400")
        dialog.minsize(510, 280)
        dialog.transient(window)
        dialog.grab_set()
        content = ttk.Frame(dialog, padding=14)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Paste the full execution log, including the Total files line.").pack(anchor="w")
        buttons = ttk.Frame(content)
        buttons.pack(side="bottom", fill="x")
        editor = tk.Text(content, wrap="none", padx=8, pady=8, height=8, width=44)
        editor.pack(side="top", fill="both", expand=True, pady=8)
        if pasted_log:
            editor.insert("1.0", pasted_log)
        editor.focus_set()
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")

        def use_log():
            nonlocal pasted_log
            log = editor.get("1.0", "end-1c").strip()
            try:
                parse_manifest(log)
            except (ValueError, TypeError, KeyError) as error:
                error_label.configure(text=str(error))
                return
            pasted_log = log
            manifest.set("")
            status.set("Pasted Drive log is ready. Choose the local folder or file and click Verify.")
            dialog.destroy()

        ttk.Button(buttons, text="Use pasted log", command=use_log).pack(side="right", padx=8)
        error_label = ttk.Label(buttons, foreground="#9b1c1c", wraplength=270)
        error_label.pack(side="left", fill="x", expand=True)
        dialog.bind("<Control-Return>", lambda event: use_log())
        dialog.bind("<Escape>", lambda event: dialog.destroy())
    def select_file(variable):
        selection = filedialog.askopenfilename()
        if selection:
            variable.set(selection)

    status = tk.StringVar(value="Choose both inputs to begin.")
    events = queue.Queue()

    def start():
        manifest_name = manifest.get().strip()
        if not folder.get().strip() or not (manifest_name or pasted_log):
            status.set("Select a local file or folder and open or paste a Drive execution log.")
            return
        local_path = Path(folder.get().strip())
        log_text = pasted_log
        verify.configure(state="disabled")
        status.set("Reading the file lists…")
        output.delete("1.0", "end")

        def work():
            try:
                _, result = compare(
                    local_path, read_manifest(Path(manifest_name)) if manifest_name else parse_manifest(log_text),
                    lambda done, total: events.put(("progress", f"Checking {done:,} of {total:,} files")),
                )
                events.put(("finished", result))
            except (OSError, ValueError, TypeError, KeyError) as error:
                events.put(("finished", f"Could not verify the folder.\n{error}"))

        threading.Thread(target=work, daemon=True).start()

    def update():
        while not events.empty():
            event, message = events.get()
            if event == "progress":
                status.set(message)
            else:
                status.set("Verification finished.")
                output.insert("1.0", message)
                verify.configure(state="normal")
        window.after(120, update)

    actions = ttk.Frame(main)
    actions.pack(fill="x", pady=(0, 10))
    verify = ttk.Button(actions, text="Verify", command=start)
    verify.pack(side="left")
    ttk.Label(actions, textvariable=status).pack(side="left", padx=12)
    output = tk.Text(main, wrap="word", height=9, font=("Segoe UI", 10), padx=10, pady=10)
    output.pack(fill="both", expand=True)
    window.after(120, update)
    window.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs=2, metavar=("LOCAL_FOLDER", "DRIVE_LOG"))
    arguments = parser.parse_args()
    if arguments.compare:
        folder_path, log_path = map(Path, arguments.compare)
        passed, report = compare(folder_path, read_manifest(log_path))
        print(report)
        raise SystemExit(0 if passed else 1)
    gui()
