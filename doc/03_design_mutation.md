# Step 3 — Choose the residue and its replacement: `scripts/03_design_mutation.py`

`scripts/03_design_mutation.py` works on one kit directory that already has a
`ligand` block (step 2). It scores every (interface residue → each of the other
19 amino acids) pair with a heuristic "damage" score, and records the best
candidates, with the reasoning behind each, as the `mutation` block of
`kit.json`.

Two things matter as much as the ranking itself:

* **Every component of the score is reported separately**, so the teacher
  documentation can say why this residue and this replacement, and so a bad
  suggestion can be traced to the component that produced it.
* **The output is a ranked list, not a single choice.** The change has to be
  producible by a *single* nucleotide substitution (step 6), and the most
  damaging amino-acid change is often two nucleotide changes away from the
  original codon.

> **Invented mutations are heuristics, not results.** Unless the `mutation`
> block's `source` is an accession or a URL — that is, unless the mutation is
> published — nobody has made the mutation, let alone measured its effect. The
> score says that a structural story can be told and drawn, not that the
> protein would in fact become more virulent or more resistant. The teacher
> notes must say so, and the student exercise asks for a *proposal*, not a
> fact.

## Usage

```
python scripts/03_design_mutation.py <kit_dir> [--residue AUTH_NUM] [--to AA] [--top 10]
       [--weights data/mutation_weights.yaml] [--explain] [--force] [--verbose]
```

| option      | meaning                                                                                      |
|-------------|----------------------------------------------------------------------------------------------|
| `kit_dir`   | kit directory with a `kit.json` holding a `ligand` block (from `scripts/02_pick_ligand.py`)  |
| `--residue` | restrict the ranking to one interface residue, named by its **author** number (`52`, `52A`)  |
| `--to`      | restrict the ranking to one replacement amino acid, as one letter (`W`) or three (`TRP`)     |
| `--top`     | how many candidates to keep in the ranked list (default 10)                                  |
| `--weights` | weights file to score with (default `data/mutation_weights.yaml`)                             |
| `--explain` | print the component breakdown of the ranked candidates as a table on stdout                  |
| `--force`   | replace an existing `mutation` block                                                          |
| `--verbose` | log the weights file, the structure used and the known-mutation lookups                       |

`--residue` or `--to` alone restricts the list. Given **together** they force
one pair: it is pinned at rank 1 — scored and explained like any other, so the
teacher documentation reads the same way — while the rest of the ranking is
still computed, to compare it with.

Without `--force`, a kit that already has a `mutation` block is left untouched
(the script says so and exits with 0).

Exit codes: `0` success (or block already present), `1` nothing could be
ranked (empty interface list, unknown `--residue`/`--to`, unreadable weights
file or structure), `2` missing or invalid `kit.json`, or no `ligand` block,
`3` the structure file named in the `ligand` block is gone.

A typical session:

```bash
python scripts/03_design_mutation.py kits/1KZN --explain          # inspect the breakdown
python scripts/03_design_mutation.py kits/1KZN --force --residue 77 --to ARG   # or force one
```

## What the script reads

* the `ligand` block: the target chain, the chosen ligand, and one record per
  interface residue (author and label numbering, minimum distance, contact
  count, buried area, hydrogen-bond and salt-bridge flags, relative solvent
  accessibility);
* the coordinate file the block names, for the things only the structure knows:
  free space around each side chain, secondary structure, disulfides,
  protein–protein salt bridges, B-factors, occupancies, whether a side chain is
  modelled in full, and how polar the part of the ligand is that the residue
  touches;
* `data/mutation_weights.yaml` (weights and thresholds) and
  `data/known_vpr.yaml` (published mutations), plus the amino-acid tables in
  `baxterlite/aminoacids.py`;
* the `candidate` block, if step 1 left one, for the mutation the entry itself
  describes.

Nothing in this step needs the network.

### Geometry, and how it differs from step 2

The coordinate file is used **as deposited** (the asymmetric unit), with the
crystal symmetry set up, so a neighbour search sees the symmetry mates that
pack against the target chain. Step 2 instead builds the biological assembly;
here that is unnecessary, because what matters is how much room there is around
a side chain, and the crystal neighbours give that directly.

**Free space** around a residue is estimated by counting heavy atoms (waters
excluded, the residue's own atoms excluded) within `shell_radius` (6.0 Å) of
the centroid of its side chain — the CA for a glycine. Over the four entries of
the [sanity check](#sanity-check-2026-11-28) the count runs from about 5 on the
surface to about 60 in the core, with a median near 34, which is where the
default `crowding_saturation` of 55 atoms ("a full shell") comes from. The
crowding factor is `count / 55`, capped at 1.

**Secondary structure** is assigned one residue at a time from its own backbone
dihedrals (φ, ψ), with generous windows for the helical and the extended
region; it is `unknown` wherever a neighbouring residue is missing from the
model. This is a crude substitute for a real assignment (no hydrogen-bond
pattern is examined) and is used for one purpose only: to add weight to a
proline introduction.

**A disulfide** is two cysteine SG atoms within 2.5 Å. **A protein salt-bridge
partner** is a side chain of the opposite charge within 4.0 Å, with the charged
atoms of doc/02_pick_ligand.md (histidine counted as positive).

## The score

The total is the plain sum of the components below. Each is a weight from
`data/mutation_weights.yaml` times a factor computed from the structure and the
amino-acid tables; each is recorded separately in the block, zeros included.

Two quantities appear throughout: **burial** = `1 − rsa` (0.5 if the block has
no `rsa`), and the **crowding factor** above.

| component                 | default weight | factor                                                                                 |
|---------------------------|---------------:|----------------------------------------------------------------------------------------|
| `steric_clash`            |  3.00          | volume increase in units of 100 Å³ × crowding factor                                   |
| `cavity_creation`         |  1.20          | volume decrease in units of 100 Å³ × burial                                            |
| `polarity_change`         |  1.80          | polarity difference × (0.5 + 0.5 × burial), × 1.5 if a polar side chain comes to face an apolar part of the ligand |
| `charge_change`           |  3.00          | 1.60 charge reversal facing a charged partner; 1.10 charge reversal; 0.40 × (1 + burial) charge introduced; 0.45 charge removed from a salt bridge; 0.20 charge removed |
| `hydrogen_bond_loss`      |  1.50          | loss of hydrogen-bonding capacity, 0 … 1, halved where the contact is also a salt bridge |
| `proline_introduction`    |  1.50          | 1, plus `proline_in_secondary_structure` (1.50) inside a helix or strand                |
| `glycine_introduction`    |  0.80          | 1                                                                                       |
| `cysteine_introduction`   |  0.50          | 1                                                                                       |
| `disulfide_broken`        |  2.00          | 1                                                                                       |
| `similar_replacement`     | −2.00          | 1 within an exchange group                                                              |
| `weak_contact`            | −2.00          | how weakly the residue touches the ligand, 0 … 1                                        |
| `poorly_ordered`          | −1.50          | 1.0 partial side chain, 0.6 high B-factor, 0.5 partial occupancy (the largest applies)  |
| `known_vpr`               | +2.50          | 1 if the substitution is on record                                                      |

### Why these components, and why these weights

* **Steric clash.** A bigger side chain in a pocket that has no room for it is
  the strongest argument the structure can make, and the easiest to draw: the
  new side chain overlaps the ligand. Volume increase alone is not enough —
  the same change is harmless on the surface — so it is scaled by the crowding
  factor. With a weight of 3.00 a glycine→tryptophan in a full shell
  contributes about 5 points, which is the largest single contribution the
  scoring can produce.
* **Cavity creation.** The opposite case: a large side chain replaced by a
  small one loses contact surface and leaves a hole. Real, but weaker than a
  clash, because the protein can relax around the cavity and water can fill
  it: weight 1.20, scaled by burial, so a surface residue is barely affected.
* **Polarity change.** Polarity is a class, 0 (apolar) to 1 (polar), not a
  hydropathy value, so that losing a charge is not counted twice (once here and
  once under `charge_change`). The worst case is a polar side chain buried
  against an apolar part of the ligand, with nothing to satisfy it; that gets
  the `polar_into_apolar` factor of 1.5. The polarity of the contact comes from
  the ligand atoms within 5 Å of the side chain: if fewer than 30% of them are
  N, O, P or S, the contact counts as apolar.
* **Charge change.** Putting a negative charge where the ligand or a partner
  side chain expects a positive one is the worst single event the heuristics
  recognise (1.60 × 3.00 = 4.80) — a repulsion where there was an attraction,
  and a picture that shows it. Introducing a charge into a buried site comes
  next, then removing one that holds a salt bridge; removing a charge from a
  solvent-exposed site barely matters.
* **Hydrogen-bond loss.** Graded by how well the replacement could take the
  bond over (`HBOND_STRENGTH` in `baxterlite/aminoacids.py`): Asn→Phe loses all
  of it, Asn→Tyr only part. A salt bridge is a hydrogen bond too, so for a
  salt-bridging residue this component is halved: its ionic part is already
  counted under `charge_change`.
* **Special cases.** A proline cannot keep a helix or a strand going, and takes
  the main chain with it; a glycine leaves no side chain and a flexible
  backbone; a cysteine introduces a reactive thiol with no partner. Breaking an
  existing disulfide is scored wherever a bridged cysteine is replaced by
  anything but another cysteine.
* **Penalties.** A conservative replacement (Leu→Ile, Asp→Glu, Ser→Thr, …)
  makes a poor exercise: the picture barely changes, so it is pushed out of the
  list by −2.00. So is a residue that barely touches the ligand, or one the
  crystallographer could not model properly: a mutation argued on a side chain
  with half an occupancy is not convincing.
* **Plausibility bonus.** If the same substitution is already on record, as the
  mutation the entry describes or in `data/known_vpr.yaml`, it gets +2.50. The
  bonus is a nudge, not a decision: the literature path below is what actually
  pins a published mutation to the top.

The weights were set so that, on the entries of the
[sanity check](#sanity-check-2026-11-28), the top of each list is a clash or a
charge argument rather than a cavity or a lost hydrogen bond, and so that a
conservative or barely-contacting choice cannot reach the list at all. They are
all in `data/mutation_weights.yaml`, with the thresholds next to them: tuning
the heuristics never means editing scoring code.

### The rationale paragraph

Every ranked candidate carries a `rationale`: one paragraph of plain language,
written to be quoted verbatim in the teacher notes. It names the residue and
what it does at the interface, then explains the three largest positive
components in words, then — if the score was reduced — why, and finally whether
the substitution is on record. For example:

> Gly77 of chain A touches the ligand at 3.20 A with 4 atom contacts, is almost
> completely buried (relative solvent accessibility 0.06) and sits in a tightly
> packed environment (52 heavy atoms within 6.00 A of its side chain, 94.55% of
> a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume
> to a shell that has no room for it, so the larger side chain cannot be fitted
> without pushing the ligand or the surrounding main chain aside, introduces a
> positive charge into a buried site, where there is no counter-charge to
> balance it, and buries the polar side chain of arginine against an apolar
> part of the ligand, where there is nothing to satisfy it.

## Literature or invented

The `source` field of the block says which of the two the first entry is, in
the nomenclature every block shares (doc/kit_schema.md): **an accession or a
URL** where the mutation is published, or **`computed`** — which for this block
means the mutation was invented here, by the heuristics above, and has never
been made or measured.

If the entry itself describes a point mutation — from the `candidate` block of
step 1 (`known_mutation`, `mutation`, `mutation_source`), or failing that from
`_entity.pdbx_mutation` in the mmCIF — and its position is one of the interface
residues, that mutation is pinned at rank 1 and `source` becomes the entry it
comes from (`https://www.rcsb.org/structure/4EV4`). The same happens for a
matching record in `data/known_vpr.yaml`, whose `reference` then becomes the
`source`: a bare DOI resolved to `https://doi.org/…`, a URL as it stands, and
the file itself (`data/known_vpr.yaml`) for a record that carries no reference.
Otherwise `source` is `computed`.

Either way the details are in `known_mutation` and in the first ranked entry's
`literature`: the substitution, the accession, where in the metadata it was
read (`origin`), the note and the reference.

A described mutation is accepted only if the residue at that position in the
structure is either the published wild type or the published replacement. If it
is neither, the numbering of the description does not agree with the
coordinate file, and the record is ignored with a warning rather than trusted.

Entries that describe a mutation usually **are** the mutant: `4EV4` is the
E166A acyl-enzyme, so position 166 is an alanine in the file. The block records
this as `entry_is_mutant: true`, the ranked entry keeps the published pair
(`from_letter` E, `to_letter` A, so that step 6 mutates the reference CDS in
the right direction), and the rationale says that the environment it describes
is the mutant's. A clash term is then an underestimate: there is room around the
smaller side chain that the wild type would have filled.

`data/known_vpr.yaml` is curated by hand and ships empty, which is legitimate:
with no records the `known_vpr` bonus is simply never awarded. Each record
gives a mutation, optionally a UniProt accession to restrict it to one protein,
the numbering it is written in (`author`, the default, or `label`), and a note
quoted in the teacher documentation. UniProt numbering is deliberately not
supported here: this step knows only the numbering of the coordinate file.

## The `mutation` block

```json
"mutation": {
  "source": "computed",
  "weights_file": "data/mutation_weights.yaml",
  "weights_sha256": "ec5c2f81631413f4db1f71525c589138197da53f6df5dca8361cd834c4935fb7",
  "structure_file": "work/1KZN.cif.gz",
  "target_chain": "A",
  "known_mutation": null,
  "forced": null,
  "top": 10,
  "ranked": [
    {
      "residue": {"auth_seq_id": 77, "auth_ins_code": null, "label_seq_id": 63, "name": "GLY"},
      "replacement": {"letter": "R", "name": "ARG", "from_letter": "G", "from_name": "GLY", "label": "G77R"},
      "score": 7.64,
      "components": {"steric_clash": 3.21, "cavity_creation": 0.0, "polarity_change": 2.1,
                     "charge_change": 2.33, "hydrogen_bond_loss": 0.0, "proline_introduction": 0.0,
                     "glycine_introduction": 0.0, "cysteine_introduction": 0.0, "disulfide_broken": 0.0,
                     "similar_replacement": 0.0, "weak_contact": 0.0, "poorly_ordered": 0.0,
                     "known_vpr": 0.0},
      "literature": null,
      "rationale": "Gly77 of chain A touches the ligand at 3.20 A with 4 atom contacts, ..."
    }
  ]
}
```

| key               | meaning                                                                                  |
|-------------------|------------------------------------------------------------------------------------------|
| `source`          | the accession or URL the first entry is published under, or `computed` if it was invented here |
| `weights_file`    | the weights file used, relative to the repository where possible                         |
| `weights_sha256`  | its SHA-256, so a ranking can be reproduced or shown to be stale                         |
| `structure_file`  | the coordinate file the geometry was taken from, as named in the `ligand` block          |
| `target_chain`    | author chain id of the protein chain, copied from the `ligand` block                     |
| `known_mutation`  | the matched published mutation (text, accession, `origin`, note, reference, residue, `entry_is_mutant`, `at_interface`), or `null` |
| `forced`          | the pair forced with `--residue` and `--to`, or `null`                                   |
| `top`             | the `--top` value the list was cut to                                                    |
| `ranked`          | the candidates, best first; a forced or published pair is pinned at rank 1                |

Ranked entry: `residue` (author number and insertion code, label number,
deposited three-letter name), `replacement` (one- and three-letter code of the
replacement, the residue type the change starts from, and a label such as
`G77R`), `score`, `components` (all of them, zeros included), `literature`
(the accession, `origin`, note, reference and `entry_is_mutant` of a published
pair; `null` for an invented one) and `rationale`. Scores and components are
rounded to two decimals.

The ranking is sorted by descending score, except that a forced or published
pair is pinned at rank 1 and may score lower than what follows. The list holds
no duplicate (residue, replacement) pair. It often concentrates on one or two
residues — the score is largely a property of the site — which is intended:
step 6 needs several replacements at one position to find one that a single
nucleotide substitution can produce. Use `--residue` to look at another site.

## Data files

| file                          | contents                                                                        |
|-------------------------------|---------------------------------------------------------------------------------|
| `data/mutation_weights.yaml`  | `components`: one weight per score component; `geometry`: the thresholds their factors are built on |
| `data/known_vpr.yaml`         | `mutations`: curated published resistance and virulence mutations; may be empty |
| `baxterlite/aminoacids.py`    | residue volumes, polarity, charge, hydrogen-bonding capacity, exchange groups, heavy-atom counts, charged atom names, and the parser for mutation descriptions (`E166A`, `Asp179Asn`) |

## Tests

```bash
python -m pytest tests/test_03_design_mutation.py
```

No network. The fixture kit `tests/fixtures/kit_interface/` holds a
hand-written `ligand` block whose interface list is chosen so that one residue
exercises each component, together with `work/3IOG.cif`: the trimmed 3IOG of
step 2 with Leu161 and Tyr164 turned into a disulfide-bonded pair of cysteines
(the trimmed entry has no disulfide). `tests/fixtures/make_kit_interface.py`
regenerates that file from `tests/fixtures/structure_trimmed.cif`.

The tests check that a tryptophan in the tight pocket scores on steric clash
while the same replacement at an exposed, barely contacting residue does not;
that a buried Leu→Asp is a polarity change while Leu→Ile is penalised as too
similar and never reaches the list; that Arg→Glu at a salt bridge beats
Arg→Ala, and that the charge component is what makes the difference; that
hydrogen-bond loss is graded (→Phe more than →Tyr); that the synthetic
disulfide is found and scored and the unpaired cysteine is not; that proline
costs more inside a helix; the block keys, the sorting, the uniqueness of the
pairs and the non-empty rationales; that `--residue`/`--to` pin exactly that
pair; that doubling one weight in a copy of the weights file changes that
component and the ranking and nothing else; the literature path (a hand-written
`candidate` block at an interface position, one away from the interface, and
one whose residue type does not agree with the file; a curated record whose DOI
becomes the `source`); and that an empty
interface list, a missing `ligand` block and a missing structure file all fail
with a message naming the cause.

## Sanity check (2026-11-28)

Two real kits, built with `scripts/00_init.py` and `scripts/02_pick_ligand.py`,
and their top three suggestions inspected by eye:

| entry | target, ligand | rank | suggestion | score | verdict |
|-------|----------------|------|------------|-------|---------|
| 1KZN  | DNA gyrase B 24-kDa domain, clorobiocin (CBN) | 1 | G77R | 7.64 | Gly77 lines the coumarin pocket, almost fully buried and in a 95%-full shell; an arginine cannot be fitted there. The position is a known coumarin-resistance site in *E. coli* GyrB (G77S), which this step did not know. Sound. |
|       |                | 2 | G77K | 7.51 | Same site and same argument, one atom smaller. Sound, and a useful alternative for step 6. |
|       |                | 3 | E50P | 7.43 | Glu50 hydrogen-bonds the ligand with 19 atom contacts in a helix; the proline destroys both the bond and the helix. Sound, but harder to show in a picture than the clash above. |
| 4EV4  | SFC-1 carbapenemase, meropenem acyl-enzyme (MER) | 1 | E166A (literature) | 4.47 | The mutation the entry describes: the catalytic glutamate replaced, which is why the acyl-enzyme could be trapped. Pinned at rank 1, with the entry as the block's `source`. Correct. |
|       |                | 2 | C69R | 7.50 | Cys69 is one half of the C69–C238 disulfide of class A carbapenemases, buried in a 95%-full shell; the arginine both breaks the bridge and cannot be accommodated. Sound, and the disulfide was found from the coordinates. |
|       |                | 3 | C69K | 7.36 | Same argument. Sound. |

The proline suggestions sit just below the clash and charge arguments in both
lists, which is where they belong: real but hard to draw. Nothing in either top
three had to be rejected as structurally implausible.

## Known limitations

* **The score is a heuristic.** It has not been compared against measured
  stability or activity data of any kind. See the warning at the top.
* Side-chain volume is a tabulated average (Zamyatnin 1972); no rotamer is
  built, so "the new side chain does not fit" is an argument about volume and
  packing, not a demonstrated overlap. A large replacement that could point
  into solvent is not recognised as harmless.
* Free space is counted in the deposited asymmetric unit plus its crystal
  symmetry mates. For a ligand that step 2 found in the biological assembly
  only (its chain name carries an operator suffix), the ligand atoms may not be
  found at all; the polarity of the contact is then left unknown and the
  script says so.
* Secondary structure comes from one residue's own φ/ψ, with no hydrogen-bond
  pattern: expect occasional misassignment, and `unknown` at the edges of a
  trimmed or incomplete model.
* Hydrogen bonds and salt bridges are inherited from the `ligand` block and are
  distance-only (see doc/02_pick_ligand.md); so are the disulfides and salt
  bridges found here.
* Histidine is treated as half positive and as a hydrogen-bond donor and
  acceptor at once; its protonation state is not known.
* The polarity of the contact is judged from the elements of the nearby ligand
  atoms, not from a chemical perception of the ligand's groups.
* Nothing here knows about codons. A candidate may well need two nucleotide
  substitutions; that is what the ranked list, rather than a single choice, is
  for.
