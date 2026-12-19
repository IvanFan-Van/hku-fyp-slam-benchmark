"""English desktop front end for the installed ROS 2 comparison workflow."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

ROOT = Path.cwd()
RESULTS = ROOT / "results"
INK, MUTED, GREEN = "#152f46", "#475f75", "#007669"
PAPER, PANEL = "#ffffff", "#f4f7fb"


def label(parent, text, size=11, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        bg=parent["bg"],
        fg=color,
        font=("DejaVu Sans", size, "bold" if bold else "normal"),
        anchor="w",
        justify="left",
        **kw,
    )


def button(parent, text, fn, primary=False):
    return tk.Button(
        parent,
        text=text,
        command=fn,
        relief="flat",
        borderwidth=0,
        bg=GREEN if primary else "#e1ebf2",
        fg=PAPER if primary else INK,
        activebackground="#bdeae2",
        cursor="hand2",
        pady=9,
        padx=12,
        font=("DejaVu Sans", 10, "bold"),
    )


class Desktop:
    def __init__(self, root):
        self.root = root
        root.option_add("*Font", "{DejaVu Sans} 10")
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Horizontal.TProgressbar", background=GREEN, troughcolor="#dbe5ed", borderwidth=0
        )
        root.title("SLAM Benchmark")
        root.configure(bg=PANEL)
        root.geometry("1170x730")
        root.minsize(1060, 680)
        root.protocol("WM_DELETE_WINDOW", self.close)
        RESULTS.mkdir(exist_ok=True)
        self.proc = self.bag = self.report = None
        self.closing = False
        self.mode = tk.StringVar(value="public")
        self.seconds = tk.StringVar(value="30")
        self.domain = tk.StringVar(value="0")
        side = tk.Frame(root, bg=PAPER, width=320)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        left = tk.Frame(side, bg=PAPER)
        left.pack(fill="both", expand=True, padx=22, pady=20)
        brand = tk.Frame(left, bg=INK)
        brand.pack(fill="x")
        label(brand, "  SLAM Benchmark", 16, PAPER, True, pady=12).pack(fill="x")
        label(left, "OFFLINE EVALUATION     /     ROS 2", 9, GREEN, True).pack(
            fill="x", pady=(10, 18)
        )
        label(left, "1    Choose a data source", 11, INK, True).pack(fill="x")
        self.radios = []
        for value, title in [
            ("public", "IPBLab  ·  Public dataset"),
            ("demo", "Quick example"),
            ("sim", "Gazebo simulation"),
            ("file", "Open a recording"),
            ("robot", "Record my robot"),
        ]:
            radio = tk.Radiobutton(
                left,
                text=title,
                variable=self.mode,
                value=value,
                command=self.configure,
                anchor="w",
                font=("DejaVu Sans", 11),
                fg=INK,
                bg=PAPER,
                activebackground=PAPER,
                selectcolor=PAPER,
                pady=7,
                padx=6,
                highlightthickness=0,
            )
            radio.pack(fill="x")
            self.radios.append(radio)
        self.options = tk.Frame(left, bg=PAPER)
        self.options.pack(fill="x", pady=(10, 0))
        self.start_button = button(left, "Compare algorithms", self.start, True)
        self.start_button.pack(side="bottom", fill="x")
        label(left, "SLAM Toolbox   +   Cartographer", 10, MUTED).pack(side="bottom", pady=10)
        main = tk.Frame(root, bg=PANEL)
        main.pack(side="left", fill="both", expand=True, padx=22, pady=16)
        top = tk.Frame(main, bg=PANEL)
        top.pack(fill="x")
        self.run_title = label(top, "Results", 16, INK, True)
        self.run_title.pack(side="left")
        self.history = ttk.Combobox(top, state="readonly", width=26, font=("DejaVu Sans", 10))
        self.history.pack(side="right", pady=5)
        self.history.bind("<<ComboboxSelected>>", lambda _: self.show(RESULTS / self.history.get()))
        label(top, "Saved runs", 10, MUTED).pack(side="right", padx=10)
        self.summary = label(main, "", 10, GREEN, True, wraplength=660, height=3)
        self.summary.pack(fill="x")
        self.preview = tk.Label(
            main,
            bg=PANEL,
            text="Choose a source, then click Compare algorithms.",
            font=("DejaVu Sans", 12),
            fg=MUTED,
        )
        self.preview.pack(fill="both", expand=True)
        self.actions = tk.Frame(main, bg=PANEL)
        self.actions.pack(fill="x", pady=6)
        self.details = button(self.actions, "Full report", self.open_report, True)
        self.details.pack(side="left", padx=(0, 8))
        button(self.actions, "Enlarge", self.enlarge).pack(side="left", padx=(0, 8))
        button(self.actions, "Export", self.export).pack(side="left")
        button(self.actions, "Reuse recording", self.reuse).pack(side="left", padx=8)
        button(self.actions, "Help", self.help).pack(side="right")
        self.progress = ttk.Progressbar(main, mode="determinate")
        self.progress.pack(fill="x", pady=6)
        self.status = label(main, "Ready to start", 10, MUTED, wraplength=660, height=2)
        self.status.pack(fill="x")
        self.configure()
        self.refresh()
        if not self.history["values"]:
            self.actions.pack_forget()
        if self.history["values"]:
            self.show(RESULTS / self.history["values"][0])

    def refresh(self):
        files = sorted(
            RESULTS.glob("*/comparison.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        self.history["values"] = [
            f.parent.name for f in files if (f.parent / "comparison.png").exists()
        ]

    def configure(self):
        for radio in self.radios:
            active = radio["value"] == self.mode.get()
            radio.config(bg="#d8f2eb" if active else PAPER, fg=GREEN if active else INK)
        for w in self.options.winfo_children():
            w.destroy()

        def hint(text):
            label(self.options, text, 10, MUTED, wraplength=262).pack(fill="x", pady=4)

        label(self.options, "2    Prepare your test", 11, INK, True).pack(fill="x", pady=(0, 6))
        mode = self.mode.get()
        if mode == "public":
            hint("IPBLab  /  Test 1")
            hint(
                "Follow a 42 m indoor route recorded by the University of Bonn. Both algorithms receive the same scans and wheel data."
            )
            hint("About 6 min   ·   18 MB first download")
            hint("No robot connection needed.")
        elif mode == "robot":
            hint(
                "Start your robot sensors. Turn off other mapping apps. Keep the robot still until the countdown starts, then drive it yourself. This app only listens."
            )
            for title, var in [
                ("Duration (seconds)", self.seconds),
                ("ROS domain (default 0)", self.domain),
            ]:
                line = tk.Frame(self.options, bg=PAPER)
                line.pack(fill="x", pady=4)
                label(line, title, 10).pack(side="left")
                ttk.Entry(line, width=6, textvariable=var).pack(side="right")
            button(self.options, "Connection guide", self.guide).pack(fill="x", pady=4)
        elif mode == "file":
            hint(
                "Choose the folder containing metadata.yaml and a .db3 file. Windows drives are under /mnt, for example /mnt/c."
            )
            button(self.options, "Choose recording folder", self.browse).pack(fill="x", pady=6)
            hint(str(self.bag)[-70:] if self.bag else "No recording selected")
        elif mode == "sim":
            hint(
                "Watch a virtual robot drive in Gazebo. The app records the trip once, closes the simulator and runs both algorithms on that trip. Allow about a minute."
            )
        else:
            hint(
                "Compare two mappers on a short Gazebo recording. Allow about a minute. The first run creates a recording if needed."
            )
            hint("The previous report stays visible until your new test finishes.")

    def browse(self):
        folder = filedialog.askdirectory(title="Select a ROS 2 recording", initialdir=RESULTS)
        if folder:
            self.bag = Path(folder)
            self.configure()

    def guide(self):
        messagebox.showinfo(
            "Connect a robot",
            "The robot must already be visible to ROS 2 in Ubuntu. A Wi-Fi connection alone may not be enough.\n\n"
            "Ask the person who set up the robot for its ROS domain number. Use the same network.\n\n"
            "Required signals: /scan (2D laser), /odom (wheel motion), /tf and /tf_static, with odom to base_footprint to laser transforms.\n\n"
            "If discovery is blocked, record these topics on the robot and use Open a recording.",
        )

    def help(self):
        messagebox.showinfo(
            "Reading your results",
            "With a reference, lower position and heading errors are better. RMSE gives extra weight to large errors. P95 means 95% of errors were at or below that value.\n\n"
            "Without a reference, compare the maps and estimated routes. If you drove back to the exact start, a smaller start-to-finish gap suggests less drift.\n\n"
            "Only shared scan times are compared. More output poses do not mean higher accuracy.",
        )

    def enlarge(self):
        if not self.report:
            return
        view = tk.Toplevel(self.root)
        view.title("Report   /   " + self.report.name)
        view.geometry("1080x670")
        with Image.open(self.report / "comparison.png") as im:
            original = im.copy()
        panel = tk.Label(view, bg=PANEL)
        panel.pack(fill="both", expand=True)

        def resize(event):
            scaled = original.copy()
            scaled.thumbnail((event.width, event.height))
            panel.image = ImageTk.PhotoImage(scaled)
            panel.config(image=panel.image)

        panel.bind("<Configure>", resize)
        view.bind("<Escape>", lambda _: view.destroy())

    def open_report(self):
        path = self.report / "report.html"
        try:
            if shutil.which("explorer.exe") and shutil.which("wslpath"):
                win_path = subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
                subprocess.Popen(["explorer.exe", win_path])
            elif not webbrowser.open(path.as_uri()):
                raise OSError
        except OSError:
            messagebox.showinfo("Open report", "Open this file in your browser:\n" + str(path))

    def export(self):
        if not self.report:
            return
        kinds = [("PNG image", "*.png")]
        if (self.report / "report.html").exists():
            kinds.insert(0, ("Interactive HTML", "*.html"))
        target = filedialog.asksaveasfilename(
            title="Export report",
            initialfile=self.report.name,
            defaultextension=kinds[0][1][1:],
            filetypes=kinds,
        )
        if target:
            source = "report.html" if target.lower().endswith(".html") else "comparison.png"
            try:
                shutil.copyfile(self.report / source, target)
                self.status.config(text="Saved " + target)
            except OSError as err:
                messagebox.showerror("Could not export", str(err))

    def reuse(self):
        if self.report and not self.proc:
            self.bag = Path(self.stats["bag"])
            self.mode.set("file")
            self.configure()

    def show(self, path):
        if not self.actions.winfo_manager():
            self.actions.pack(fill="x", pady=6, before=self.progress)
        self.report = path
        self.history.set(path.name)
        s = self.stats = json.loads((path / "comparison.json").read_text())
        self.run_title.config(text=s.get("source", {}).get("name", "Saved report")[:24])
        self.details.config(state="normal" if (path / "report.html").exists() else "disabled")
        if s["truth_samples"]:
            a, b = [s[k]["ate_rmse_m"] * 100 for k in ["sync", "cartographer"]]
            text = f"{s['common']:,} shared scans   /   {s['coverage']:.1%} coverage     •     Lower position error is better."
        else:
            text = "No reference path. You can compare the routes, but accuracy is unknown."
        self.summary.config(text=text)
        with Image.open(path / "comparison.png") as image:
            image.thumbnail(
                (760, 460),
                Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS,
            )
            self.image = ImageTk.PhotoImage(image)
        self.preview.config(image=self.image, text="")

    def start(self):
        if self.proc:
            self.stop()
            return
        mode = self.mode.get()
        self.out = RESULTS / time.strftime("Test-%Y%m%d-%H%M%S")
        args = [
            sys.executable,
            str(Path(__file__).with_name("compare")),
            "--headless",
            "--out",
            str(self.out),
        ]
        if mode == "file":
            if not self.bag:
                self.browse()
            if not self.bag:
                return
            if not (self.bag / "metadata.yaml").exists() or not list(self.bag.glob("*.db3")):
                messagebox.showerror(
                    "Choose a recording",
                    "Select the folder containing metadata.yaml and a .db3 file.",
                )
                return
            args.extend(["--bag", str(self.bag)])
        elif mode == "public":
            args.append("--ipblab")
        elif mode == "demo":
            example = RESULTS / "benchmark/bag"
            if (example / "metadata.yaml").exists():
                args.extend(["--bag", str(example)])
        elif mode == "sim":
            args.append("--show-gazebo")
        else:
            try:
                seconds, domain = int(self.seconds.get()), int(self.domain.get())
                if not (10 <= seconds <= 600 and 0 <= domain <= 101 and domain not in (92, 93, 94)):
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "Check settings",
                    "Use 10 to 600 seconds and domain 0 to 101, excluding 92 to 94.",
                )
                return
            args.extend(["--robot", str(seconds), "--domain", str(domain)])
        logs = Path.home() / ".cache/slam-benchmark/logs"
        logs.mkdir(exist_ok=True, parents=True)
        self.log = logs / (self.out.name + ".log")
        with self.log.open("w") as stream:
            self.proc = subprocess.Popen(
                args, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True
            )
        self.stopping = False
        self.stream = self.log.open(errors="replace")
        self.start_button.config(text="Cancel test", bg="#a03e2d")
        for r in self.radios:
            r.config(state="disabled")
        self.progress.config(mode="indeterminate")
        self.progress.start(14)
        self.history.config(state="disabled")
        self.status.config(
            text="Looking for your robot…" if mode == "robot" else "Preparing your test…"
        )
        self.poll()

    def poll(self):
        for line in self.stream:
            line = line.strip()
            if self.stopping:
                continue
            if line.startswith("Preparing IPBLab"):
                self.status.config(
                    text="Preparing the public dataset and checking its fingerprint…"
                )
            elif line.startswith("Recording:"):
                self.status.config(
                    text="Drive your robot now. " + line.split()[-1] + " seconds left to record."
                )
            elif "yaw rate=" in line:
                self.status.config(text="Recording the virtual robot in Gazebo…")
            elif line.startswith("Checking recording"):
                self.status.config(text="Checking laser, odometry and reference data…")
            elif line.startswith("Replaying "):
                name = (
                    "Cartographer (2 of 2)"
                    if line.endswith("cartographer")
                    else "SLAM Toolbox (1 of 2)"
                )
                self.status.config(text="Mapping the recording with " + name + "…")
            elif line.startswith("Building report"):
                self.status.config(text="Comparing the two maps and routes…")
        if self.proc.poll() is None:
            self.root.after(250, self.poll)
            return
        code = self.proc.returncode
        self.stream.close()
        self.proc = None
        if self.closing:
            self.root.destroy()
            return
        self.progress.stop()
        self.progress.config(mode="determinate", value=0 if code else 100)
        self.history.config(state="readonly")
        for r in self.radios:
            r.config(state="normal")
        self.start_button.config(text="Compare algorithms", bg=GREEN, state="normal")
        if self.stopping:
            self.status.config(text="Test cancelled.")
        elif code:
            lines = self.log.read_text(errors="replace").splitlines()
            reason = next(
                (l[12:] for l in lines if l.startswith("ValueError: ")),
                "Check the recording, wheel motion and laser connections. Keep the robot still at the start.",
            )
            self.status.config(text="Test stopped. Previous results are unchanged.")
            if reason.startswith("Missing robot data"):
                reason += "\nCheck that the sensors are running and the ROS domain matches. See Connection guide."
            messagebox.showerror(
                "Could not finish this test", reason + "\n\nLog for support: " + str(self.log)
            )
        else:
            self.refresh()
            self.show(self.out)
            self.status.config(
                text="Test complete. Open Full report for the timeline and input audit."
                if (self.out / "report.html").exists()
                else "Test complete. Your report is saved in Saved runs."
            )

    def stop(self):
        if self.stopping:
            return
        self.stopping = True
        self.start_button.config(state="disabled")
        self.status.config(text="Stopping test…")
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGINT)

    def close(self):
        if self.proc:
            self.closing = True
            self.stop()
        else:
            self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Desktop(root)
    root.mainloop()
