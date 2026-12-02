"""
A deliberately simple implementation of the three phases in issue #675.

phase 1  what a source does with meaning (social semiotics)
phase 2  the Laclauian reading of that description (discourse analysis)
phase 3  optional methods, switched on by name: dna, sna, controversy, rdf

Each phase is one file with one prompt and one ``analyse`` function. Everything is a
plain dict, so you can read the output, edit it, or hand it to somebody else.

See README.md for how to run it. The heavier implementations next door
(analysis/phase_1, analysis/phase_2) remain the tested reference; this package is the
one you can hold in your head and change by hand.
"""
