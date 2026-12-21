"""AI-driven 3D design, from a sentence to a printed part.

Standard library only (Python 3.11+). Every module has a command line:

    python -m design.setup        guided setup, one question at a time
    python -m design.gate         fail-closed delivery gate for an STL
    python -m design.use_path     move the real object along its path and report what it hits
    python -m design.slice_check  refuse a slice without the material mapping
    python -m design.print_gate   read-only dry run, then one print per yes naming the file
    python -m design.records      add a decision, task, metric or lesson row
"""
__version__ = "0.1.0"
