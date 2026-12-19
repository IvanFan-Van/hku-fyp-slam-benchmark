"""Static side-by-side views. Both panels share the same physical bounds."""

import matplotlib
import numpy as np
from nav_msgs.msg import OccupancyGrid
from rclpy.serialization import deserialize_message

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot(out, names, tracks, labels, scores, t, errors):
    plt.rcParams["axes.unicode_minus"] = False
    navy = "#19314b"
    colors = ["#0068c8", "#cd520f"]
    titles = ["SLAM Toolbox", "Cartographer"]
    fig = plt.figure(figsize=(13, 8), facecolor="#f4f7fb")
    fig.text(
        0.045, 0.925, "SLAM Toolbox   /   Cartographer", fontsize=23, color=navy, weight="bold"
    )
    fig.text(
        0.046,
        0.878,
        f"Reference trajectory      /      {scores['scans']} scans      /      "
        f"{scores['common']} common timestamps ({scores['coverage']:.1%})      /      5 cm grid",
        color="#47637e",
        fontsize=12,
    )
    axes = []
    for i, (name, track, color, title) in enumerate(zip(names, tracks, colors, titles)):
        left = 0.045 + i * 0.48
        m = scores[name]
        fig.text(left, 0.802, title, fontsize=17, weight="bold", color=color)
        for j, (key, caption, scale, unit) in enumerate(
            [
                ("ate_rmse_m", "Position RMSE", 100, "cm"),
                ("p95_m", "95th percentile", 100, "cm"),
                ("yaw_rmse_deg", "Yaw RMSE", 1, "°"),
                ("poses", "Output poses", 1, ""),
            ]
        ):
            x = left + j * 0.115
            fig.text(x, 0.756, caption, fontsize=10, color="#47637e")
            value = f"{m[key] * scale:.2f} {unit}" if unit else str(m[key])
            fig.text(x, 0.712, value, fontsize=15, color=navy, weight="bold")
        ax = fig.add_axes([left, 0.305, 0.424, 0.38])
        axes.append(ax)
        msg = deserialize_message((out / name / "map.cdr").read_bytes(), OccupancyGrid)
        info = msg.info
        x, y = info.origin.position.x, info.origin.position.y
        data = np.array(msg.data).reshape(info.height, info.width)
        ax.set_facecolor("#c9d4df")
        ax.imshow(
            np.ma.masked_less(data, 0),
            cmap="Greys",
            vmin=0,
            vmax=100,
            origin="lower",
            extent=(x, x + info.width * info.resolution, y, y + info.height * info.resolution),
            interpolation="nearest",
        )
        ax.plot(*np.array([track[s][:2] for s in labels]).T, color=color, lw=3)
        ax.plot(*np.array(list(labels.values()))[:, :2].T, "--", color=navy, lw=1)
        ax.set(xticks=[], yticks=[])
        ax.spines[:].set_visible(False)
    for dim in ["x", "y"]:
        limits = [getattr(ax, "get_" + dim + "lim")() for ax in axes]
        for ax in axes:
            getattr(ax, "set_" + dim + "lim")(min(a for a, b in limits), max(b for a, b in limits))
    ax = fig.add_axes([0.078, 0.078, 0.864, 0.17])
    for error, color, title in zip(errors, colors, titles):
        ax.plot(t, error * 100, color=color, label=title, lw=1.8)
    ax.set(xlabel="Time from first common scan (s)", ylabel="Position error (cm)", ylim=(0, None))
    ax.grid(alpha=0.18)
    ax.spines[:].set_visible(False)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncol=2, frameon=False)
    ax.set_title("Dashed path = reference", loc="left", fontsize=10, color=navy)
    fig.savefig(out / "comparison.png", dpi=125)
    plt.close(fig)
    print((out / "comparison.png").resolve())


def plot_separation(out, names, tracks, xy, common, scores, seconds, gap):
    fig = plt.figure(figsize=(13, 8), facecolor="#f4f7fb")
    fig.text(0.05, 0.92, "Robot run   /   No reference trajectory", fontsize=22, color="#19314b")
    fig.text(
        0.05,
        0.865,
        f"{len(common)} shared scans out of {scores['scans']}   •   "
        "Differences show disagreement. They cannot tell which map is more accurate.",
    )
    axes = []
    for i, (key, title, color) in enumerate(
        zip(names, ["SLAM Toolbox", "Cartographer"], ["#0068c8", "#cd520f"])
    ):
        left = 0.05 + i * 0.48
        grid = deserialize_message((out / key / "map.cdr").read_bytes(), OccupancyGrid)
        info = grid.info
        x, y = info.origin.position.x, info.origin.position.y
        cells = np.asarray(grid.data).reshape(info.height, info.width)
        length = np.linalg.norm(np.diff(xy[i], axis=0), axis=1).sum()
        dist = np.linalg.norm(xy[i][-1] - xy[i][0])
        scores[key] = dict(path_m=float(length), end_to_start_m=float(dist), poses=len(tracks[i]))
        fig.text(left, 0.79, title, fontsize=17, color=color, weight="bold")
        fig.text(
            left, 0.74, f"Estimated path  {length:.2f} m    /    Start to finish  {dist:.2f} m"
        )
        ax = fig.add_axes([left, 0.32, 0.41, 0.38])
        axes.append(ax)
        ax.imshow(
            np.ma.masked_less(cells, 0),
            cmap="Greys",
            vmin=0,
            vmax=100,
            origin="lower",
            extent=(x, x + info.width * info.resolution, y, y + info.height * info.resolution),
        )
        ax.plot(*xy[i].T, color=color, lw=2)
        ax.set(xticks=[], yticks=[], facecolor="#c9d4df")
    for dimension in ["x", "y"]:
        limits = [getattr(ax, "get_" + dimension + "lim")() for ax in axes]
        for ax in axes:
            getattr(ax, "set_" + dimension + "lim")(
                min(a for a, b in limits), max(b for a, b in limits)
            )
    ax = fig.add_axes([0.09, 0.085, 0.84, 0.17])
    ax.plot(seconds, gap, color="#006c70")
    ax.set(xlabel="Time from first shared scan (s)", ylabel="Separation (m)", ylim=(0, None))
    ax.set_title("Distance between the two position estimates", loc="left", fontsize=11)
    ax.grid(alpha=0.2)
    fig.savefig(out / "comparison.png", dpi=125)
    plt.close(fig)
