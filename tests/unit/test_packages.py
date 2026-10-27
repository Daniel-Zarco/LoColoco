import locoloco_worker

import locoloco_domain
import locoloco_geometry
import locoloco_importers
import locoloco_persistence
import locoloco_solver


def test_workspace_packages_expose_a_version() -> None:
    packages = [
        locoloco_domain,
        locoloco_geometry,
        locoloco_importers,
        locoloco_persistence,
        locoloco_solver,
        locoloco_worker,
    ]

    assert all(package.__version__ == "0.1.0" for package in packages)
