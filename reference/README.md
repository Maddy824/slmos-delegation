# Frozen condition compiler

`condition_compiler.py` is the compiler used in the held-out run of Section 7 of the paper, byte-identical to the file
whose hash was recorded before that run:

    SHA-256 cfbaaaf7b7b7e9016cbace4d8fab82ad402864ee9af4b0bc6684c573b8589767

It parses a conditional request into atoms, builds the one-change family of readings, and computes a suite. Its data
loaders expect the writers' request files, which are not released, so it is included for reading, not for running.
The general method, with product families, certificates and adaptive questioning, is in `slmos_delegation/suites.py`.
