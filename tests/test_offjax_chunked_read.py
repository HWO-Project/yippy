"""The off-axis PSF read maps over sources in chunks of bounded temporaries."""

import equinox as eqx
import jax
import jax.numpy as jnp
import numpy as np
import pytest


def _positions(n):
    rng = np.random.default_rng(3)
    r, th = rng.uniform(0.5, 3.0, n), rng.uniform(0.0, 2 * np.pi, n)
    return jnp.asarray(r * np.cos(th)), jnp.asarray(r * np.sin(th))


def _temp_bytes(fn, backend, x, y):
    read = eqx.filter_jit(fn)
    return (
        read.lower(backend, x, y)
        .compile()
        .compiled.memory_analysis()
        .temp_size_in_bytes
    )


@pytest.mark.parametrize("fixture", ["syn_coro_1d", "syn_coro_2d"])
def test_chunked_read_equals_the_vmapped_read(fixture, request):
    """Fails if mapping in chunks changes a PSF beyond FFT rounding.

    19 sources leave a partial chunk. A vmap is not bitwise invariant to its batch
    size either (the batched FFT and fused phase products round differently), so the
    bound is two machine epsilons of the peak, the spread the vmap itself shows.
    """
    backend = request.getfixturevalue(fixture)._offaxis_backend
    x, y = _positions(19)
    chunked = np.asarray(backend._create_psfs(x, y))
    vmapped = np.asarray(
        eqx.filter_jit(lambda b, u, v: jax.vmap(b._create_psf)(u, v))(backend, x, y)
    )
    atol = 2 * np.finfo(chunked.dtype).eps * np.abs(vmapped).max()
    np.testing.assert_allclose(chunked, vmapped, rtol=0, atol=atol)


def test_compiled_temporaries_do_not_grow_with_the_source_count(syn_coro_2d):
    """Fails if the compiled read keeps a per-source working set for every source."""
    backend = syn_coro_2d._offaxis_backend
    small, large = _positions(16), _positions(64)
    chunked = [
        _temp_bytes(lambda b, x, y: b._create_psfs(x, y), backend, *p)
        for p in (small, large)
    ]
    vmapped = _temp_bytes(
        lambda b, x, y: jax.vmap(b._create_psf)(x, y), backend, *large
    )
    # Equal up to the result buffer, which does grow with N.
    result_growth = 48 * backend.flat_psfs.shape[-1] * backend.flat_psfs.shape[-2] * 8
    assert chunked[1] <= chunked[0] + result_growth
    assert chunked[1] * 3 < vmapped
