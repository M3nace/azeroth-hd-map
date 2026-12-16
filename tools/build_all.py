#!/usr/bin/env python3
"""Build one style for every image in a folder, matching each to its wow.export original by name.

  build_all.py --style fantasy <art folder> ~/wow.export/zones ~/wow.export/continents
  build_all.py --style hd --from-refs ~/wow.export/zones ~/wow.export/zones   # AI-HD of the game's own maps

  Update one map's art: replace its image in the art folder, then rebuild just that map:
  build_all.py --style fantasy <art folder> ~/wow.export/zones ~/wow.export/continents --only "Kalimdor"

Art file names are map names ("Un'Goro Crater.jpeg", "Eastern Kingdoms.jpeg"). Any number of
reference folders can follow the art folder. Prints a report of what passed, what failed the
alignment check, and what had no original to compare with.
"""
import argparse, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import upscale_tiles as U

slug = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def ref_index(folders):
    """Reference images -> {slug(name): (path, pack key)}.
    wow.export zones:  Zone_<areaID>_<Display_Name>_<Internal>.png  -> key = slug(display name)
    continents/world:  Continent_<uiMapID>_<Name>.png               -> key = uiMapID (any client language)
    """
    out = {}
    for folder in folders:
        for f in folder.glob("*.png"):
            m = re.match(r"Zone_\d+_(.+)_[^_]+$", f.stem)
            if m:
                out[slug(m.group(1))] = (f, slug(m.group(1)))
                continue
            m = re.match(r"Continent_(\d+)_(.+)$", f.stem)
            if m:
                out[slug(m.group(2))] = (f, m.group(1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("art", type=pathlib.Path)
    ap.add_argument("refs", type=pathlib.Path, nargs="+")
    ap.add_argument("--style", required=True)
    ap.add_argument("--only", nargs="*", help="zone names to (re)build")
    ap.add_argument("--from-refs", action="store_true",
                    help="use the wow.export images themselves as the art (plain HD pack)")
    a = ap.parse_args()
    refs = ref_index(a.refs)
    ok, bad, noref = [], [], []
    if a.from_refs:
        files = [(k, f) for k, (f, _) in sorted(refs.items())]
    else:
        files = [(slug(p.stem), p) for p in sorted(a.art.iterdir())
                 if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
    for key, f in files:
        if a.only and key not in {slug(o) for o in a.only}:
            continue
        print(f"\n== {f.stem}")
        if key not in refs:
            noref.append(f.stem); print("  no wow.export original found - skipped"); continue
        try:
            ref, pack_key = refs[key]
            if a.from_refs:   # art == original: nothing to align, size is its own
                U.build(f, None, pack_key, 1, 256, 4, a.style, None, False, U.Image.open(f).size)
            else:
                U.build(f, ref, pack_key, 1, 256, 4, a.style, None, False)
            ok.append(f.stem)
        except SystemExit as e:
            bad.append(f"{f.stem}: {e}")
    U.write_manifest()
    print(f"\nBUILT {len(ok)}: {', '.join(ok)}")
    print(f"ALIGNMENT FAILED {len(bad)}:"); [print("  " + b) for b in bad]
    print(f"NO ORIGINAL {len(noref)}: {', '.join(noref)}")


if __name__ == "__main__":
    main()
