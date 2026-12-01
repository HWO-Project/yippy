"""Stored off-axis backends: the layout arrays and 200 PSF reads of each layout.

The four layouts are a radially symmetric table, a quarter table that holds the
origin, a quarter table that starts off the axes (so both mirror images are
added) and a full table with negative offsets. Each is built from synthetic
arrays without files. The host record is checked on the NumPy class, and the
device arrays and the reads on the JAX class, in both precision lanes.

Regenerate one lane's values by running this file under that lane with
``YIPPY_REGEN_GOLDEN=1``.
"""

import os
from pathlib import Path

import jax
import numpy as np
import pytest
from hwoutils.testing import ulps
from optixstuff.grids import Frame, PixelGrid

from yippy._offax import OffAx
from yippy._offjax import OffJAX

STORED = Path(__file__).parent / "data" / "offaxis_stored.npz"
N_READS = 200
NPIX = 8

# Roundings allowed per float leaf, at the leaf's peak magnitude. Basis:
# floating-point. The stored reads are CPU output of one machine (the code
# before the layout record was introduced reproduces them bitwise on that
# machine); a different platform vectorizes the FFT differently, so a few
# roundings of the final sums are allowed.
_ROUNDINGS = 64

HOST_LEAVES = (
    "flat_psfs",
    "flat_offsets",
    "x_offsets",
    "y_offsets",
    "x_inds",
    "y_inds",
    "offset_to_flat_idx",
    "x_range",
    "y_range",
)


def _nodes(xs, ys):
    xx, yy = np.meshgrid(xs, ys, indexing="ij")
    return np.column_stack([xx.ravel(), yy.ravel()])


LAYOUTS = {
    "radial": (
        np.column_stack([np.arange(0.0, 4.0), np.zeros(4)]),
        True,
        True,
    ),
    "quarter": (_nodes(np.arange(0.0, 3.0), np.arange(0.0, 3.0)), True, True),
    "quarter_off_axis": (
        _nodes(np.array([0.5, 1.5, 2.5]), np.array([0.75, 1.75, 2.75])),
        True,
        True,
    ),
    "full": (_nodes(np.arange(-1.5, 2.0), np.arange(-1.5, 2.0)), False, False),
}


def _grid():
    return PixelGrid.focal(NPIX, 0.25, Frame(500.0, 6.0, "circumscribed"))


def _psfs(n):
    return np.random.default_rng(0).random((n, NPIX, NPIX))


def _build(cls, name):
    offsets, x_symmetric, y_symmetric = LAYOUTS[name]
    return cls(_psfs(len(offsets)), offsets, _grid(), x_symmetric, y_symmetric)


def _positions(backend):
    rng = np.random.default_rng(0)
    x_max, y_max = backend.source_extent_lod
    return rng.uniform(-x_max, x_max, N_READS), rng.uniform(-y_max, y_max, N_READS)


def _leaves(name):
    out = {}
    host = _build(OffAx, name)
    for key in HOST_LEAVES:
        out[f"host.{key}"] = np.asarray(getattr(host, key))
    out["host.layout"] = np.asarray(str(host.type))
    out["host.n_psfs"] = np.asarray(host.n_psfs)
    backend = _build(OffJAX, name)
    for key in (*HOST_LEAVES, "kx", "ky"):
        out[f"jax.{key}"] = np.asarray(getattr(backend, key))
    out["jax.layout"] = np.asarray(str(backend.type))
    out["jax.n_psfs"] = np.asarray(backend.n_psfs)
    out["jax.source_radius_lod"] = np.asarray(backend.source_radius_lod)
    out["jax.source_extent_lod"] = np.asarray(backend.source_extent_lod)
    x, y = _positions(backend)
    out["x"], out["y"] = x, y
    out["reads"] = np.asarray(backend.create_psfs(x, y).data)
    return out


@pytest.mark.parametrize("name", sorted(LAYOUTS))
def test_offaxis_backend_matches_the_stored_arrays_and_reads(name):
    """Fails if a layout's arrays, index map or 200 PSF reads depart from the store.

    Basis: stored CPU output made before the layout code was restructured. Integer
    and string leaves compare exactly; the host record and the casts to the lane's
    dtype are copies, flips and inserts and compare exactly as well. Float leaves
    that are computed on device (reads, FFT frequencies) compare to
    ``ulps(64, peak)`` of the leaf, which allows a different platform's
    vectorization. The layouts cover the radial, quarter (with and without the
    origin, which adds one or two mirror images) and full tables.
    """
    if jax.default_backend() != "cpu":
        pytest.skip("the stored values are CPU output")
    lane = "f64" if jax.config.jax_enable_x64 else "f32"
    leaves = _leaves(name)
    prefix = f"{lane}/{name}/"
    if os.environ.get("YIPPY_REGEN_GOLDEN"):
        old = dict(np.load(STORED)) if STORED.exists() else {}
        old = {k: v for k, v in old.items() if not k.startswith(prefix)}
        old.update({prefix + k: v for k, v in leaves.items()})
        STORED.parent.mkdir(exist_ok=True)
        np.savez_compressed(STORED, **old)
    stored = np.load(STORED)
    keys = sorted(k[len(prefix) :] for k in stored.files if k.startswith(prefix))
    assert keys == sorted(leaves)
    for key in keys:
        want, got = stored[prefix + key], leaves[key]
        assert got.dtype == want.dtype and got.shape == want.shape, key
        computed = key in ("reads", "jax.kx", "jax.ky")
        if np.issubdtype(want.dtype, np.inexact) and computed:
            atol = float(ulps(_ROUNDINGS, np.abs(want).max(initial=0.0)))
            np.testing.assert_allclose(got, want, rtol=0, atol=atol, err_msg=key)
        else:
            np.testing.assert_array_equal(got, want, err_msg=key)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("radial", "1d"),
        ("quarter", "2dq"),
        ("quarter_off_axis", "2dq"),
        ("full", "2df"),
    ],
)
def test_layout_kind_still_compares_as_its_string(name, value):
    """Fails if a layout kind stops behaving as the string older callers compare to.

    The coronagraph, the scene operators and the kernels test ``backend.type`` with
    ``==``, ``in`` over tuples of strings, f-strings and dict keys. The kind must be
    a ``LayoutKind`` on both classes and hash like its value.
    """
    from yippy._offax import LayoutKind

    for cls in (OffAx, OffJAX):
        kind = _build(cls, name).type
        assert isinstance(kind, LayoutKind)
        assert kind == value
        assert kind in (value, "other")
        assert f"{kind}" == str(kind) == value
        assert {value: 1}[kind] == 1
        assert hash(kind) == hash(value)


def test_offsets_that_vary_along_y_only_are_refused():
    """Fails if a y-only table is accepted instead of refused with its reason."""
    offsets = np.column_stack([np.zeros(4), np.arange(4.0)])
    with pytest.raises(NotImplementedError, match="vary along y only"):
        OffAx(_psfs(4), offsets, _grid(), True, True)
