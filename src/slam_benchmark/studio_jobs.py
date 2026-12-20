"""One isolated benchmark job at a time. Keep the UI responsive during ROS replay."""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from catalog import ALGORITHMS, CLASSIC, DEFAULT, ROUTES, WORLDS, selection
from studio_data import RESULTS, run_folder

CACHE = Path.home() / ".cache/slam-benchmark"
COMPARE = Path(__file__).with_name("compare")


def recording(value):
    path = Path(value).expanduser()
    if (
        not path.is_absolute()
        or not (path / "metadata.yaml").is_file()
        or not any(path.glob("*.db3"))
    ):
        raise ValueError(
            "Choose a ROS 2 recording folder containing metadata.yaml and a .db3 file."
        )
    return path


def command(options, out):
    mode = options["source"]
    rate = str(options.get("rate", "1"))
    if rate not in {"0.5", "1", "2"}:
        raise ValueError("Choose a supported replay speed.")
    cmd = [sys.executable, str(COMPARE), "--headless", "--out", str(out), "--rate", rate]
    names = selection(options.get("algorithms", DEFAULT))
    cmd.extend(["--algorithms", *names])
    if options.get("reverse"):
        cmd.append("--reverse")
    if mode == "public":
        cmd.append("--ipblab")
    elif mode == "quick":
        example = RESULTS / "benchmark/bag"
        if (example / "metadata.yaml").is_file():
            cmd.extend(["--bag", str(example)])
    elif mode == "simulation":
        world = options.get("world", "slam_test")
        if world not in WORLDS:
            raise ValueError("Choose a Gazebo world.")
        cmd.extend(["--show-gazebo", "--world", world])
        if options.get("drive") == "keyboard":
            cmd.append("--manual")
    elif mode == "classic":
        if options["dataset"] not in CLASSIC:
            raise ValueError("Choose a public dataset.")
        cmd.extend(["--classic", options["dataset"]])
        if options.get("length") != "full":
            cmd.append("--preview")
    elif mode == "library":
        world = options["world"]
        if world not in ROUTES:
            raise ValueError("Choose a preset dataset.")
        for file in sorted(RESULTS.glob("*/bag/source.json")):
            try:
                info = json.loads(file.read_text())
                if (
                    info.get("world") == world
                    and info.get("manual") is False
                    and (file.parent.parent / "comparison.json").exists()
                ):
                    cmd.extend(["--bag", str(recording(file.parent))])
                    break
            except (ValueError, OSError):
                continue
        else:
            cmd.extend(["--world", world])
    elif mode == "saved":
        folder = run_folder(options["run"])
        bag = json.loads((folder / "comparison.json").read_text())["bag"]
        cmd.extend(["--bag", str(recording(bag))])
    elif mode == "bag":
        cmd.extend(["--bag", str(recording(options["folder"]))])
    elif mode == "robot":
        seconds, domain = int(options["seconds"]), int(options["domain"])
        if not 10 <= seconds <= 600 or not 0 <= domain <= 101 or domain in (92, 93, 94):
            raise ValueError("Use 10–600 seconds and domain 0–101, excluding 92–94.")
        cmd.extend(["--robot", str(seconds), "--domain", str(domain)])
    else:
        raise ValueError("Choose a data source.")
    return cmd


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"status": "idle"}
        self.process = None

    def start(self, options):
        with self.lock:
            if self.process is not None:
                raise ValueError("A benchmark is already running.")
            out = RESULTS / time.strftime("Test-%Y%m%d-%H%M%S")
            cmd = command(options, out)
            if out.exists():
                raise ValueError("Please wait one second before starting a new run.")
            title = str(options.get("title", "")).strip()[:70]
            log = CACHE / "logs" / (out.name + ".log")
            log.parent.mkdir(exist_ok=True, parents=True)
            with log.open("w") as stream:
                self.process = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE if "--manual" in cmd else subprocess.DEVNULL,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            self.state = dict(
                id=out.name,
                status="running",
                stage="Preparing recording",
                step=0,
                started=time.time(),
                title=title,
                world=options.get("world"),
                algorithms=options.get("algorithms", DEFAULT)[
                    :: -1 if options.get("reverse") else 1
                ],
                driving=False,
            )
            threading.Thread(target=self.monitor, args=(out, log, title), daemon=True).start()
            return dict(self.state)

    def drive(self, body):
        with self.lock:
            if (
                not self.process
                or not self.state.get("driving")
                or body["id"] != self.state["id"]
                or self.state["status"] != "running"
            ):
                raise ValueError("No active Gazebo drive.")
            v, w = int(body["v"]), int(body["w"])
            if abs(v) > 1 or abs(w) > 1:
                raise ValueError("Invalid drive command.")
            done = bool(body.get("done"))
            self.process.stdin.write((json.dumps([v, w, done]) + "\n").encode())
            self.process.stdin.flush()
            if done:
                self.state.update(driving=False, stage="Finalizing recording")
            return {"accepted": True, "pose": self.state.get("pose")}

    def monitor(self, out, log, title):
        error = None
        stage = 0
        with log.open(errors="replace") as stream:
            while True:
                line = stream.readline()
                if not line:
                    if self.process.poll() is not None:
                        break
                    time.sleep(0.15)
                    continue
                line = line.strip()
                message = None
                if line.startswith("Replaying "):
                    stage += 1
                    algorithm = ALGORITHMS.get(line.split()[-1], "mapper")
                    message = f"Mapping with {algorithm}"
                elif line.startswith("Gazebo pose "):
                    with self.lock:
                        self.state["pose"] = json.loads(line[len("Gazebo pose ") :])
                elif line == "Drive ready":
                    with self.lock:
                        self.state.update(driving=True, stage="Keyboard drive ready")
                elif line.startswith("Preparing IPBLab"):
                    message = "Preparing the public dataset"
                elif line.startswith("Recording:"):
                    message = "Drive manually · " + line.split()[-1] + " s left"
                elif line.startswith("Checking recording"):
                    message = "Validating sensor streams"
                elif "yaw rate=" in line:
                    message = "Recording in Gazebo"
                elif line.startswith("Building report"):
                    message = "Auditing inputs and building report"
                    stage = len(self.state["algorithms"]) + 1
                elif line.startswith(
                    ("ValueError:", "RuntimeError:", "TimeoutError:", "URLError:")
                ):
                    error = line.split(": ", 1)[-1][:240]
                if message:
                    with self.lock:
                        self.state.update(stage=message, step=stage)
        with self.lock:
            status = self.state["status"]
            if status == "stopping":
                self.state.update(status="cancelled", stage="Run cancelled")
            elif self.process.returncode or not (out / "comparison.json").is_file():
                self.state.update(
                    status="failed",
                    stage=error or "Run failed. Check your recording and ROS setup.",
                    log=str(log),
                )
            else:
                if title:
                    try:
                        (out / "title.txt").write_text(title)
                    except OSError:
                        pass
                self.state.update(status="complete", stage="Report ready")
            if self.process.stdin:
                self.process.stdin.close()
            self.process = None

    def cancel(self, run_id):
        with self.lock:
            if self.process and self.state["id"] == run_id and self.process.poll() is None:
                self.state.update(status="stopping")
                try:
                    os.killpg(self.process.pid, signal.SIGINT)
                except ProcessLookupError:
                    pass
            return dict(self.state)
