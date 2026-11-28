#!/usr/bin/env python3
"""Create a kit directory `<root>/<KIT_ID>/` with its subdirectories and a minimal `kit.json`.

Usage: python scripts/00_init.py <KIT_ID> [--root kits] [--pdb PDB_ID] [--force] [--verbose]
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from baxterlite import kitstate
from baxterlite.log import get_logger

SCRIPT = "scripts/00_init.py"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialise an exercise-kit directory and its kit.json.")
    parser.add_argument("kit_id", help="PDB id, optionally with a variant suffix -b, -c, ... (e.g. 1ABC, 1abc-b)")
    parser.add_argument("--root", type=Path, default=Path("kits"), help="directory holding all kits (default: kits)")
    parser.add_argument("--pdb", help="PDB id of the entry, if it should not be derived from the kit id")
    parser.add_argument("--force", action="store_true", help="overwrite an existing kit.json with a fresh one")
    parser.add_argument("--verbose", action="store_true", help="list every directory created")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger("00_init", args.verbose)

    try:
        kit_id = kitstate.normalise_kit_id(args.kit_id)
        state = kitstate.new_state(kit_id, args.pdb)
    except kitstate.KitIdError as err:
        log.error(str(err))
        return 2
    args.kit_id = kit_id
    args.pdb = state["pdb_id"]

    kit_dir = kitstate.kit_dir_for(kit_id, args.root)
    state_path = kit_dir / kitstate.STATE_FILE
    if state_path.exists() and not args.force:
        msg = f"{state_path} already exists; use --force to overwrite it"
        log.error(msg)
        return 1

    for directory in [kit_dir] + [kit_dir / sub for sub in kitstate.KIT_SUBDIRS]:
        if directory.is_dir():
            msg = f"exists:  {directory}"
        else:
            directory.mkdir(parents=True)
            msg = f"created: {directory}"
        log.debug(msg)

    kitstate.append_provenance(state, SCRIPT, args)
    kitstate.save(kit_dir, state)
    print(kit_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
