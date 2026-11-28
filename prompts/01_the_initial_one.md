# The initial prompt

# Baxter-lite - a teacher's helper for creating bacterial bioinformatics exercise

## Background - the exercise I would like to provide for the students
I want to develop a systematic way, based on python scripting, to create exercise kits for simple newbie exercises in bacteriology bioinformatics.

Each exercise kit should consist of a structure of a bacterial protein with a small molecule or protein ligand, and coding DNA sequence (cds) in which (possibly an invented) single nucleotide substitution was inserted.

The student task should consist of the following:

1. Starting from the cds find out what is the gene in question, and which bacterial species it belongs to. 
2. Find out what is the role of the gene in bacterium 
3. Find in which place the cds differs from the reference sequence, and which mutation it translates to on the protein level.
4. Look up the protein structure, and create a visualization showing the location of the mutation (should be on the interface with the ligand) and  propose the effect the mutation. It should turn out to confer increased virulence, pathogenicity, or drug resistance (VPR) to the bacterium

## Task
Write a README for the repo. It should provide the target for the remaining code.

Then create a multistep plan to develop the code. Each step should result in one self-standing python script. 

1. The basic idea is to work backwards from the protein structure.  If a structure can be found in PDB that already describes a mutation that provides VPR, that much better. If not we'll invent one. The candidate seqrch should be based on constructing well-target queries using rcsb-api (already installed in .venv of this repo)

2. Find ligand in the PDB entry (the one relvant for the VPR, not crystallographic additives). Pick one of the bacterial protein residues in contact with the ligand.  Pick a replacement for that residue that will, heuristically, create as much damage as possible - by creating a steric clash or a polarity or the eelctrostatic charge change, or a combination thereof.

3. Extract the protein sequence from the pdb entry, and record the position of the 'mutation'

4. Find the cds for that protein and the single-nucleotide substitution that will result in the mutation on the protein level.

5. THe output should be a "kit" - for the teacher a Markdown file documenting how the exercise was created, 
and for the student a PowerPoint presentation with brief instructions on what needs to be done, without referring to 
   any particular database, tool, or website. Each of the for steps in the `Background` section should get its own slide. As an option, the script should take the language to be used in the slide. 5 localizations should be provided: english, spanish, mandarin chinese (simplified), japanese, and standard croatian. The documentation for the teacher does not have to be localized.

You can break this list into more steps, if it results in a cleaner code. Plan for using exiting python packages wherever possible.
You are not expected to provide any code at the moment - just the plan. When done, each step should mark itself as 
`done` in 
the 
master plan file.