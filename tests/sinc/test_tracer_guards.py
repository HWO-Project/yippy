"""Host-or-device guards read every JAX tracer, reference tracers too, as device."""

import jax
import jax.numpy as jnp
import numpy as np

from yippy.sinc.geometry import array_namespace


def test_array_namespace_picks_numpy_only_for_host_values():
    """Fails if a host coordinate leaves NumPy or a JAX array stays on it."""
    assert array_namespace(np.zeros(2), 1.0) is np
    assert array_namespace(jnp.zeros(2)) is jnp


def test_array_namespace_picks_jax_for_reference_tracers():
    """Fails if a tracer of a mutable reference is read as a host value.

    ``jax.new_ref`` inside ``jit`` gives a tracer that is not a ``jax.Array``.
    """
    seen = []

    @jax.jit
    def probe(x):
        ref = jax.new_ref(x)
        seen.append((isinstance(ref, jax.Array), array_namespace(ref) is jnp))
        return x

    probe(jnp.zeros(2))
    assert seen == [(False, True)]
