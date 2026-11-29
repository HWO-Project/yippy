# Moving from 4.x

yippy 5.0 has one breaking change: `Coronagraph.primary` is renamed
`Coronagraph.pupil`, and it returns an `optixstuff.SimplePupil`. The old name is
removed without an alias. The change follows optixstuff 8, where `SimplePrimary`
became `SimplePupil` and an `Observatory` holds the shared pupil.

```python notest
# 4.x
primary = coro.primary  # an optixstuff SimplePrimary
area = primary.collecting_area_m2

# 5.x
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
