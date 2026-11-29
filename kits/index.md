# Kits

One row per kit built or validated by `scripts/09_make_kit.py`; re-running a kit replaces its row. The kit's `VALIDATION.md`, linked from its id, lists every check with the value observed. A PASS kit is in `<KIT_ID>/`, a TENTATIVE kit (its PDB numbering differs from the reference protein sequence) in `tentative/<KIT_ID>/`, a FAIL kit in `failed/<KIT_ID>/`.

| kit | verdict | checks | change | ligand | organism | gene | decks | problem | validated (UTC) |
|---|---|---|---|---|---|---|---|---|---|
| [1KZN](tentative/1KZN/VALIDATION.md) | TENTATIVE | 11/11 | p.Gly77Arg | CBN | Escherichia coli (strain K12) | gyrB | en es hr ja zh | warning numbering: chain A: the PDB author numbers differ from the positions in UniProt P0AES6 in 5 of 7 run(s) of th... | 2026-11-29T11:02:15Z |
| [2A5D](tentative/2A5D/VALIDATION.md) | TENTATIVE | 11/11 | p.Ala109Glu | NA | Vibrio cholerae serotype O1 (strain ATCC 39315 / El Tor Inaba N16961) | ctxA | en es hr ja zh | warning numbering: chain B: the PDB author numbers differ from the positions in UniProt P01555 in 1 of 1 run(s) of th... | 2026-11-29T11:02:16Z |
| [3IOG](tentative/3IOG/VALIDATION.md) | TENTATIVE | 11/11 | p.His174Pro | SDF | Aeromonas hydrophila | cphA | en es hr ja zh | warning numbering: chain A: the PDB author numbers differ from the positions in UniProt P26918 in 9 of 9 run(s) of th... | 2026-11-29T11:02:16Z |
| [3ZCB](3ZCB/VALIDATION.md) | PASS | 11/11 | p.Arg147Pro | ATP | Bartonella schoenbuchensis (strain DSM 13525 / NCTC 13165 / R1) | vbhT | en es hr ja zh | — | 2026-11-29T11:02:17Z |
| [4EV4](tentative/4EV4/VALIDATION.md) | TENTATIVE | 11/11 | p.Glu171Ala | MER | Serratia fonticola | BLASFC-1 | en es hr ja zh | warning numbering: chain A: the PDB author numbers differ from the positions in UniProt Q6JP75 in 5 of 5 run(s) of th... | 2026-11-29T11:02:17Z |
| [5F83](failed/5F83/VALIDATION.md) | FAIL | 0/11 | — | IM2 | Pseudomonas aeruginosa | blaGES-5 | — | blocks: 'protein' missing (run scripts/04_protein_sequence.py); 'cds' missing (run scripts/05_fetch_cds.py); 'snv' mi... | 2026-11-29T11:02:17Z |
| [5NJB](5NJB/VALIDATION.md) | PASS | 11/11 | p.Gly452Arg | BB2 | Escherichia coli (strain K12) | tldD | en es hr ja zh | — | 2026-11-29T11:02:18Z |
| [6COJ](failed/6COJ/VALIDATION.md) | FAIL | 0/11 | — | F8G | Rhodococcus jostii (strain RHA1) | ipdA | — | blocks: 'protein' missing (run scripts/04_protein_sequence.py); 'cds' missing (run scripts/05_fetch_cds.py); 'snv' mi... | 2026-11-29T11:02:18Z |
| [6N6U](6N6U/VALIDATION.md) | PASS | 11/11 | p.Gly218Arg | ID1 | Acinetobacter baumannii | OXA-23 | en es hr ja zh | — | 2026-11-29T11:02:18Z |
| [7LR9](failed/7LR9/VALIDATION.md) | FAIL | 0/11 | — | 8YF | Klebsiella pneumoniae | KPC-2 | — | blocks: 'cds' missing (run scripts/05_fetch_cds.py); 'snv' missing (run scripts/06_make_snv.py) | 2026-11-29T11:02:19Z |
