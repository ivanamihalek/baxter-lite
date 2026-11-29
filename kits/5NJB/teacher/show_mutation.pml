# Baxter-lite kit 5NJB: p.Gly452Arg (p.Gly452Arg in UniProt numbering)
# next to ligand BB2 of PDB entry 5NJB.
# Residue numbers are PDB author numbers, as PyMOL reads them from the entry.
# Run with:  pymol show_mutation.pml
reinitialize
fetch 5NJB, kit, type=cif, async=0
remove kit and solvent
hide everything, kit
bg_color white
set ray_opaque_background, 1
set cartoon_transparency, 0.5
show cartoon, kit and polymer.protein
color grey80, kit and polymer.protein

select ligand, kit and chain A and resi 502 and resn BB2
select mutated, kit and chain A and resi 452 and polymer.protein
select pocket, byres (kit and polymer.protein within 4.5 of ligand) and not mutated

show sticks, ligand
util.cbag ligand
show lines, pocket and not name N+C+O
show sticks, mutated
show spheres, mutated and name CA
set sphere_scale, 0.35, mutated
set stick_radius, 0.3, mutated
util.cbam mutated

distance polar_contacts, mutated, ligand, mode=2
set dash_color, orange
hide labels, polar_contacts

set label_size, 22
set label_color, black
set float_labels, on
set label_position, (0, 2.5, 3)
label mutated and name CA, "Gly452Arg"

orient ligand or mutated
zoom ligand or mutated, 6
deselect
