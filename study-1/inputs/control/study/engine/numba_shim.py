"""njit-or-identity shim.

The core is written in numba-subset Python (scalar arithmetic over preallocated
arrays, no transcendentals), so results are bit-identical with numba on or off
(verified by test_determinism). fastmath is never enabled anywhere.
Set STUDY_NO_NUMBA=1 to force the pure-python path.
"""
import os

NUMBA_ACTIVE = False

if os.environ.get("STUDY_NO_NUMBA") == "1":
    def njit(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        def deco(f):
            return f
        return deco
else:
    try:
        from numba import njit as _njit

        def njit(*args, **kwargs):
            assert not kwargs.get("fastmath"), "fastmath is forbidden (DESIGN §12)"
            assert not kwargs.get("parallel"), "parallel is forbidden (DESIGN §12)"
            if args and callable(args[0]):
                return _njit(cache=True)(args[0])
            kwargs.setdefault("cache", True)
            return _njit(**kwargs)

        NUMBA_ACTIVE = True
    except ImportError:
        def njit(*args, **kwargs):
            if args and callable(args[0]):
                return args[0]
            def deco(f):
                return f
            return deco
