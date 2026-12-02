# Moving from 4.0 to 5.0

yippy 5.0 has three breaking changes: `Coronagraph.primary` is renamed
`Coronagraph.pupil`, the sinc admission declarations are static host tables, and a
declaration a delivery does not make stamps `absent` rather than `unknown`.

## `Coronagraph.primary` is `Coronagraph.pupil`

`Coronagraph.pupil` returns an `optixstuff.SimplePupil`. The old name is
removed without an alias. The change follows optixstuff 8, where `SimplePrimary`
became `SimplePupil` and an `Observatory` holds the shared pupil.

```python notest
# 4.0
primary = coro.primary  # an optixstuff SimplePrimary
area = primary.collecting_area_m2

# 5.0
pupil = coro.pupil  # an optixstuff SimplePupil
area = pupil.collecting_area_m2
```

What to change:

- Replace `coro.primary` with `coro.pupil` and any `SimplePrimary` annotation or
  import with `optixstuff.SimplePupil`.
- A test or script that built an optixstuff `Instrument` around a yippy coronagraph
  now builds an `optixstuff.Observatory(Telescope(pupil), (Instrument(name, ...),))`
  and reads hardware through `observatory.select(name)`. See the optixstuff
  migration guide.
- yippy 5 requires `optixstuff>=8.0.0` and `hwoutils>=4.0.0`.

The same release adds, without breaking anything, a `pupil_id` that a delivery can
declare with a `PUPIL_ID` card, a manifest `pupil_id` key or the `pupil_id` keyword.
Every known declaration must agree. `Coronagraph.built_at` records the pupil
identifier and the producer version.

## Sinc declarations are static host tables

A delivery's declared constants are fixed when it is admitted, so they are host values
held in float64, not leaves that a transform could trace or round. The sinc admission
declarations (the `Normalization`, `Products` and `Reflection` tolerance tables, and the
`CheckSet` and `MirrorCheckSet` tables) are static `hwoutils.leaves.HostTable` fields.

- `eqx.tree_at` on a declaration raises "not a leaf". Rebuild the object with
  `dataclasses.replace`, which runs its converters and checks again.
- Read a declaration on the host with `np.asarray(table)`.
- A declaration given as a float32 `HostTable` is refused with `PrecisionError`.
- `SampledGrid.intensity` and the delivery training and blend nodes are JAX bulk leaves
  rather than host NumPy arrays. Read them on the host with `np.asarray(grid.intensity)`.

```text
# 4.0
normalization = eqx.tree_at(
    lambda n: n.photon_conversion, normalization, np.array([4.0, 6.0])
)
intensity = grid.intensity  # a NumPy array
```

```python
from dataclasses import replace

import numpy as np

from yippy.sinc.grid import Normalization

normalization = Normalization(
    reference="example",
    photon_conversion=np.array([2.0, 3.0]),
    reference_uncertainty_fraction=np.array([0.01, 0.02]),
    included_factors=("throughput",),
    provenance_id="example",
)
normalization = replace(normalization, photon_conversion=np.array([4.0, 6.0]))
conversion = np.asarray(normalization.photon_conversion)  # float64 on the host
```

## An undeclared header fact stamps `absent`

In `Coronagraph.built_at`, a design, jitter, wavefront error, Zernike, pupil
geometry, pupil identifier or product ID that the delivery does not declare is the
known fact `absent`. Before, it was `unknown`. Only a declaration that exists but
cannot be read (an unconvertible unit, a NaN value) is still `unknown`.

Two deliveries now compare as follows:

- One that omits a card and one that writes a value for it **mismatch**, and
  `compare_stamps` lists the label under `mismatched`. Before, the label was
  `unverified`. A written zero is a value, so it also mismatches an omitted card.
- Two that both omit the card agree on `absent`.

A read that checks a product against its owner (`hwoutils.provenance.check_stamps`)
therefore raises `hwoutils.provenance.StampMismatchError` for a pair that differs only in an undeclared
versus a declared fact, where it used to report that label as unverified. A
product stored before this change carries `unknown` for these facts and is
unverified against a new one; prepare the coronagraph again to refresh it.

## Two unused sinc helpers are removed

`yippy.sinc.evidence.LedgerEvidence` is removed. It named the evidence codes of the
`Ledger.evidence` array, which holds zero (unknown) for every term of the current
error model, so no code read the names. Compare the array with `0` instead.

`yippy.sinc.kernel.bump_stencil` is removed. It returned the node indices and bump
weights of one query, and the readers form them inline. For the node indices call
`PrefilteredKernelProfile.stencil_start(query, origin, spacing)`, and for the weights
evaluate `yippy.sinc.kernel.bump(phase - taps, profile.taps, beta)` and divide by the
design scale. Calling either removed name raises `AttributeError` or `ImportError`.
