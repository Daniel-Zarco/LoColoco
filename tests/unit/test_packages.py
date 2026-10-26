import spacemind_worker

import spacemind_domain
import spacemind_geometry
import spacemind_importers
import spacemind_persistence
import spacemind_solver


def test_workspace_packages_expose_a_version() -> None:
    packages = [
        spacemind_domain,
        spacemind_geometry,
        spacemind_importers,
        spacemind_persistence,
        spacemind_solver,
        spacemind_worker,
    ]

    assert all(package.__version__ == "0.1.0" for package in packages)
