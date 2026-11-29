# Baxter-lite kit 2A5D: p.Ala91Glu (p.Ala109Glu in UniProt numbering)
# next to ligand NA of PDB entry 2A5D.
# Residue numbers are PDB author numbers, as PyMOL reads them from the entry.
# Run with:  pymol show_mutation.pml
reinitialize
fetch 2A5D, kit, type=cif, async=0
remove kit and solvent
hide everything, kit
bg_color white
set ray_opaque_background, 1
set cartoon_transparency, 0.5
show cartoon, kit and polymer.protein
color grey80, kit and polymer.protein

select ligand, kit and chain B and resi 326 and resn NA
select mutated, kit and chain B and resi 91 and polymer.protein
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
label mutated and name CA, "Ala91Glu"

orient ligand or mutated
zoom ligand or mutated, 6
deselect
