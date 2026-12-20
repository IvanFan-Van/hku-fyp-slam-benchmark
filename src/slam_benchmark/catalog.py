"""Stable identifiers for recorded runs and the Studio picker."""

from pathlib import Path

ALGORITHMS = {
    "sync": "SLAM Toolbox",
    "cartographer": "Cartographer",
    "icp": "ICP Mapper",
    "correlative": "Grid Matcher",
}
DEFAULT = ["sync", "cartographer"]
WORLDS = {
    "slam_test": "SLAM test room",
    "warehouse": "Warehouse aisles",
    "office": "Office suite",
    "gallery": "Pillar gallery",
}
# Simulation seconds, forward speed (m/s), yaw rate (rad/s).
ROUTES = {
    "warehouse": [(9, 0.4, 0), (3, 0, 1.05), (8, 0.4, 0)],
    "office": [(5, 0.4, 0), (3, 0, 0.52), (5, 0.32, 0), (5, -0.32, 0), (3, 0, -0.52), (5, -0.4, 0)],
    "gallery": [(6, 0.38, 0.33), (6, 0.38, -0.33), (6, -0.38, 0.33), (6, -0.38, -0.33)],
}


def selection(names):
    if (
        not isinstance(names, list)
        or not 2 <= len(names) <= len(ALGORITHMS)
        or any(k not in ALGORITHMS for k in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Select two to four distinct algorithms.")
    return names


def world_path(key):
    from ament_index_python.packages import get_package_share_directory

    if key not in WORLDS:
        raise ValueError("Choose an available Gazebo world.")
    return Path(get_package_share_directory("robot_description")) / "worlds" / (key + ".world")


CLASSIC = {"intel": "Intel Lab", "mit": "MIT CSAIL", "fr079": "Freiburg 079"}


def obstacles(key):
    """Read the static planar collision shapes used by our bundled worlds."""
    import xml.etree.ElementTree as ET

    shapes = []
    for model in ET.parse(world_path(key)).findall("./world/model"):
        x, y, z, _, _, a = map(float, model.findtext("pose").split())
        geom = model.find("link/collision/geometry")
        if geom is None or z < 0.1:
            continue
        if geom.find("box") is not None:
            w, h, _ = map(float, geom.findtext("box/size").split())
            shapes.append([x, y, a, w, h])
        elif geom.find("cylinder") is not None:
            shapes.append([x, y, a, float(geom.findtext("cylinder/radius")), 0])
    return shapes
